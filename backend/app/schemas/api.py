"""Pydantic v2 API and WebSocket schemas for NetPulse AI."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

ScenarioTypeDto = Literal[
    "congestion",
    "tower_outage",
    "traffic_spike",
    "backhaul_degradation",
    "signal_interference",
    "multi_tower_failure",
]
OptimizationStrategyDto = Literal["optimized", "greedy"]
SimulationActionDto = Literal["start", "pause", "resume", "step", "reset", "configure"]


class ErrorResponse(BaseModel):
    """Consistent structured API error envelope (never exposes stack traces)."""

    error_code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class NeighborLinkDto(BaseModel):
    neighbor_id: str
    distance_km: float
    handover_permitted: bool = True


class TowerTelemetryDto(BaseModel):
    """Observable per-tower telemetry (null on unavailable outage KPIs)."""

    tower_id: str
    name: str
    zone: str
    lat: float
    lon: float
    x: float
    y: float
    tick: int
    sim_timestamp: str
    status: Literal["operational", "degraded", "congested", "outage"]
    max_capacity_users: int
    radio_capacity_mbps: float
    backhaul_capacity_mbps: float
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
    is_anomaly: bool = False
    anomaly_score: float | None = None
    detection_method: str | None = None
    neighbors: list[NeighborLinkDto] = Field(default_factory=list)


class NetworkSummaryDto(BaseModel):
    run_id: str
    seed: int
    tick: int
    state_version: int
    sim_timestamp: str
    total_towers: int
    healthy_towers: int
    degraded_towers: int
    congested_towers: int
    offline_towers: int
    total_capacity_users: int
    total_native_demand: int
    total_served_customers: int
    total_unserved_customers: int
    total_redistributed_users: int
    estimated_degraded_customers: int
    estimated_affected_customers: int
    tower_availability_pct: float
    customer_service_availability_pct: float
    avg_latency_ms: float | None
    p95_latency_ms: float | None
    avg_packet_loss_pct: float | None
    network_health_score: float
    health_score_components: dict[str, float]
    active_incidents_by_severity: dict[str, int]
    active_incident_count: int
    recovered_incident_count: int
    resolved_incident_count: int
    synthetic_estimate_note: str = (
        "All telemetry, latency, packet loss, throughput, and customer impact values are synthetic model estimates."
    )


class TopologyEdgeDto(BaseModel):
    source: str
    target: str
    distance_km: float


class TopologyResponseDto(BaseModel):
    run_id: str
    seed: int
    tick: int
    state_version: int
    towers: list[TowerTelemetryDto]
    edges: list[TopologyEdgeDto]
    active_allocations: list[dict[str, Any]]


class TowerDetailResponseDto(BaseModel):
    run_id: str
    state_version: int
    tower: TowerTelemetryDto
    neighbor_statuses: list[dict[str, Any]]
    probable_diagnosis: dict[str, Any] | None
    customer_impact: dict[str, Any]
    recent_history: list[dict[str, Any]]


class ActiveScenarioDto(BaseModel):
    scenario_id: str
    scenario_type: ScenarioTypeDto
    target_tower_ids: list[str]
    severity: float
    start_tick: int
    duration_ticks: int
    end_tick: int


class SimulationStatusDto(BaseModel):
    run_id: str
    seed: int
    tick: int
    state_version: int
    sim_timestamp: str
    is_running: bool
    tick_interval_ms: int
    ml_status: str
    ml_model_loaded: bool
    active_scenarios: list[ActiveScenarioDto]
    active_allocation_count: int
    connected_ws_clients: int
    restart_policy: str = (
        "Single-process MVP: restart initializes a new simulation run while retaining historical DB records."
    )


class SimulationControlRequest(BaseModel):
    action: SimulationActionDto
    seed: int | None = Field(default=None, ge=0, le=2_147_483_647)
    tick_interval_ms: int | None = Field(default=None, ge=200, le=60000)


class ScenarioInjectRequest(BaseModel):
    scenario_type: ScenarioTypeDto
    target_tower_ids: list[str] | None = Field(default=None, min_length=1, max_length=30)
    severity: float = Field(default=0.85, ge=0.1, le=1.0)
    duration_ticks: int = Field(default=12, ge=1, le=200)
    start_tick: int | None = Field(default=None, ge=0, le=100_000)


class ScenarioClearRequest(BaseModel):
    scenario_id: str | None = None


class RecoveryPreviewRequest(BaseModel):
    allow_degraded_offload: bool = True


class RecoveryApplyRequest(BaseModel):
    plan_id: str = Field(..., min_length=4, max_length=80)
    strategy: OptimizationStrategyDto = "optimized"
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=128)


class HealthResponseDto(BaseModel):
    status: Literal["ok", "degraded"]
    app_name: str
    version: str
    environment: str
    simulation_mode: Literal["synthetic"] = "synthetic"
    default_seed: int
    run_id: str | None = None
    tick: int | None = None
    state_version: int | None = None
    simulation_running: bool = False
    database_connected: bool = False
    ml_model_loaded: bool = False
    ml_status: str = "uninitialized"
    ml_regenerate_command: str | None = None
    uptime_seconds: float
    timestamp: str
