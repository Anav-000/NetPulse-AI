"""Stateful NetPulse AI synthetic telecom digital twin engine.

Key guarantees:
  - Deterministic seeded execution with independent RNG streams (`SeedSequence`)
    for topology, normal demand, normal KPI noise, and scenario metadata.
  - Monotonic `state_version` + unique `run_id` that changes on `reset(seed)` so
    stale recovery plans can be rejected safely in later phases.
  - Immutable `clone_snapshot()` preventing external mutation of live state.
  - Persistent `RecoveryAllocation` records across ticks until changed or reset.
  - Strict isolation of latent scenario state from observable `TowerTelemetry`.
"""

from __future__ import annotations

import numpy as np

from app.simulation.models import (
    NetworkSnapshot,
    NetworkTopology,
    RecoveryAllocation,
    ScenarioDefinition,
    ScenarioType,
    TowerGroundTruth,
    TowerTelemetry,
)
from app.simulation.scenarios import (
    LatentTowerEffect,
    default_targets_for_scenario,
    resolve_tower_effects,
    validate_scenario,
)
from app.simulation.telemetry import (
    AR_RHO_DEMAND,
    AR_RHO_KPI,
    AR_SIGMA_DEMAND,
    advance_ar1,
    compute_native_demand,
    compute_network_totals,
    compute_tower_telemetry,
    sim_timestamp_for_tick,
)
from app.simulation.topology import build_topology


class SimulationEngine:
    """In-memory deterministic telecom digital twin engine (no DB/API coupling)."""

    def __init__(self, seed: int = 42, *, run_id_suffix: str | None = None) -> None:
        self._reset_counter = 0
        self._run_id_suffix = run_id_suffix
        self._seed: int = seed
        self._run_id: str = ""
        self._tick: int = 0
        self._state_version: int = 0
        self._scenario_seq: int = 0
        self._allocation_seq: int = 0

        self._topology: NetworkTopology
        self._tower_ids: tuple[str, ...]
        self._tower_index: dict[str, int]
        self._scenarios: list[ScenarioDefinition] = []
        self._allocations: list[RecoveryAllocation] = []

        # Independent RNG streams so scenario injection never perturbs normal draws.
        self._demand_rng: np.random.Generator
        self._kpi_rng: np.random.Generator
        self._scenario_rng: np.random.Generator

        # AR(1) state vectors cached for the current tick.
        self._demand_ar_z: np.ndarray
        self._lat_ar: np.ndarray
        self._loss_ar: np.ndarray
        self._rsrp_ar: np.ndarray
        self._bh_ar: np.ndarray

        self._latest_telemetry: tuple[TowerTelemetry, ...] = ()
        self._latest_effects: dict[str, LatentTowerEffect] = {}

        self.reset(seed)

    @property
    def seed(self) -> int:
        return self._seed

    @property
    def run_id(self) -> str:
        return self._run_id

    @property
    def tick(self) -> int:
        return self._tick

    @property
    def state_version(self) -> int:
        return self._state_version

    @property
    def topology(self) -> NetworkTopology:
        return self._topology

    @property
    def active_scenarios(self) -> tuple[ScenarioDefinition, ...]:
        """Return currently active scenarios (read-only tuple)."""
        return tuple(
            sc for sc in self._scenarios if sc.is_active_at(self._tick)
        )

    @property
    def all_scenarios(self) -> tuple[ScenarioDefinition, ...]:
        """Return all registered scenarios including scheduled/not-yet-active."""
        return tuple(self._scenarios)

    @property
    def active_allocations(self) -> tuple[RecoveryAllocation, ...]:
        """Return persistent recovery allocations (read-only tuple)."""
        return tuple(self._allocations)

    def reset(self, seed: int | None = None) -> NetworkSnapshot:
        """Reset simulation state, RNG streams, scenarios, and allocations."""
        if seed is not None:
            self._seed = int(seed)
        self._reset_counter += 1
        base_id = f"run-{self._seed}-{self._reset_counter}"
        self._run_id = (
            f"{base_id}-{self._run_id_suffix}" if self._run_id_suffix else base_id
        )
        self._tick = 0
        self._state_version += 1
        self._scenario_seq = 0
        self._allocation_seq = 0

        self._topology = build_topology(self._seed)
        self._tower_ids = tuple(t.tower_id for t in self._topology.towers)
        self._tower_index = {tid: idx for idx, tid in enumerate(self._tower_ids)}
        self._scenarios = []
        self._allocations = []

        self._demand_rng = np.random.default_rng(
            np.random.SeedSequence([self._seed, 2])
        )
        self._kpi_rng = np.random.default_rng(
            np.random.SeedSequence([self._seed, 3])
        )
        self._scenario_rng = np.random.default_rng(
            np.random.SeedSequence([self._seed, 4])
        )

        n = len(self._tower_ids)
        self._demand_ar_z = np.zeros(n, dtype=float)
        self._lat_ar = np.zeros(n, dtype=float)
        self._loss_ar = np.zeros(n, dtype=float)
        self._rsrp_ar = np.zeros(n, dtype=float)
        self._bh_ar = np.zeros(n, dtype=float)

        self._draw_tick_noise()
        self._recompute_current_snapshot()
        return self.clone_snapshot()

    def _draw_tick_noise(self) -> None:
        """Advance independent AR(1) normal demand and KPI noise vectors."""
        self._demand_ar_z = advance_ar1(
            self._demand_ar_z, self._demand_rng, AR_RHO_DEMAND, AR_SIGMA_DEMAND
        )
        self._lat_ar = advance_ar1(self._lat_ar, self._kpi_rng, AR_RHO_KPI, 1.8)
        self._loss_ar = advance_ar1(self._loss_ar, self._kpi_rng, AR_RHO_KPI, 0.04)
        self._rsrp_ar = advance_ar1(self._rsrp_ar, self._kpi_rng, AR_RHO_KPI, 1.4)
        self._bh_ar = advance_ar1(self._bh_ar, self._kpi_rng, AR_RHO_KPI, 0.025)

    def _resolve_effective_transfers(
        self,
        native_demands: dict[str, int],
    ) -> tuple[dict[str, int], dict[str, int]]:
        """Apply persistent allocations without exceeding native demand or double counting."""
        incoming: dict[str, int] = {tid: 0 for tid in self._tower_ids}
        outgoing: dict[str, int] = {tid: 0 for tid in self._tower_ids}
        remaining_native = dict(native_demands)

        for alloc in self._allocations:
            src = alloc.source_tower_id
            dst = alloc.target_tower_id
            if src not in remaining_native or dst not in incoming:
                continue
            moved = min(alloc.users, remaining_native[src])
            if moved <= 0:
                continue
            remaining_native[src] -= moved
            outgoing[src] += moved
            incoming[dst] += moved

        return incoming, outgoing

    def _recompute_current_snapshot(self) -> None:
        """Recompute observable telemetry for the current tick from cached AR noise."""
        effects = resolve_tower_effects(
            tuple(self._scenarios), self._tick, self._tower_ids
        )
        self._latest_effects = effects

        native_demands: dict[str, int] = {}
        for spec in self._topology.towers:
            idx = self._tower_index[spec.tower_id]
            eff = effects[spec.tower_id]
            native_demands[spec.tower_id] = compute_native_demand(
                spec=spec,
                tick=self._tick,
                demand_ar_z=float(self._demand_ar_z[idx]),
                demand_multiplier=eff.demand_multiplier,
                demand_add_users=eff.demand_add_users,
            )

        incoming, outgoing = self._resolve_effective_transfers(native_demands)

        rows: list[TowerTelemetry] = []
        for spec in self._topology.towers:
            tid = spec.tower_id
            idx = self._tower_index[tid]
            eff = effects[tid]
            kpi_noise = (
                float(self._lat_ar[idx]),
                float(self._loss_ar[idx]),
                float(self._rsrp_ar[idx]),
                float(self._bh_ar[idx]),
            )
            rows.append(
                compute_tower_telemetry(
                    spec=spec,
                    tick=self._tick,
                    native_offered_demand_users=native_demands[tid],
                    incoming_redistributed_users=incoming[tid],
                    outgoing_redistributed_users=outgoing[tid],
                    is_outage=eff.is_outage,
                    latency_add_ms=eff.latency_add_ms,
                    packet_loss_add_pct=eff.packet_loss_add_pct,
                    rsrp_drop_dbm=eff.rsrp_drop_dbm,
                    backhaul_add=eff.backhaul_add,
                    kpi_noise=kpi_noise,
                )
            )
        self._latest_telemetry = tuple(rows)

    def _prune_expired_scenarios(self) -> None:
        self._scenarios = [
            sc for sc in self._scenarios if self._tick < sc.end_tick
        ]

    def step(self) -> NetworkSnapshot:
        """Advance simulation by one tick, expiring finished scenarios."""
        self._tick += 1
        self._state_version += 1
        self._prune_expired_scenarios()
        self._draw_tick_noise()
        self._recompute_current_snapshot()
        return self.clone_snapshot()

    def inject_scenario(
        self,
        scenario_type: ScenarioType,
        *,
        target_tower_ids: tuple[str, ...] | list[str] | None = None,
        severity: float = 0.75,
        start_tick: int | None = None,
        duration_ticks: int = 12,
        scenario_id: str | None = None,
        description: str = "",
    ) -> ScenarioDefinition:
        """Register a validated failure scenario and immediately refresh state."""
        targets = (
            tuple(target_tower_ids)
            if target_tower_ids is not None
            else default_targets_for_scenario(self._topology, scenario_type)
        )
        effective_start = self._tick if start_tick is None else start_tick

        self._scenario_seq += 1
        sid = scenario_id or f"SCN-{self._seed}-{self._scenario_seq:03d}"

        if any(sc.scenario_id == sid for sc in self._scenarios):
            raise ValueError(f"Duplicate scenario_id: {sid}")

        definition = ScenarioDefinition(
            scenario_id=sid,
            scenario_type=scenario_type,
            target_tower_ids=targets,
            severity=float(severity),
            start_tick=int(effective_start),
            duration_ticks=int(duration_ticks),
            description=description,
        )
        validate_scenario(definition, self._topology)

        self._scenarios.append(definition)
        self._state_version += 1
        self._recompute_current_snapshot()
        return definition

    def clear_scenario(self, scenario_id: str | None = None) -> int:
        """Clear one scenario by ID, or all scenarios if `scenario_id` is None."""
        before = len(self._scenarios)
        if scenario_id is None:
            self._scenarios.clear()
        else:
            self._scenarios = [
                sc for sc in self._scenarios if sc.scenario_id != scenario_id
            ]
        removed = before - len(self._scenarios)
        if removed > 0:
            self._state_version += 1
            self._recompute_current_snapshot()
        return removed

    def set_recovery_allocations(
        self,
        allocations: list[tuple[str, str, int]] | list[RecoveryAllocation],
        *,
        note: str = "",
    ) -> tuple[RecoveryAllocation, ...]:
        """Replace persistent recovery allocations (interface for Phase 5 optimizer).

        Validates tower existence, non-self-loops, permitted adjacency, and
        non-negative integer user counts. Persists across subsequent ticks until
        explicitly updated, cleared, or reset.
        """
        validated: list[RecoveryAllocation] = []
        for item in allocations:
            if isinstance(item, RecoveryAllocation):
                src, dst, users, item_note = (
                    item.source_tower_id,
                    item.target_tower_id,
                    item.users,
                    item.note or note,
                )
            else:
                src, dst, users = item
                item_note = note

            if not isinstance(users, int) or isinstance(users, bool) or users < 0:
                raise ValueError(f"Allocation users must be non-negative int, got {users}")
            if users == 0:
                continue
            if src not in self._tower_index or dst not in self._tower_index:
                raise ValueError(f"Unknown tower in allocation: {src} -> {dst}")
            if src == dst:
                raise ValueError(f"Self-loop allocation not permitted: {src}")
            if not self._topology.are_neighbors(src, dst):
                raise ValueError(
                    f"Allocation edge not permitted (non-adjacent): {src} -> {dst}"
                )

            self._allocation_seq += 1
            validated.append(
                RecoveryAllocation(
                    allocation_id=f"ALC-{self._allocation_seq:04d}",
                    source_tower_id=src,
                    target_tower_id=dst,
                    users=users,
                    created_at_tick=self._tick,
                    note=item_note,
                )
            )

        self._allocations = validated
        self._state_version += 1
        self._recompute_current_snapshot()
        return tuple(self._allocations)

    def clear_recovery_allocations(self) -> int:
        """Remove all persistent recovery allocations."""
        removed = len(self._allocations)
        if removed > 0:
            self._allocations.clear()
            self._state_version += 1
            self._recompute_current_snapshot()
        return removed

    def project_allocations_snapshot(
        self,
        allocations: list[tuple[str, str, int]],
    ) -> NetworkSnapshot:
        """Read-only projection of hypothetical allocations using SAME tick noise & faults.

        Does NOT mutate `_allocations`, `_tick`, `_state_version`, or any RNG stream.
        """
        incoming: dict[str, int] = {tid: 0 for tid in self._tower_ids}
        outgoing: dict[str, int] = {tid: 0 for tid in self._tower_ids}
        native_demands: dict[str, int] = {}

        for spec in self._topology.towers:
            idx = self._tower_index[spec.tower_id]
            eff = self._latest_effects[spec.tower_id]
            native_demands[spec.tower_id] = compute_native_demand(
                spec=spec,
                tick=self._tick,
                demand_ar_z=float(self._demand_ar_z[idx]),
                demand_multiplier=eff.demand_multiplier,
                demand_add_users=eff.demand_add_users,
            )

        remaining_native = dict(native_demands)
        hypo_records: list[RecoveryAllocation] = []
        for k, (src, dst, users) in enumerate(allocations, start=1):
            if src not in remaining_native or dst not in incoming or users <= 0:
                continue
            moved = min(int(users), remaining_native[src])
            if moved <= 0:
                continue
            remaining_native[src] -= moved
            outgoing[src] += moved
            incoming[dst] += moved
            hypo_records.append(
                RecoveryAllocation(
                    allocation_id=f"PROJ-{k:04d}",
                    source_tower_id=src,
                    target_tower_id=dst,
                    users=moved,
                    created_at_tick=self._tick,
                    note="read-only projection",
                )
            )

        rows: list[TowerTelemetry] = []
        for spec in self._topology.towers:
            tid = spec.tower_id
            idx = self._tower_index[tid]
            eff = self._latest_effects[tid]
            kpi_noise = (
                float(self._lat_ar[idx]),
                float(self._loss_ar[idx]),
                float(self._rsrp_ar[idx]),
                float(self._bh_ar[idx]),
            )
            rows.append(
                compute_tower_telemetry(
                    spec=spec,
                    tick=self._tick,
                    native_offered_demand_users=native_demands[tid],
                    incoming_redistributed_users=incoming[tid],
                    outgoing_redistributed_users=outgoing[tid],
                    is_outage=eff.is_outage,
                    latency_add_ms=eff.latency_add_ms,
                    packet_loss_add_pct=eff.packet_loss_add_pct,
                    rsrp_drop_dbm=eff.rsrp_drop_dbm,
                    backhaul_add=eff.backhaul_add,
                    kpi_noise=kpi_noise,
                )
            )

        proj_tuple = tuple(rows)
        return NetworkSnapshot(
            run_id=self._run_id,
            seed=self._seed,
            tick=self._tick,
            state_version=self._state_version,
            sim_timestamp=sim_timestamp_for_tick(self._tick),
            topology=self._topology,
            telemetry=proj_tuple,
            active_allocations=tuple(hypo_records),
            totals=compute_network_totals(proj_tuple),
        )

    def clone_snapshot(self) -> NetworkSnapshot:
        """Return an immutable deep-copied snapshot of observable twin state.

        Because all inner objects are frozen dataclasses and tuples, external
        callers cannot mutate live simulation state through this snapshot.
        """
        totals = compute_network_totals(self._latest_telemetry)
        return NetworkSnapshot(
            run_id=self._run_id,
            seed=self._seed,
            tick=self._tick,
            state_version=self._state_version,
            sim_timestamp=sim_timestamp_for_tick(self._tick),
            topology=self._topology,
            telemetry=tuple(self._latest_telemetry),
            active_allocations=tuple(self._allocations),
            totals=totals,
        )

    def get_ground_truth_labels(self) -> dict[str, TowerGroundTruth]:
        """Return internal/evaluation-only fault labels for the current tick.

        WARNING: For ML evaluation and scenario tests ONLY. Must never be passed
        into ML feature vectors, threshold baselines, or root-cause rules.
        """
        labels: dict[str, TowerGroundTruth] = {}
        for tid in self._tower_ids:
            eff = self._latest_effects[tid]
            labels[tid] = TowerGroundTruth(
                tower_id=tid,
                tick=self._tick,
                is_anomalous=bool(eff.active_scenario_types),
                active_scenario_types=eff.active_scenario_types,
                primary_scenario_type=eff.primary_scenario_type,
                active_scenario_ids=eff.active_scenario_ids,
                max_severity=eff.max_severity,
            )
        return labels
