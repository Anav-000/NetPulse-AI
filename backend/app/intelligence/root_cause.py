"""Explainable rule-based probable root cause classification.

Operates strictly on observable `TowerTelemetry` and `NetworkTopology`.
Never accesses latent fault fields, scenario names, severities, or ground truth.
Heuristic `evidence_strength` values (0.0–1.0) reflect rule-match strength only
and MUST NOT be interpreted as calibrated statistical probabilities.
"""

from __future__ import annotations

from app.intelligence.models import (
    CONFIRMATION_STATUS_UNCONFIRMED,
    EvidenceItem,
    NeighborContext,
    ProbableCause,
    RootCauseDiagnosis,
)
from app.ml.features import is_heartbeat_unavailable
from app.simulation.models import NetworkTopology, TowerTelemetry

MIN_PRIMARY_EVIDENCE = 0.40
MIN_ALTERNATIVE_EVIDENCE = 0.35

RECOMMENDED_ACTIONS: dict[ProbableCause, tuple[str, ...]] = {
    "tower_outage": (
        "Preview and execute capacity-aware traffic offload to operational adjacent towers.",
        "Verify site power supply, BBU/RRU heartbeat alarms, and fiber backhaul status.",
        "Dispatch field maintenance only after remote reset checks fail.",
    ),
    "congestion": (
        "Evaluate traffic load-balancing plan to shift excess offered demand to lower-load neighbors.",
        "Check temporary event/busy-hour surges and carrier aggregation capacity.",
        "Monitor queueing latency and unserved demand overflow after offload.",
    ),
    "backhaul_degradation": (
        "Inspect microwave/fiber transport link utilization, CRC errors, and packet drops.",
        "Verify whether adjacent sites share an aggregation router or backhaul ring.",
        "Reroute transport traffic if backup backhaul path is available.",
    ),
    "signal_interference": (
        "Run spectrum scan for external RF interference or passive intermodulation (PIM).",
        "Review neighbor PCI conflicts, antenna tilt, and transmit power settings.",
        "Consider temporary traffic steering away from the degraded sector.",
    ),
    "unknown_anomaly": (
        "Inspect raw KPI history and compare against recent maintenance or configuration changes.",
        "Check neighbor sites for correlated anomalies before classifying the fault.",
        "Collect extended diagnostic logs; observable KPIs do not match a known fault pattern.",
    ),
}


def build_neighbor_context(
    tower_id: str,
    telemetry_by_id: dict[str, TowerTelemetry],
    topology: NetworkTopology,
) -> NeighborContext:
    """Summarize observable health of adjacent towers."""
    spec = topology.get_tower(tower_id)
    total = len(spec.neighbors)
    operational = 0
    offline = 0
    high_lat = 0
    congested = 0
    lats: list[float] = []
    utils: list[float] = []

    for link in spec.neighbors:
        nbr = telemetry_by_id.get(link.neighbor_id)
        if nbr is None:
            continue
        if is_heartbeat_unavailable(nbr):
            offline += 1
            continue
        operational += 1
        utils.append(nbr.utilization)
        if nbr.latency_ms is not None:
            lats.append(nbr.latency_ms)
            if nbr.latency_ms >= 55.0:
                high_lat += 1
        if nbr.offered_load_ratio >= 0.85 or nbr.utilization >= 0.85:
            congested += 1

    avg_lat = round(sum(lats) / len(lats), 2) if lats else None
    avg_util = round(sum(utils) / len(utils), 4) if utils else None

    if total == 0:
        summary = "Isolated tower with no mapped neighbors."
    else:
        parts = [f"{operational}/{total} neighbors operational"]
        if offline > 0:
            parts.append(f"{offline} offline")
        if congested > 0:
            parts.append(f"{congested} heavily loaded")
        if high_lat > 0:
            parts.append(f"{high_lat} elevated latency")
        if avg_lat is not None:
            parts.append(f"avg neighbor latency {avg_lat:.1f} ms")
        summary = "; ".join(parts) + "."

    return NeighborContext(
        total_neighbors=total,
        operational_neighbors=operational,
        offline_neighbors=offline,
        high_latency_neighbors=high_lat,
        congested_neighbors=congested,
        avg_neighbor_latency_ms=avg_lat,
        avg_neighbor_utilization=avg_util,
        summary=summary,
    )


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def classify_root_cause(
    telemetry: TowerTelemetry,
    telemetry_by_id: dict[str, TowerTelemetry],
    topology: NetworkTopology,
) -> RootCauseDiagnosis:
    """Infer probable root cause(s) strictly from observable KPIs and topology."""
    nbr_ctx = build_neighbor_context(telemetry.tower_id, telemetry_by_id, topology)

    # Case 1: Unavailable tower / missing active KPIs -> probable tower outage.
    if is_heartbeat_unavailable(telemetry):
        evidence = (
            EvidenceItem(
                metric="tower_availability",
                observed_value=telemetry.tower_availability,
                threshold=1.0,
                direction="below",
                contribution=0.65,
                message="Tower heartbeat unavailable (availability = 0.0).",
            ),
            EvidenceItem(
                metric="active_kpis",
                observed_value=None,
                threshold="present",
                direction="missing",
                contribution=0.30,
                message=(
                    "Latency, packet loss, RSRP, throughput, and backhaul metrics "
                    "are unavailable (not treated as healthy zeros)."
                ),
            ),
            EvidenceItem(
                metric="unserved_users",
                observed_value=telemetry.unserved_users,
                threshold=0,
                direction="above",
                contribution=0.0,
                message=f"{telemetry.unserved_users} users currently unserved at this site.",
            ),
        )
        return RootCauseDiagnosis(
            tower_id=telemetry.tower_id,
            primary_cause="tower_outage",
            alternative_causes=(),
            evidence_strength=0.95,
            evidence=evidence,
            neighbor_context=nbr_ctx,
            recommended_actions=RECOMMENDED_ACTIONS["tower_outage"],
            confirmation_status=CONFIRMATION_STATUS_UNCONFIRMED,
        )

    assert telemetry.latency_ms is not None
    assert telemetry.packet_loss_pct is not None
    assert telemetry.signal_strength_dbm is not None
    assert telemetry.throughput_mbps is not None
    assert telemetry.backhaul_utilization is not None

    lat = telemetry.latency_ms
    loss = telemetry.packet_loss_pct
    rsrp = telemetry.signal_strength_dbm
    bh = telemetry.backhaul_utilization
    util = telemetry.utilization
    load = telemetry.offered_load_ratio
    tp_per_user = telemetry.throughput_mbps / max(1, telemetry.served_users)

    candidate_scores: dict[ProbableCause, float] = {}
    candidate_evidence: dict[ProbableCause, list[EvidenceItem]] = {}

    # Candidate A: Congestion (demand-driven saturation + queueing latency/loss).
    cong_ev: list[EvidenceItem] = []
    cong_score = 0.0
    if load >= 0.85 or util >= 0.83:
        load_pts = 0.50 if load >= 0.90 else 0.36
        cong_score += load_pts
        cong_ev.append(
            EvidenceItem(
                metric="offered_load_ratio",
                observed_value=round(load, 3),
                threshold=0.85,
                direction="above",
                contribution=load_pts,
                message=f"High offered load ({load*100:.1f}%) and utilization ({util*100:.1f}%).",
            )
        )
    if lat >= 45.0 and (load >= 0.80 or util >= 0.78):
        lat_pts = 0.22 if lat >= 70.0 else 0.14
        cong_score += lat_pts
        cong_ev.append(
            EvidenceItem(
                metric="latency_ms",
                observed_value=lat,
                threshold=45.0,
                direction="above",
                contribution=lat_pts,
                message=f"Queueing-consistent latency elevation ({lat:.1f} ms) under high load.",
            )
        )
    if loss >= 1.0 and (load >= 0.80 or util >= 0.78):
        loss_pts = 0.16 if loss >= 2.5 else 0.10
        cong_score += loss_pts
        cong_ev.append(
            EvidenceItem(
                metric="packet_loss_pct",
                observed_value=loss,
                threshold=1.0,
                direction="above",
                contribution=loss_pts,
                message=f"Packet loss elevated ({loss:.2f}%) consistent with radio/queue congestion.",
            )
        )
    if rsrp > -92.0 and cong_score > 0:
        cong_score += 0.08
        cong_ev.append(
            EvidenceItem(
                metric="signal_strength_dbm",
                observed_value=rsrp,
                threshold=-92.0,
                direction="above",
                contribution=0.08,
                message=f"Signal strength remains healthy ({rsrp:.1f} dBm), weakening RF fault explanation.",
            )
        )
    candidate_scores["congestion"] = round(_clamp01(cong_score), 3)
    candidate_evidence["congestion"] = cong_ev

    # Candidate B: Backhaul degradation (high latency/loss/backhaul at moderate radio load & healthy RSRP).
    bh_ev: list[EvidenceItem] = []
    bh_score = 0.0
    if lat >= 55.0 and load < 0.82:
        pts = 0.36 if lat >= 90.0 else 0.26
        bh_score += pts
        bh_ev.append(
            EvidenceItem(
                metric="latency_ms",
                observed_value=lat,
                threshold=55.0,
                direction="above",
                contribution=pts,
                message=f"Disproportionate latency ({lat:.1f} ms) relative to radio load ({load*100:.1f}%).",
            )
        )
    if loss >= 1.8 and load < 0.82:
        pts = 0.28 if loss >= 3.5 else 0.20
        bh_score += pts
        bh_ev.append(
            EvidenceItem(
                metric="packet_loss_pct",
                observed_value=loss,
                threshold=1.8,
                direction="above",
                contribution=pts,
                message=f"Elevated packet loss ({loss:.2f}%) without radio saturation.",
            )
        )
    if bh >= 0.72 and bh - (0.70 * util) >= 0.18:
        pts = 0.22
        bh_score += pts
        bh_ev.append(
            EvidenceItem(
                metric="backhaul_utilization",
                observed_value=round(bh, 3),
                threshold=round(0.70 * util + 0.18, 3),
                direction="above",
                contribution=pts,
                message=(
                    f"Backhaul utilization ({bh*100:.1f}%) markedly exceeds expected "
                    f"ratio for radio utilization ({util*100:.1f}%)."
                ),
            )
        )
    if rsrp > -92.0 and bh_score >= 0.26:
        bh_score += 0.08
        bh_ev.append(
            EvidenceItem(
                metric="signal_strength_dbm",
                observed_value=rsrp,
                threshold=-92.0,
                direction="above",
                contribution=0.08,
                message=f"Healthy RSRP ({rsrp:.1f} dBm) points away from RF interference.",
            )
        )
    if nbr_ctx.high_latency_neighbors >= 1 and bh_score >= 0.26:
        bh_score += 0.06
        bh_ev.append(
            EvidenceItem(
                metric="neighbor_high_latency_count",
                observed_value=nbr_ctx.high_latency_neighbors,
                threshold=1,
                direction="above",
                contribution=0.06,
                message=(
                    f"{nbr_ctx.high_latency_neighbors} adjacent tower(s) also report "
                    "elevated latency, supporting a possible shared transport impairment."
                ),
            )
        )
    candidate_scores["backhaul_degradation"] = round(_clamp01(bh_score), 3)
    candidate_evidence["backhaul_degradation"] = bh_ev

    # Candidate C: Signal interference (sharp RSRP drop + packet loss + reduced throughput efficiency).
    rf_ev: list[EvidenceItem] = []
    rf_score = 0.0
    if rsrp <= -93.0:
        pts = 0.50 if rsrp <= -98.0 else 0.36
        rf_score += pts
        rf_ev.append(
            EvidenceItem(
                metric="signal_strength_dbm",
                observed_value=rsrp,
                threshold=-93.0,
                direction="below",
                contribution=pts,
                message=f"Severely degraded RSRP signal strength ({rsrp:.1f} dBm).",
            )
        )
    if loss >= 1.5 and rsrp <= -93.0:
        pts = 0.26 if loss >= 3.0 else 0.18
        rf_score += pts
        rf_ev.append(
            EvidenceItem(
                metric="packet_loss_pct",
                observed_value=loss,
                threshold=1.5,
                direction="above",
                contribution=pts,
                message=f"Packet loss elevated ({loss:.2f}%) alongside weak RSRP.",
            )
        )
    if tp_per_user < 0.72 and rsrp <= -93.0:
        pts = 0.14
        rf_score += pts
        rf_ev.append(
            EvidenceItem(
                metric="throughput_per_user_mbps",
                observed_value=round(tp_per_user, 3),
                threshold=0.72,
                direction="below",
                contribution=pts,
                message=f"Reduced per-user throughput ({tp_per_user:.2f} Mbps/user) indicating poor spectral efficiency.",
            )
        )
    if load < 0.85 and lat < 65.0 and rf_score >= 0.36:
        rf_score += 0.08
        rf_ev.append(
            EvidenceItem(
                metric="offered_load_ratio",
                observed_value=round(load, 3),
                threshold=0.85,
                direction="below",
                contribution=0.08,
                message=f"Normal radio load ({load*100:.1f}%) and moderate latency ({lat:.1f} ms) argue against congestion/backhaul.",
            )
        )
    candidate_scores["signal_interference"] = round(_clamp01(rf_score), 3)
    candidate_evidence["signal_interference"] = rf_ev

    ranked = sorted(
        candidate_scores.items(),
        key=lambda item: (-item[1], item[0]),
    )
    top_cause, top_score = ranked[0]

    if top_score < MIN_PRIMARY_EVIDENCE:
        raw_evidence = (
            EvidenceItem(
                metric="utilization",
                observed_value=round(util, 3),
                threshold=None,
                direction="info",
                contribution=0.0,
                message=f"Observed utilization {util*100:.1f}% (offered load {load*100:.1f}%).",
            ),
            EvidenceItem(
                metric="latency_ms",
                observed_value=lat,
                threshold=None,
                direction="info",
                contribution=0.0,
                message=f"Observed latency {lat:.1f} ms.",
            ),
            EvidenceItem(
                metric="packet_loss_pct",
                observed_value=loss,
                threshold=None,
                direction="info",
                contribution=0.0,
                message=f"Observed packet loss {loss:.2f}%.",
            ),
            EvidenceItem(
                metric="signal_strength_dbm",
                observed_value=rsrp,
                threshold=None,
                direction="info",
                contribution=0.0,
                message=f"Observed RSRP {rsrp:.1f} dBm.",
            ),
        )
        return RootCauseDiagnosis(
            tower_id=telemetry.tower_id,
            primary_cause="unknown_anomaly",
            alternative_causes=tuple(
                (cause, score) for cause, score in ranked if score >= 0.20
            ),
            evidence_strength=round(top_score, 3),
            evidence=raw_evidence,
            neighbor_context=nbr_ctx,
            recommended_actions=RECOMMENDED_ACTIONS["unknown_anomaly"],
            confirmation_status=CONFIRMATION_STATUS_UNCONFIRMED,
        )

    alternatives = tuple(
        (cause, score)
        for cause, score in ranked[1:]
        if score >= MIN_ALTERNATIVE_EVIDENCE
    )
    return RootCauseDiagnosis(
        tower_id=telemetry.tower_id,
        primary_cause=top_cause,
        alternative_causes=alternatives,
        evidence_strength=top_score,
        evidence=tuple(candidate_evidence[top_cause]),
        neighbor_context=nbr_ctx,
        recommended_actions=RECOMMENDED_ACTIONS[top_cause],
        confirmation_status=CONFIRMATION_STATUS_UNCONFIRMED,
    )
