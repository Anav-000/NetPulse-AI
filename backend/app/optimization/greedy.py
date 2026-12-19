"""Deterministic greedy recovery baseline sharing identical problem constraints.

Strategy (fair, strong heuristic — NOT intentionally weakened):
  1. Unserved restoration first: iterate source towers ordered by
     `(-unserved_eligible_users, tower_id)`. For each source, assign to eligible
     adjacent receivers ordered by `(-remaining_safe_headroom, distance_km, receiver_id)`.
  2. Proactive load balancing second: iterate sources with remaining proactive
     demand ordered by `(-proactive_eligible_users, tower_id)`, using only
     Band 1 + Band 2 headroom (`<= 78%`, matching optimizer's incentive cutoff)
     ordered by `(-remaining_b1_b2_headroom, distance_km, receiver_id)`.
"""

from __future__ import annotations

import time
import uuid

from app.optimization.models import RecoveryPlan, RecoveryProblem, TransferEdge
from app.optimization.problem import (
    BAND_COSTS,
    DISTANCE_COST_WEIGHT,
    aggregate_transfers,
    build_tower_deltas,
    compute_recovery_metrics,
    project_after_snapshot,
    verify_recovery_constraints,
)
from app.optimization.solver import ALLOCATION_POLICY
from app.simulation.engine import SimulationEngine
from app.simulation.models import NetworkSnapshot


def solve_greedy_plan(
    problem: RecoveryProblem,
    snapshot: NetworkSnapshot,
    *,
    engine: SimulationEngine | None = None,
    plan_id: str | None = None,
) -> RecoveryPlan:
    """Compute fair greedy baseline recovery plan on identical `RecoveryProblem`."""
    pid = plan_id or f"PLN-GRD-{snapshot.state_version}-{uuid.uuid4().hex[:8]}"
    t0 = time.perf_counter()
    before_metrics = compute_recovery_metrics(snapshot)
    total_unserved_before = before_metrics.total_unserved_customers

    if not problem.sources:
        after_snap = project_after_snapshot(snapshot, (), engine=engine)
        after_metrics = compute_recovery_metrics(after_snap)
        check = verify_recovery_constraints(problem, snapshot, after_snap, ())
        return RecoveryPlan(
            plan_id=pid,
            run_id=problem.run_id,
            state_version=problem.state_version,
            tick=problem.tick,
            strategy="greedy",
            solver_status="no_recovery_needed",
            is_optimal=True,
            solver_message="Network within operating bounds; no recovery demand identified.",
            solver_runtime_ms=round((time.perf_counter() - t0) * 1000.0, 3),
            transfers=(),
            tower_deltas=(),
            total_unserved_demand_before=total_unserved_before,
            total_restored_unserved_users=0,
            total_proactive_moved_users=0,
            total_reallocated_users=0,
            remaining_unserved_users=total_unserved_before,
            infeasible_sources=(),
            total_transfer_cost=0.0,
            before_metrics=before_metrics,
            after_metrics=after_metrics,
            constraint_check=check,
            allocation_policy=ALLOCATION_POLICY,
            explanation=("No recovery demand identified.",),
        )

    recv_map = {r.tower_id: r for r in problem.receivers}
    rem_bands: dict[str, list[int]] = {
        r.tower_id: [r.band1_cap, r.band2_cap, r.band3_cap]
        for r in problem.receivers
    }
    adj_edges: dict[str, list[tuple[str, float]]] = {}
    for edge in problem.edges:
        adj_edges.setdefault(edge.source_tower_id, []).append(
            (edge.target_tower_id, edge.distance_km)
        )

    raw_transfers: list[TransferEdge] = []
    remaining_unserved_by_src: dict[str, int] = {}

    def _consume_from_receiver(
        src_id: str,
        dst_id: str,
        dist_km: float,
        needed: int,
        purpose: str,
        allowed_bands: tuple[int, ...],
    ) -> int:
        rc = recv_map[dst_id]
        bands = rem_bands[dst_id]
        moved = 0
        for b_idx in allowed_bands:
            if moved >= needed:
                break
            avail = bands[b_idx]
            if avail <= 0:
                continue
            take = min(avail, needed - moved)
            bands[b_idx] -= take
            moved += take
            unit_cost = (
                BAND_COSTS[b_idx]
                + DISTANCE_COST_WEIGHT * dist_km
                + rc.health_penalty
            )
            raw_transfers.append(
                TransferEdge(
                    source_tower_id=src_id,
                    target_tower_id=dst_id,
                    users=take,
                    purpose=purpose,  # type: ignore[arg-type]
                    distance_km=dist_km,
                    estimated_cost=take * unit_cost,
                    projected_receiver_util=0.0,
                )
            )
        return moved

    # Pass 1: Unserved demand restoration (highest unserved demand first).
    unserved_sources = sorted(
        (s for s in problem.sources if s.unserved_eligible_users > 0),
        key=lambda s: (-s.unserved_eligible_users, s.tower_id),
    )
    for src in unserved_sources:
        need = src.unserved_eligible_users
        neighbors = list(adj_edges.get(src.tower_id, ()))
        while need > 0 and neighbors:
            # Re-sort by current remaining safe headroom (highest free capacity first).
            neighbors.sort(
                key=lambda item: (
                    -sum(rem_bands[item[0]]),
                    item[1],
                    item[0],
                )
            )
            dst_id, dist_km = neighbors[0]
            if sum(rem_bands[dst_id]) <= 0:
                break
            taken = _consume_from_receiver(
                src.tower_id, dst_id, dist_km, need, "unserved_restoration", (0, 1, 2)
            )
            need -= taken
        if need > 0:
            remaining_unserved_by_src[src.tower_id] = need

    # Pass 2: Proactive load balancing into healthy headroom bands (0 & 1 -> <= 78%).
    proactive_sources = sorted(
        (s for s in problem.sources if s.proactive_eligible_users > 0),
        key=lambda s: (-s.proactive_eligible_users, s.tower_id),
    )
    for src in proactive_sources:
        need = src.proactive_eligible_users
        neighbors = list(adj_edges.get(src.tower_id, ()))
        while need > 0 and neighbors:
            neighbors.sort(
                key=lambda item: (
                    -(rem_bands[item[0]][0] + rem_bands[item[0]][1]),
                    item[1],
                    item[0],
                )
            )
            dst_id, dist_km = neighbors[0]
            if (rem_bands[dst_id][0] + rem_bands[dst_id][1]) <= 0:
                break
            taken = _consume_from_receiver(
                src.tower_id, dst_id, dist_km, need, "proactive_load_balance", (0, 1)
            )
            need -= taken

    transfers = aggregate_transfers(raw_transfers, recv_map)
    runtime_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    after_snap = project_after_snapshot(snapshot, transfers, engine=engine)
    recv_used = {tr.target_tower_id for tr in transfers}
    after_metrics = compute_recovery_metrics(after_snap, receiver_ids=recv_used or None)
    check = verify_recovery_constraints(problem, snapshot, after_snap, transfers)

    restored_u = sum(tr.users for tr in transfers if tr.purpose == "unserved_restoration")
    moved_p = sum(tr.users for tr in transfers if tr.purpose == "proactive_load_balance")
    total_cost = round(sum(tr.estimated_cost for tr in transfers), 3)

    status = "no_feasible_transfers" if not transfers and remaining_unserved_by_src else "feasible_non_optimal"
    if not remaining_unserved_by_src and not transfers:
        status = "no_feasible_transfers"

    explanation: list[str] = [
        f"Greedy baseline (highest free capacity first) restored {restored_u}/{problem.total_unserved_eligible} unserved users and proactively shifted {moved_p} users across {len(transfers)} edges.",
    ]
    if remaining_unserved_by_src:
        explanation.append(
            f"Residual unserved demand remains on: {remaining_unserved_by_src}."
        )

    return RecoveryPlan(
        plan_id=pid,
        run_id=problem.run_id,
        state_version=problem.state_version,
        tick=problem.tick,
        strategy="greedy",
        solver_status=status,  # type: ignore[arg-type]
        is_optimal=False,
        solver_message="Deterministic greedy highest-free-capacity heuristic (global optimality not guaranteed).",
        solver_runtime_ms=runtime_ms,
        transfers=transfers,
        tower_deltas=build_tower_deltas(snapshot, after_snap, transfers),
        total_unserved_demand_before=total_unserved_before,
        total_restored_unserved_users=restored_u,
        total_proactive_moved_users=moved_p,
        total_reallocated_users=restored_u + moved_p,
        remaining_unserved_users=sum(remaining_unserved_by_src.values()),
        infeasible_sources=tuple(sorted(remaining_unserved_by_src.keys())),
        total_transfer_cost=total_cost,
        before_metrics=before_metrics,
        after_metrics=after_metrics,
        constraint_check=check,
        allocation_policy=ALLOCATION_POLICY,
        explanation=tuple(explanation),
    )
