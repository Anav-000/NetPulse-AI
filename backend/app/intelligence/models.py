"""Strongly typed domain models for incident intelligence and customer impact.

All service degradation and affected-customer figures are synthetic estimates.
Root causes are always labeled `confirmation_status = "probable_unconfirmed"`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

ProbableCause = Literal[
    "tower_outage",
    "congestion",
    "backhaul_degradation",
    "signal_interference",
    "unknown_anomaly",
]

IncidentSeverity = Literal["low", "medium", "high", "critical"]
IncidentPriority = Literal["P4", "P3", "P2", "P1"]
IncidentLifecycleStatus = Literal["active", "recovered", "resolved"]
CombinedDetectionMethod = Literal[
    "heartbeat_outage",
    "isolation_forest",
    "threshold_safety_net",
    "combined_ml_and_threshold",
]

CONFIRMATION_STATUS_UNCONFIRMED: Literal["probable_unconfirmed"] = "probable_unconfirmed"

ROOT_CAUSE_CAVEAT = (
    "Probable cause inferred from observable synthetic KPIs and topology only; "
    "field diagnostics are required to confirm actual root cause."
)


@dataclass(frozen=True)
class EvidenceItem:
    """One structured observable KPI observation supporting or weakening a cause."""

    metric: str
    observed_value: float | str | None
    threshold: float | str | None
    direction: Literal["above", "below", "missing", "info"]
    contribution: float
    message: str


@dataclass(frozen=True)
class NeighborContext:
    """Observable health summary of adjacent towers at the current tick."""

    total_neighbors: int
    operational_neighbors: int
    offline_neighbors: int
    high_latency_neighbors: int
    congested_neighbors: int
    avg_neighbor_latency_ms: float | None
    avg_neighbor_utilization: float | None
    summary: str


@dataclass(frozen=True)
class RootCauseDiagnosis:
    """Explainable probable root cause output (zero latent fault fields)."""

    tower_id: str
    primary_cause: ProbableCause
    alternative_causes: tuple[tuple[ProbableCause, float], ...]
    evidence_strength: float  # heuristic rule score [0.0, 1.0], NOT a probability
    evidence: tuple[EvidenceItem, ...]
    neighbor_context: NeighborContext
    recommended_actions: tuple[str, ...]
    confirmation_status: Literal["probable_unconfirmed"] = CONFIRMATION_STATUS_UNCONFIRMED
    caveat: str = ROOT_CAUSE_CAVEAT


@dataclass(frozen=True)
class TowerCustomerImpact:
    """Exact simulator counts separated from synthetic estimated service degradation."""

    tower_id: str
    offered_demand_users: int       # exact effective demand at tower
    served_users: int               # exact simulator served count
    disconnected_customers: int     # exact simulator unserved count
    degraded_customers: int         # synthetic estimate (subset of served_users)
    affected_customers: int         # disconnected + degraded (deduplicated)
    service_degradation_pct: float  # synthetic degradation index [0.0, 100.0]
    data_completeness: Literal["complete", "unavailable_outage"]


@dataclass(frozen=True)
class SeverityFactor:
    """Transparent contribution to an incident's severity score."""

    name: str
    points: float
    max_points: float
    detail: str


@dataclass(frozen=True)
class SeverityAssessment:
    """Explainable severity and priority derived from operational impact."""

    severity: IncidentSeverity
    priority: IncidentPriority
    score: float
    factors: tuple[SeverityFactor, ...]
    explanation: str


@dataclass(frozen=True)
class IncidentRecord:
    """Deduplicated incident entity tracked across simulation ticks."""

    incident_id: str
    dedup_key: str
    run_id: str
    tower_ids: tuple[str, ...]
    detection_method: CombinedDetectionMethod
    ml_detected: bool
    threshold_detected: bool
    ml_anomaly_score: float | None
    diagnosis: RootCauseDiagnosis
    severity_assessment: SeverityAssessment
    current_impact: TowerCustomerImpact
    peak_affected_customers: int
    peak_disconnected_customers: int
    peak_severity: IncidentSeverity
    first_seen_tick: int
    last_seen_tick: int
    recovered_at_tick: int | None
    resolved_at_tick: int | None
    occurrence_count: int
    consecutive_normal_ticks: int
    status: IncidentLifecycleStatus
    cause_history: tuple[ProbableCause, ...]


@dataclass(frozen=True)
class NetworkHealthSummary:
    """Snapshot-grounded network-wide health and deduplicated customer impact."""

    run_id: str
    tick: int
    state_version: int
    total_towers: int
    healthy_towers: int
    degraded_towers: int
    congested_towers: int
    offline_towers: int
    total_native_demand: int
    total_served_customers: int
    total_unserved_customers: int
    estimated_degraded_customers: int
    estimated_affected_customers: int
    tower_availability_pct: float
    customer_service_availability_pct: float
    network_health_score: float
    health_score_components: dict[str, float]
    active_incidents_by_severity: dict[IncidentSeverity, int]
    active_incident_count: int
    recovered_incident_count: int
    resolved_incident_count: int
