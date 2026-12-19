"""Synthetic customer impact, incident severity/priority, and network health formulas.

Exact simulator counts (`served_users`, `unserved_users`) are kept strictly
distinct from synthetic estimates (`degraded_customers`, `service_degradation_pct`,
`network_health_score`).
"""

from __future__ import annotations

from dataclasses import dataclass

from app.intelligence.models import (
    IncidentPriority,
    IncidentSeverity,
    NetworkHealthSummary,
    SeverityAssessment,
    SeverityFactor,
    TowerCustomerImpact,
)
from app.ml.features import is_heartbeat_unavailable
from app.simulation.models import NetworkSnapshot, TowerTelemetry


@dataclass(frozen=True)
class SeverityConfig:
    """Configurable thresholds for transparent severity & priority scoring (0–100)."""

    critical_min_score: float = 65.0
    high_min_score: float = 42.0
    medium_min_score: float = 20.0
    min_degradation_for_affected: float = 0.05  # 5% threshold avoids AR(1) noise inflation


DEFAULT_SEVERITY_CONFIG = SeverityConfig()


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def estimate_tower_impact(
    telemetry: TowerTelemetry,
    *,
    cfg: SeverityConfig = DEFAULT_SEVERITY_CONFIG,
) -> TowerCustomerImpact:
    """Compute exact disconnected counts and estimated degraded/affected customers."""
    disconnected = max(0, int(telemetry.unserved_users))
    served = max(0, int(telemetry.served_users))
    offered = max(0, int(telemetry.offered_demand_users))

    if is_heartbeat_unavailable(telemetry):
        # Unavailable tower serves 0 customers; all offered demand is disconnected.
        return TowerCustomerImpact(
            tower_id=telemetry.tower_id,
            offered_demand_users=offered,
            served_users=0,
            disconnected_customers=disconnected,
            degraded_customers=0,
            affected_customers=disconnected,
            service_degradation_pct=100.0 if offered > 0 else 0.0,
            data_completeness="unavailable_outage",
        )

    assert telemetry.latency_ms is not None
    assert telemetry.packet_loss_pct is not None
    assert telemetry.signal_strength_dbm is not None

    lat_deg = _clamp01((telemetry.latency_ms - 35.0) / 145.0)
    loss_deg = _clamp01((telemetry.packet_loss_pct - 0.5) / 8.0)
    rsrp_deg = _clamp01((-88.0 - telemetry.signal_strength_dbm) / 24.0)
    util_deg = _clamp01((telemetry.utilization - 0.80) / 0.20)

    # Weighted synthetic degradation ratio in [0, 1].
    deg_ratio = _clamp01(
        0.35 * lat_deg + 0.30 * loss_deg + 0.20 * rsrp_deg + 0.15 * util_deg
    )
    if deg_ratio < cfg.min_degradation_for_affected:
        degraded = 0
    else:
        degraded = min(served, max(0, int(round(served * deg_ratio))))

    affected = min(offered, disconnected + degraded)
    return TowerCustomerImpact(
        tower_id=telemetry.tower_id,
        offered_demand_users=offered,
        served_users=served,
        disconnected_customers=disconnected,
        degraded_customers=degraded,
        affected_customers=affected,
        service_degradation_pct=round(deg_ratio * 100.0, 2),
        data_completeness="complete",
    )


def severity_to_priority(severity: IncidentSeverity) -> IncidentPriority:
    """Map severity class to operational NOC priority."""
    if severity == "critical":
        return "P1"
    if severity == "high":
        return "P2"
    if severity == "medium":
        return "P3"
    return "P4"


def assess_incident_severity(
    *,
    impact: TowerCustomerImpact,
    total_native_demand: int,
    occurrence_count: int,
    affected_tower_count: int,
    congested_neighbor_count: int,
    is_outage: bool,
    cfg: SeverityConfig = DEFAULT_SEVERITY_CONFIG,
) -> SeverityAssessment:
    """Compute explainable severity & priority from operational impact (0–100 pts).

    An ML anomaly score alone contributes ZERO severity points, preventing
    low-impact statistical outliers from being mislabeled as critical outages.
    """
    denom = max(1, total_native_demand)
    affected_share = impact.affected_customers / denom
    unserved_share = impact.disconnected_customers / denom

    # 1. Affected customer share (0–30 pts)
    f_affected = round(_clamp01(affected_share / 0.08) * 30.0, 2)
    # 2. Unserved/disconnected demand (0–25 pts)
    f_unserved = round(
        max(
            _clamp01(unserved_share / 0.05),
            _clamp01(impact.disconnected_customers / 800.0),
        )
        * 25.0,
        2,
    )
    if is_outage and impact.disconnected_customers > 0:
        f_unserved = max(f_unserved, 18.0)
    # 3. Service quality degradation (0–20 pts)
    f_quality = round((impact.service_degradation_pct / 100.0) * 20.0, 2)
    # 4. Persistence / duration (0–10 pts)
    f_persist = round(_clamp01(max(0, occurrence_count - 1) / 8.0) * 10.0, 2)
    # 5. Blast radius / tower count (0–10 pts)
    f_radius = round(_clamp01(affected_tower_count / 3.0) * 10.0, 2)
    # 6. Cascading congestion risk (0–5 pts)
    f_cascade = round(_clamp01(congested_neighbor_count / 3.0) * 5.0, 2)

    score = round(
        min(100.0, f_affected + f_unserved + f_quality + f_persist + f_radius + f_cascade),
        2,
    )

    if score >= cfg.critical_min_score:
        severity: IncidentSeverity = "critical"
    elif score >= cfg.high_min_score:
        severity = "high"
    elif score >= cfg.medium_min_score:
        severity = "medium"
    else:
        severity = "low"

    priority = severity_to_priority(severity)
    factors = (
        SeverityFactor(
            name="affected_customer_share",
            points=f_affected,
            max_points=30.0,
            detail=f"{impact.affected_customers} affected ({affected_share*100:.2f}% of network demand).",
        ),
        SeverityFactor(
            name="unserved_demand",
            points=f_unserved,
            max_points=25.0,
            detail=f"{impact.disconnected_customers} unserved/disconnected ({unserved_share*100:.2f}% of demand).",
        ),
        SeverityFactor(
            name="service_degradation",
            points=f_quality,
            max_points=20.0,
            detail=f"Estimated service degradation index {impact.service_degradation_pct:.1f}%.",
        ),
        SeverityFactor(
            name="fault_persistence",
            points=f_persist,
            max_points=10.0,
            detail=f"Observed across {occurrence_count} tick(s).",
        ),
        SeverityFactor(
            name="blast_radius",
            points=f_radius,
            max_points=10.0,
            detail=f"{affected_tower_count} tower(s) impacted in incident group.",
        ),
        SeverityFactor(
            name="cascading_risk",
            points=f_cascade,
            max_points=5.0,
            detail=f"{congested_neighbor_count} adjacent tower(s) heavily loaded (>= 85%).",
        ),
    )
    explanation = (
        f"Score {score:.1f}/100 -> {severity.upper()} ({priority}): "
        f"{impact.disconnected_customers} unserved, {impact.degraded_customers} est. degraded, "
        f"{impact.service_degradation_pct:.1f}% degradation over {occurrence_count} tick(s)."
    )
    return SeverityAssessment(
        severity=severity,
        priority=priority,
        score=score,
        factors=factors,
        explanation=explanation,
    )


def aggregate_network_health(
    snapshot: NetworkSnapshot,
    *,
    active_incidents_by_severity: dict[IncidentSeverity, int] | None = None,
    active_incident_count: int = 0,
    recovered_incident_count: int = 0,
    resolved_incident_count: int = 0,
    cfg: SeverityConfig = DEFAULT_SEVERITY_CONFIG,
) -> NetworkHealthSummary:
    """Aggregate network health directly from snapshot towers (never from incidents).

    Composite Network Health Score (0–100):
      - 40%: Customer service availability (demand-weighted: served / native demand)
      - 20%: Tower availability (tower-weighted: active_towers / total_towers)
      - 20%: Active-tower latency health (equal-weighted across online towers)
      - 20%: Active-tower packet loss health (equal-weighted across online towers)
    """
    total_towers = len(snapshot.telemetry)
    healthy = 0
    degraded = 0
    congested = 0
    offline = 0

    total_native = 0
    total_served = 0
    total_unserved = 0
    est_degraded = 0
    lat_scores: list[float] = []
    loss_scores: list[float] = []

    for tel in snapshot.telemetry:
        total_native += tel.native_offered_demand_users
        total_served += tel.served_users
        total_unserved += tel.unserved_users

        if tel.status == "operational":
            healthy += 1
        elif tel.status == "degraded":
            degraded += 1
        elif tel.status == "congested":
            congested += 1
        else:
            offline += 1

        impact = estimate_tower_impact(tel, cfg=cfg)
        est_degraded += impact.degraded_customers

        if not is_heartbeat_unavailable(tel):
            assert tel.latency_ms is not None and tel.packet_loss_pct is not None
            lat_scores.append(1.0 - _clamp01((tel.latency_ms - 30.0) / 170.0))
            loss_scores.append(1.0 - _clamp01((tel.packet_loss_pct - 0.3) / 8.0))

    # Deduplicated network-wide affected count bounded strictly by total_native.
    est_affected = min(total_native, total_unserved + est_degraded)

    tower_avail = (
        ((total_towers - offline) / total_towers) * 100.0 if total_towers > 0 else 0.0
    )
    customer_avail = (
        (total_served / total_native) * 100.0 if total_native > 0 else 100.0
    )

    c_avail_component = (customer_avail / 100.0) * 40.0
    t_avail_component = (tower_avail / 100.0) * 20.0
    lat_component = (
        (sum(lat_scores) / len(lat_scores)) * 20.0 if lat_scores else 0.0
    )
    loss_component = (
        (sum(loss_scores) / len(loss_scores)) * 20.0 if loss_scores else 0.0
    )

    health_score = round(
        max(0.0, min(100.0, c_avail_component + t_avail_component + lat_component + loss_component)),
        2,
    )

    sev_counts: dict[IncidentSeverity, int] = {
        "critical": 0,
        "high": 0,
        "medium": 0,
        "low": 0,
    }
    if active_incidents_by_severity:
        for k, v in active_incidents_by_severity.items():
            sev_counts[k] = v

    return NetworkHealthSummary(
        run_id=snapshot.run_id,
        tick=snapshot.tick,
        state_version=snapshot.state_version,
        total_towers=total_towers,
        healthy_towers=healthy,
        degraded_towers=degraded,
        congested_towers=congested,
        offline_towers=offline,
        total_native_demand=total_native,
        total_served_customers=total_served,
        total_unserved_customers=total_unserved,
        estimated_degraded_customers=est_degraded,
        estimated_affected_customers=est_affected,
        tower_availability_pct=round(tower_avail, 2),
        customer_service_availability_pct=round(customer_avail, 2),
        network_health_score=health_score,
        health_score_components={
            "customer_availability_40": round(c_avail_component, 2),
            "tower_availability_20": round(t_avail_component, 2),
            "latency_health_20": round(lat_component, 2),
            "packet_loss_health_20": round(loss_component, 2),
        },
        active_incidents_by_severity=sev_counts,
        active_incident_count=active_incident_count,
        recovered_incident_count=recovered_incident_count,
        resolved_incident_count=resolved_incident_count,
    )
