"""Failure scenario validation, latent effect injection, and overlap resolution.

IMPORTANT: `LatentTowerEffect` and scenario metadata are strictly internal to the
simulation engine and evaluation scripts. They MUST NEVER enter observable
telemetry models (`TowerTelemetry`), ML features, threshold baselines, or
root-cause classification rules.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.simulation.models import (
    ALL_SCENARIO_TYPES,
    NetworkTopology,
    ScenarioDefinition,
    ScenarioType,
)

# Deterministic precedence when multiple scenarios overlap on the same tower.
SCENARIO_PRECEDENCE: dict[ScenarioType, int] = {
    "multi_tower_failure": 1,
    "tower_outage": 2,
    "backhaul_degradation": 3,
    "signal_interference": 4,
    "traffic_spike": 5,
    "congestion": 6,
}


@dataclass(frozen=True)
class LatentTowerEffect:
    """Combined latent impairment acting on one tower at one tick."""

    is_outage: bool = False
    demand_multiplier: float = 1.0
    demand_add_users: float = 0.0
    latency_add_ms: float = 0.0
    packet_loss_add_pct: float = 0.0
    rsrp_drop_dbm: float = 0.0
    backhaul_add: float = 0.0
    active_scenario_types: tuple[ScenarioType, ...] = ()
    active_scenario_ids: tuple[str, ...] = ()
    primary_scenario_type: ScenarioType | None = None
    max_severity: float = 0.0


def validate_scenario(
    scenario: ScenarioDefinition,
    topology: NetworkTopology,
) -> None:
    """Validate scenario parameters against network topology and invariants."""
    if scenario.scenario_type not in ALL_SCENARIO_TYPES:
        raise ValueError(f"Unsupported scenario_type: {scenario.scenario_type}")
    if not (0.1 <= scenario.severity <= 1.0):
        raise ValueError(
            f"severity must be between 0.1 and 1.0, got {scenario.severity}"
        )
    if scenario.start_tick < 0:
        raise ValueError(
            f"start_tick must be >= 0, got {scenario.start_tick}"
        )
    if scenario.duration_ticks < 1:
        raise ValueError(
            f"duration_ticks must be >= 1, got {scenario.duration_ticks}"
        )
    if not scenario.target_tower_ids:
        raise ValueError("target_tower_ids must contain at least one tower ID")

    unique_targets = tuple(dict.fromkeys(scenario.target_tower_ids))
    if len(unique_targets) != len(scenario.target_tower_ids):
        raise ValueError("target_tower_ids must not contain duplicate IDs")

    valid_ids = {t.tower_id for t in topology.towers}
    unknown = [tid for tid in unique_targets if tid not in valid_ids]
    if unknown:
        raise ValueError(f"Unknown target tower IDs: {unknown}")

    if scenario.scenario_type == "multi_tower_failure" and len(unique_targets) < 2:
        raise ValueError(
            "multi_tower_failure requires at least 2 distinct target towers"
        )


def _effect_for_single_scenario(
    scenario: ScenarioDefinition,
    tick: int,
) -> LatentTowerEffect:
    """Compute latent parameter deltas for a single active scenario at `tick`."""
    sev = scenario.severity
    elapsed = tick - scenario.start_tick
    stype = scenario.scenario_type

    if stype == "congestion":
        # Gradual ramp over first 3 ticks, then sustained overload.
        ramp = min(1.0, (elapsed + 1) / 3.0)
        return LatentTowerEffect(
            demand_multiplier=1.0 + (0.55 + 0.50 * sev) * ramp,
            latency_add_ms=(8.0 + 18.0 * sev) * ramp,
            packet_loss_add_pct=(0.6 + 1.8 * sev) * ramp,
            backhaul_add=(0.06 + 0.14 * sev) * ramp,
        )

    if stype == "tower_outage" or stype == "multi_tower_failure":
        return LatentTowerEffect(is_outage=True)

    if stype == "traffic_spike":
        # Immediate step surge simulating sudden burst demand (e.g. live event).
        return LatentTowerEffect(
            demand_multiplier=1.0 + (0.70 + 0.70 * sev),
            latency_add_ms=10.0 + 20.0 * sev,
            packet_loss_add_pct=0.8 + 1.6 * sev,
            backhaul_add=0.08 + 0.12 * sev,
        )

    if stype == "backhaul_degradation":
        # Transport link impairment: high latency, loss & backhaul util; normal demand & RSRP.
        return LatentTowerEffect(
            latency_add_ms=60.0 + 145.0 * sev,
            packet_loss_add_pct=2.8 + 7.2 * sev,
            backhaul_add=0.28 + 0.36 * sev,
        )

    if stype == "signal_interference":
        # RF interference: sharp RSRP drop + packet loss + mild latency; normal demand.
        return LatentTowerEffect(
            rsrp_drop_dbm=16.0 + 22.0 * sev,
            packet_loss_add_pct=1.6 + 4.4 * sev,
            latency_add_ms=5.0 + 12.0 * sev,
        )

    raise ValueError(f"Unsupported scenario_type: {stype}")


def resolve_tower_effects(
    scenarios: tuple[ScenarioDefinition, ...],
    tick: int,
    tower_ids: tuple[str, ...],
) -> dict[str, LatentTowerEffect]:
    """Deterministically combine overlapping active scenarios per tower.

    Conflict-resolution rules:
      - `is_outage`: logical OR (outage dominates all active KPIs).
      - `demand_multiplier`: multiplicative product, capped at 3.0.
      - Additive KPI deltas (`latency`, `packet_loss`, `rsrp_drop`, `backhaul`):
        summed across active scenarios with safe physical caps.
      - Ground-truth `primary_scenario_type`: selected via `SCENARIO_PRECEDENCE`.
    """
    active = [sc for sc in scenarios if sc.is_active_at(tick)]
    # Deterministic order by scenario_id ensures identical overlap resolution.
    active.sort(key=lambda s: (SCENARIO_PRECEDENCE[s.scenario_type], s.scenario_id))

    result: dict[str, LatentTowerEffect] = {}
    for tid in tower_ids:
        matching = [sc for sc in active if tid in sc.target_tower_ids]
        if not matching:
            result[tid] = LatentTowerEffect()
            continue

        is_outage = False
        demand_mult = 1.0
        demand_add = 0.0
        lat_add = 0.0
        loss_add = 0.0
        rsrp_drop = 0.0
        bh_add = 0.0
        types_seen: list[ScenarioType] = []
        ids_seen: list[str] = []
        max_sev = 0.0

        for sc in matching:
            eff = _effect_for_single_scenario(sc, tick)
            if eff.is_outage:
                is_outage = True
            demand_mult *= eff.demand_multiplier
            demand_add += eff.demand_add_users
            lat_add += eff.latency_add_ms
            loss_add += eff.packet_loss_add_pct
            rsrp_drop += eff.rsrp_drop_dbm
            bh_add += eff.backhaul_add
            if sc.scenario_type not in types_seen:
                types_seen.append(sc.scenario_type)
            ids_seen.append(sc.scenario_id)
            max_sev = max(max_sev, sc.severity)

        ordered_types = tuple(
            sorted(types_seen, key=lambda t: SCENARIO_PRECEDENCE[t])
        )
        result[tid] = LatentTowerEffect(
            is_outage=is_outage,
            demand_multiplier=min(demand_mult, 3.0),
            demand_add_users=demand_add,
            latency_add_ms=min(lat_add, 900.0),
            packet_loss_add_pct=min(loss_add, 85.0),
            rsrp_drop_dbm=min(rsrp_drop, 45.0),
            backhaul_add=min(bh_add, 0.85),
            active_scenario_types=ordered_types,
            active_scenario_ids=tuple(ids_seen),
            primary_scenario_type=ordered_types[0] if ordered_types else None,
            max_severity=max_sev,
        )

    return result


def default_targets_for_scenario(
    topology: NetworkTopology,
    scenario_type: ScenarioType,
) -> tuple[str, ...]:
    """Select deterministic, meaningful default target towers for a scenario."""
    by_zone: dict[str, list[str]] = {}
    for t in topology.towers:
        by_zone.setdefault(t.zone, []).append(t.tower_id)

    if scenario_type == "congestion":
        return (by_zone["core_cbd"][0], by_zone["core_cbd"][1])
    if scenario_type == "tower_outage":
        return (by_zone["tech_corridor"][0],)
    if scenario_type == "traffic_spike":
        return (by_zone["dense_residential"][0],)
    if scenario_type == "backhaul_degradation":
        return (by_zone["transit_ring"][0], by_zone["transit_ring"][1])
    if scenario_type == "signal_interference":
        return (by_zone["core_cbd"][2],)
    if scenario_type == "multi_tower_failure":
        # Pick a tower and one of its direct neighbors to create realistic shared-neighbor contention.
        anchor = topology.get_tower(by_zone["core_cbd"][0])
        neighbor = anchor.neighbors[0].neighbor_id
        return (anchor.tower_id, neighbor)
    raise ValueError(f"Unsupported scenario_type: {scenario_type}")
