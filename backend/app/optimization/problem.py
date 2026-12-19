"""Shared recovery constraint formulation and KPI projection utilities.

Guarantees BOTH `solver.py` (HiGHS MILP) and `greedy.py` (baseline) operate on
identical starting snapshots, eligible demands, receiver sets, adjacency edges,
band capacities, and telemetry equations.

Allocation policy:
  **Atomic Full-Plan Replacement on Native Demand** — each plan is computed
  against each tower's unallocated `native_offered_demand_users` so prior
  allocations are never double-counted and failed former receivers are safely
  rebalanced when a new plan is applied.
"""

from __future__ import annotations

import math
from typing import Sequence

import numpy as np

from app.intelligence.impact import aggregate_network_health, estimate_tower_impact
from app.ml.features import is_heartbeat_unavailable
from app.optimization.models import (
    BAND_1_UPPER_RATIO,
    BAND_2_UPPER_RATIO,
    SAFE_CAPACITY_RATIO,
    TARGET_UTIL_RATIO,
    ConstraintCheckResult,
    NetworkRecoveryMetrics,
    PermittedEdge,
    ReceiverCapacity,
    RecoveryProblem,
    TowerRecoveryDelta,
    TowerRecoveryDemand,
    TransferEdge,
)
from app.simulation.engine import SimulationEngine
from app.simulation.models import NetworkSnapshot, TowerSpec, TowerTelemetry
from app.simulation.telemetry import compute_network_totals, compute_tower_telemetry

BAND_COSTS: tuple[float, float, float] = (1.0, 5.0, 18.0)
DISTANCE_COST_WEIGHT = 0.6
PROACTIVE_CONGESTION_INCENTIVE = 14.0
PROACTIVE_DEGRADED_INCENTIVE = 4.5


def compute_receiver_bands(
    native_demand: int,
    max_capacity: int,
    *,
    safe_ratio: float = SAFE_CAPACITY_RATIO,
    b1_ratio: float = BAND_1_UPPER_RATIO,
    b2_ratio: float = BAND_2_UPPER_RATIO,
) -> tuple[int, int, int, int]:
    """Return `(safe_cap, band1_cap, band2_cap, band3_cap)` for an active receiver.

    Guarantees `band1_cap + band2_cap + band3_cap == max(0, safe_cap - native_demand)`.
    If `native_demand >= safe_cap` (pre-existing overload), returns `(safe_cap, 0, 0, 0)`
    without causing solver infeasibility.
    """
    safe_cap = int(math.floor(safe_ratio * max_capacity))
    if native_demand >= safe_cap:
        return safe_cap, 0, 0, 0

    b1_upper = min(safe_cap, int(math.floor(b1_ratio * max_capacity)))
    b2_upper = min(safe_cap, int(math.floor(b2_ratio * max_capacity)))

    b1_cap = max(0, b1_upper - native_demand)
    b2_cap = max(0, b2_upper - max(native_demand, b1_upper))
    b3_cap = max(0, safe_cap - max(native_demand, b2_upper))
    return safe_cap, b1_cap, b2_cap, b3_cap


def _native_baseline_metrics(
    spec: TowerSpec,
    tel: TowerTelemetry,
) -> TowerTelemetry:
    """Recompute tower telemetry under pure native demand (zero allocations, zero noise).

    Used purely for pure-snapshot problem classification when no `SimulationEngine`
    reference is supplied.
    """
    return compute_tower_telemetry(
        spec=spec,
        tick=tel.tick,
        native_offered_demand_users=tel.native_offered_demand_users,
        incoming_redistributed_users=0,
        outgoing_redistributed_users=0,
        is_outage=is_heartbeat_unavailable(tel),
    )


def build_recovery_problem(
    snapshot: NetworkSnapshot,
    *,
    safe_capacity_ratio: float = SAFE_CAPACITY_RATIO,
    target_util_ratio: float = TARGET_UTIL_RATIO,
    allow_degraded_offload: bool = True,
    max_degraded_offload_ratio: float = 0.35,
) -> RecoveryProblem:
    """Build immutable, constraint-complete recovery problem from `snapshot`."""
    tmap = snapshot.telemetry_map()
    sources: list[TowerRecoveryDemand] = []
    source_ids: set[str] = set()
    pre_over_safe: list[str] = []

    for spec in snapshot.topology.towers:
        tel = tmap[spec.tower_id]
        native = tel.native_offered_demand_users
        cap = spec.max_capacity_users
        safe_cap = int(math.floor(safe_capacity_ratio * cap))
        outage = is_heartbeat_unavailable(tel)

        if not outage and native > safe_cap:
            pre_over_safe.append(spec.tower_id)

        unserved_elig = 0
        proactive_elig = 0
        is_degraded = False

        if outage:
            unserved_elig = native
        else:
            # Overflow above physical capacity is genuine unserved demand.
            if native > cap:
                unserved_elig = native - cap
            target_cap = int(math.floor(target_util_ratio * cap))
            if native > target_cap:
                proactive_elig = min(native, cap) - target_cap
            elif allow_degraded_offload and tel.status == "degraded":
                # Limited optional offload only if at least one healthier operational neighbor exists.
                has_healthier_nbr = any(
                    (
                        not is_heartbeat_unavailable(tmap[link.neighbor_id])
                        and tmap[link.neighbor_id].status == "operational"
                    )
                    for link in spec.neighbors
                )
                if has_healthier_nbr:
                    is_degraded = True
                    proactive_elig = int(math.floor(max_degraded_offload_ratio * native))

        if unserved_elig > 0 or proactive_elig > 0:
            sources.append(
                TowerRecoveryDemand(
                    tower_id=spec.tower_id,
                    is_outage=outage,
                    is_degraded=is_degraded,
                    native_demand_users=native,
                    max_capacity_users=cap,
                    unserved_eligible_users=unserved_elig,
                    proactive_eligible_users=proactive_elig,
                )
            )
            source_ids.add(spec.tower_id)

    # Receivers: operational towers NOT acting as sources (enforces single-hop, zero cycles).
    receivers: list[ReceiverCapacity] = []
    receiver_ids: set[str] = set()
    for spec in snapshot.topology.towers:
        if spec.tower_id in source_ids:
            continue
        tel = tmap[spec.tower_id]
        if is_heartbeat_unavailable(tel):
            continue
        # Only healthy operational towers receive recovery traffic (never degraded/outage).
        if tel.status != "operational":
            continue
        safe_cap, b1, b2, b3 = compute_receiver_bands(
            tel.native_offered_demand_users,
            spec.max_capacity_users,
            safe_ratio=safe_capacity_ratio,
        )
        lat_pen = 2.5 * max(0.0, ((tel.latency_ms or 20.0) - 25.0) / 50.0)
        loss_pen = 1.5 * (tel.packet_loss_pct or 0.0)
        receivers.append(
            ReceiverCapacity(
                tower_id=spec.tower_id,
                native_demand_users=tel.native_offered_demand_users,
                max_capacity_users=spec.max_capacity_users,
                safe_capacity_users=safe_cap,
                band1_cap=b1,
                band2_cap=b2,
                band3_cap=b3,
                health_penalty=round(lat_pen + loss_pen, 4),
            )
        )
        receiver_ids.add(spec.tower_id)

    # Permitted single-hop edges from source -> eligible operational receiver.
    edges: list[PermittedEdge] = []
    for src in sources:
        spec = snapshot.topology.get_tower(src.tower_id)
        for link in spec.neighbors:
            if link.handover_permitted and link.neighbor_id in receiver_ids:
                edges.append(
                    PermittedEdge(
                        source_tower_id=src.tower_id,
                        target_tower_id=link.neighbor_id,
                        distance_km=link.distance_km,
                    )
                )
    edges.sort(key=lambda e: (e.source_tower_id, e.target_tower_id))

    return RecoveryProblem(
        run_id=snapshot.run_id,
        state_version=snapshot.state_version,
        tick=snapshot.tick,
        sources=tuple(sorted(sources, key=lambda s: s.tower_id)),
        receivers=tuple(sorted(receivers, key=lambda r: r.tower_id)),
        edges=tuple(edges),
        pre_existing_over_safe_towers=tuple(sorted(pre_over_safe)),
        safe_capacity_ratio=safe_capacity_ratio,
        target_util_ratio=target_util_ratio,
    )


def project_after_snapshot(
    snapshot: NetworkSnapshot,
    transfers: Sequence[TransferEdge],
    *,
    engine: SimulationEngine | None = None,
) -> NetworkSnapshot:
    """Project after-recovery snapshot using SAME synthetic time and noise conditions.

    Never mutates `engine` or `snapshot`.
    """
    alloc_pairs = [(tr.source_tower_id, tr.target_tower_id, tr.users) for tr in transfers if tr.users > 0]

    # Preferred path: exact engine projection using cached AR(1) noise & active scenario effects.
    if engine is not None and engine.run_id == snapshot.run_id and engine.state_version == snapshot.state_version:
        return engine.project_allocations_snapshot(alloc_pairs)

    # Pure-snapshot fallback (zero noise, identical conditions for both before/after if caller matches).
    incoming: dict[str, int] = {t.tower_id: 0 for t in snapshot.topology.towers}
    outgoing: dict[str, int] = {t.tower_id: 0 for t in snapshot.topology.towers}
    for src, dst, users in alloc_pairs:
        outgoing[src] += users
        incoming[dst] += users

    tmap = snapshot.telemetry_map()
    projected_rows: list[TowerTelemetry] = []
    for spec in snapshot.topology.towers:
        old = tmap[spec.tower_id]
        projected_rows.append(
            compute_tower_telemetry(
                spec=spec,
                tick=snapshot.tick,
                native_offered_demand_users=old.native_offered_demand_users,
                incoming_redistributed_users=incoming[spec.tower_id],
                outgoing_redistributed_users=outgoing[spec.tower_id],
                is_outage=is_heartbeat_unavailable(old),
            )
        )
    proj_tuple = tuple(projected_rows)
    return NetworkSnapshot(
        run_id=snapshot.run_id,
        seed=snapshot.seed,
        tick=snapshot.tick,
        state_version=snapshot.state_version,
        sim_timestamp=snapshot.sim_timestamp,
        topology=snapshot.topology,
        telemetry=proj_tuple,
        active_allocations=(),
        totals=compute_network_totals(proj_tuple),
    )


def compute_recovery_metrics(
    snapshot: NetworkSnapshot,
    receiver_ids: set[str] | None = None,
) -> NetworkRecoveryMetrics:
    """Compute comprehensive network KPIs for before/after comparison."""
    health = aggregate_network_health(snapshot)

    active_lats: list[float] = []
    active_losses: list[float] = []
    weighted_lat_num = 0.0
    weighted_lat_den = 0
    active_utils: list[float] = []
    recv_utils: list[float] = []

    for tel in snapshot.telemetry:
        if is_heartbeat_unavailable(tel):
            continue
        active_utils.append(tel.utilization)
        if receiver_ids is None or tel.tower_id in receiver_ids:
            recv_utils.append(tel.utilization)
        if tel.latency_ms is not None:
            active_lats.append(tel.latency_ms)
            weighted_lat_num += tel.latency_ms * tel.served_users
            weighted_lat_den += tel.served_users
        if tel.packet_loss_pct is not None:
            active_losses.append(tel.packet_loss_pct)

    mean_lat = round(float(np.mean(active_lats)), 2) if active_lats else None
    dw_lat = (
        round(weighted_lat_num / weighted_lat_den, 2) if weighted_lat_den > 0 else None
    )
    mean_loss = round(float(np.mean(active_losses)), 3) if active_losses else None
    peak_recv_util = round(max(recv_utils), 4) if recv_utils else 0.0
    util_std = round(float(np.std(active_utils)), 4) if active_utils else 0.0

    return NetworkRecoveryMetrics(
        total_native_demand=health.total_native_demand,
        total_served_customers=health.total_served_customers,
        total_unserved_customers=health.total_unserved_customers,
        estimated_degraded_customers=health.estimated_degraded_customers,
        estimated_affected_customers=health.estimated_affected_customers,
        tower_availability_pct=health.tower_availability_pct,
        customer_service_availability_pct=health.customer_service_availability_pct,
        mean_latency_ms=mean_lat,
        demand_weighted_latency_ms=dw_lat,
        mean_packet_loss_pct=mean_loss,
        peak_receiver_utilization=peak_recv_util,
        utilization_std_dev=util_std,
        network_health_score=health.network_health_score,
    )


def build_tower_deltas(
    before: NetworkSnapshot,
    after: NetworkSnapshot,
    transfers: Sequence[TransferEdge],
) -> tuple[TowerRecoveryDelta, ...]:
    """Build per-tower before/after delta records for every involved tower."""
    touched: set[str] = set()
    for tr in transfers:
        touched.add(tr.source_tower_id)
        touched.add(tr.target_tower_id)

    bmap = before.telemetry_map()
    amap = after.telemetry_map()
    for tid in bmap:
        if bmap[tid].served_users != amap[tid].served_users or bmap[tid].unserved_users != amap[tid].unserved_users:
            touched.add(tid)

    deltas: list[TowerRecoveryDelta] = []
    for tid in sorted(touched):
        b = bmap[tid]
        a = amap[tid]
        deltas.append(
            TowerRecoveryDelta(
                tower_id=tid,
                status_before=b.status,
                status_after=a.status,
                offered_before=b.offered_demand_users,
                offered_after=a.offered_demand_users,
                served_before=b.served_users,
                served_after=a.served_users,
                unserved_before=b.unserved_users,
                unserved_after=a.unserved_users,
                utilization_before=b.utilization,
                utilization_after=a.utilization,
                latency_before_ms=b.latency_ms,
                latency_after_ms=a.latency_ms,
                packet_loss_before_pct=b.packet_loss_pct,
                packet_loss_after_pct=a.packet_loss_pct,
            )
        )
    return tuple(deltas)


def verify_recovery_constraints(
    problem: RecoveryProblem,
    before: NetworkSnapshot,
    after: NetworkSnapshot,
    transfers: Sequence[TransferEdge],
) -> ConstraintCheckResult:
    """Independently verify every hard optimization & accounting invariant."""
    errors: list[str] = []
    bmap = before.telemetry_map()
    src_map = {s.tower_id: s for s in problem.sources}
    recv_map = {r.tower_id: r for r in problem.receivers}
    edge_set = {(e.source_tower_id, e.target_tower_id) for e in problem.edges}

    integer_non_neg = True
    op_only = True
    adj_only = True
    no_cycles = True
    out_within_native = True
    safe_cap_ok = True
    phys_cap_ok = True
    recovery_violations = 0

    outgoing_by_src: dict[str, int] = {}
    incoming_by_dst: dict[str, int] = {}
    sources_used: set[str] = set()
    targets_used: set[str] = set()

    for tr in transfers:
        if not isinstance(tr.users, int) or isinstance(tr.users, bool) or tr.users < 0:
            integer_non_neg = False
            errors.append(f"Non-integer or negative transfer: {tr}")
            continue
        if tr.users == 0:
            continue
        src, dst = tr.source_tower_id, tr.target_tower_id
        sources_used.add(src)
        targets_used.add(dst)

        if src == dst:
            no_cycles = False
            errors.append(f"Self-loop transfer: {src}")
        if (src, dst) not in edge_set:
            adj_only = False
            errors.append(f"Non-permitted edge: {src} -> {dst}")
        if dst not in recv_map or is_heartbeat_unavailable(bmap[dst]):
            op_only = False
            errors.append(f"Transfer targets ineligible/offline tower: {dst}")

        outgoing_by_src[src] = outgoing_by_src.get(src, 0) + tr.users
        incoming_by_dst[dst] = incoming_by_dst.get(dst, 0) + tr.users

    # Disjoint sources and targets guarantee zero multi-hop or circular paths.
    if sources_used.intersection(targets_used):
        no_cycles = False
        errors.append(
            f"Multi-hop/cycle detected on towers: {sorted(sources_used.intersection(targets_used))}"
        )

    for src, moved in outgoing_by_src.items():
        if src not in src_map or moved > src_map[src].native_demand_users:
            out_within_native = False
            errors.append(f"Outgoing {moved} exceeds native demand for {src}")

    for dst, recv_users in incoming_by_dst.items():
        rc = recv_map.get(dst)
        if rc is None:
            continue
        if rc.native_demand_users + recv_users > rc.safe_capacity_users:
            safe_cap_ok = False
            recovery_violations += 1
            errors.append(
                f"Receiver {dst} exceeds safe cap: {rc.native_demand_users}+{recv_users} > {rc.safe_capacity_users}"
            )

    sum_native = 0
    sum_served = 0
    sum_unserved = 0
    for tel in after.telemetry:
        sum_native += tel.native_offered_demand_users
        sum_served += tel.served_users
        sum_unserved += tel.unserved_users
        if tel.served_users > tel.max_capacity_users or (
            tel.status == "outage" and tel.served_users != 0
        ):
            phys_cap_ok = False
            recovery_violations += 1
            errors.append(f"Physical capacity violation at {tel.tower_id}")

    conservation_ok = (
        sum_served + sum_unserved == sum_native
        and sum_native == before.totals.total_native_offered_demand
    )
    if not conservation_ok:
        errors.append(
            f"Conservation mismatch: served({sum_served})+unserved({sum_unserved}) != native({sum_native})"
        )

    all_passed = (
        integer_non_neg
        and op_only
        and adj_only
        and no_cycles
        and out_within_native
        and safe_cap_ok
        and phys_cap_ok
        and conservation_ok
    )
    return ConstraintCheckResult(
        all_passed=all_passed,
        integer_non_negative=integer_non_neg,
        operational_receivers_only=op_only,
        permitted_adjacency_only=adj_only,
        no_self_loops_or_cycles=no_cycles,
        outgoing_within_native_demand=out_within_native,
        safe_capacity_respected=safe_cap_ok,
        physical_capacity_respected=phys_cap_ok,
        customer_conservation_exact=conservation_ok,
        recovery_induced_violations=recovery_violations,
        pre_existing_over_safe_towers=problem.pre_existing_over_safe_towers,
        errors=tuple(errors),
    )


def aggregate_transfers(
    raw_transfers: Sequence[TransferEdge],
    receiver_map: dict[str, ReceiverCapacity],
) -> tuple[TransferEdge, ...]:
    """Collapse per-band variables into clean integer `(source, target, purpose)` edges."""
    grouped: dict[tuple[str, str, str], list[TransferEdge]] = {}
    for tr in raw_transfers:
        if tr.users <= 0:
            continue
        key = (tr.source_tower_id, tr.target_tower_id, tr.purpose)
        grouped.setdefault(key, []).append(tr)

    total_incoming: dict[str, int] = {}
    for tr in raw_transfers:
        total_incoming[tr.target_tower_id] = total_incoming.get(tr.target_tower_id, 0) + tr.users

    out: list[TransferEdge] = []
    for (src, dst, purpose), items in sorted(grouped.items()):
        users = sum(i.users for i in items)
        cost = round(sum(i.estimated_cost for i in items), 3)
        rc = receiver_map[dst]
        proj_util = round(
            (rc.native_demand_users + total_incoming[dst]) / max(1, rc.max_capacity_users),
            4,
        )
        out.append(
            TransferEdge(
                source_tower_id=src,
                target_tower_id=dst,
                users=users,
                purpose=purpose,  # type: ignore[arg-type]
                distance_km=items[0].distance_km,
                estimated_cost=cost,
                projected_receiver_util=proj_util,
            )
        )
    return tuple(out)
