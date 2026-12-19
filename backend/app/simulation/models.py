"""Strongly typed domain models for the NetPulse AI synthetic digital twin.

All customer counts, RF measurements, latencies, packet loss percentages, and
throughput figures are synthetic model estimates generated for simulation only.
Observable telemetry models (`TowerTelemetry`, `NetworkSnapshot`) deliberately
exclude ground-truth fault labels and latent scenario injection fields.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

ZoneId = Literal[
    "core_cbd",
    "tech_corridor",
    "dense_residential",
    "transit_ring",
    "suburban_edge",
]

TowerStatus = Literal["operational", "degraded", "congested", "outage"]

ScenarioType = Literal[
    "congestion",
    "tower_outage",
    "traffic_spike",
    "backhaul_degradation",
    "signal_interference",
    "multi_tower_failure",
]

ALL_ZONES: tuple[ZoneId, ...] = (
    "core_cbd",
    "tech_corridor",
    "dense_residential",
    "transit_ring",
    "suburban_edge",
)

ALL_SCENARIO_TYPES: tuple[ScenarioType, ...] = (
    "congestion",
    "tower_outage",
    "traffic_spike",
    "backhaul_degradation",
    "signal_interference",
    "multi_tower_failure",
)


@dataclass(frozen=True)
class NeighborLink:
    """Directed view of a symmetric inter-tower handover edge."""

    neighbor_id: str
    distance_km: float
    handover_permitted: bool = True


@dataclass(frozen=True)
class TowerSpec:
    """Immutable physical and baseline characteristics of a synthetic tower."""

    tower_id: str
    name: str
    zone: ZoneId
    lat: float
    lon: float
    x: float
    y: float
    max_capacity_users: int
    radio_capacity_mbps: float
    backhaul_capacity_mbps: float
    base_latency_ms: float
    base_rsrp_dbm: float
    diurnal_phase_rad: float
    baseline_load_ratio: float
    neighbors: tuple[NeighborLink, ...]

    @property
    def neighbor_ids(self) -> tuple[str, ...]:
        return tuple(link.neighbor_id for link in self.neighbors)


@dataclass(frozen=True)
class NetworkTopology:
    """Deterministic, connected 30-tower synthetic metro network graph."""

    seed: int
    towers: tuple[TowerSpec, ...]
    edges: tuple[tuple[str, str, float], ...]  # canonical (u < v, dist_km)

    def tower_map(self) -> dict[str, TowerSpec]:
        return {tower.tower_id: tower for tower in self.towers}

    def get_tower(self, tower_id: str) -> TowerSpec:
        for tower in self.towers:
            if tower.tower_id == tower_id:
                return tower
        raise KeyError(f"Unknown tower_id: {tower_id}")

    def are_neighbors(self, tower_a: str, tower_b: str) -> bool:
        if tower_a == tower_b:
            return False
        spec = self.get_tower(tower_a)
        return any(link.neighbor_id == tower_b for link in spec.neighbors)


@dataclass(frozen=True)
class TowerTelemetry:
    """Observable per-tower KPI snapshot for a single simulation tick.

    Explicitly contains zero latent fault labels or scenario metadata.
    When `status == "outage"`, unavailable RF/transport metrics are `None`
    rather than misleading zero-valued healthy readings.
    """

    tower_id: str
    zone: ZoneId
    tick: int
    sim_timestamp: str
    status: TowerStatus
    max_capacity_users: int
    native_offered_demand_users: int
    incoming_redistributed_users: int
    outgoing_redistributed_users: int
    offered_demand_users: int
    served_users: int
    unserved_users: int
    connected_users: int
    utilization: float
    offered_load_ratio: float
    latency_ms: float | None
    packet_loss_pct: float | None
    signal_strength_dbm: float | None
    throughput_mbps: float | None
    backhaul_utilization: float | None
    tower_availability: float


@dataclass(frozen=True)
class RecoveryAllocation:
    """Persistent simulated handover allocation across ticks (no optimizer here)."""

    allocation_id: str
    source_tower_id: str
    target_tower_id: str
    users: int
    created_at_tick: int
    note: str = ""


@dataclass(frozen=True)
class NetworkTotals:
    """Network-wide customer accounting and status aggregates."""

    total_towers: int
    operational_towers: int
    degraded_towers: int
    congested_towers: int
    outage_towers: int
    total_capacity_users: int
    total_native_offered_demand: int
    total_redistributed_users: int
    total_served_users: int
    total_unserved_users: int
    tower_availability_pct: float
    user_availability_pct: float


@dataclass(frozen=True)
class NetworkSnapshot:
    """Read-only deep-copied snapshot safe for preview, ML, and optimization."""

    run_id: str
    seed: int
    tick: int
    state_version: int
    sim_timestamp: str
    topology: NetworkTopology
    telemetry: tuple[TowerTelemetry, ...]
    active_allocations: tuple[RecoveryAllocation, ...]
    totals: NetworkTotals

    def telemetry_map(self) -> dict[str, TowerTelemetry]:
        return {item.tower_id: item for item in self.telemetry}


@dataclass(frozen=True)
class ScenarioDefinition:
    """Validated input specification for injecting a synthetic failure scenario."""

    scenario_id: str
    scenario_type: ScenarioType
    target_tower_ids: tuple[str, ...]
    severity: float
    start_tick: int
    duration_ticks: int
    description: str = ""

    @property
    def end_tick(self) -> int:
        """Exclusive expiration tick."""
        return self.start_tick + self.duration_ticks

    def is_active_at(self, tick: int) -> bool:
        return self.start_tick <= tick < self.end_tick


@dataclass(frozen=True)
class TowerGroundTruth:
    """Internal/evaluation-only fault ground truth (NEVER exposed in telemetry)."""

    tower_id: str
    tick: int
    is_anomalous: bool
    active_scenario_types: tuple[ScenarioType, ...]
    primary_scenario_type: ScenarioType | None
    active_scenario_ids: tuple[str, ...]
    max_severity: float
