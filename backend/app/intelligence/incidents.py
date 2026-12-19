"""Pure domain incident deduplication and lifecycle manager.

Deduplication & lifecycle rules:
  - Active/recovered incidents are keyed deterministically by `{run_id}:{tower_id}`.
  - Repeated anomalous observations update the existing incident (`occurrence_count`,
    `last_seen_tick`, `peak_affected_customers`, `severity_assessment`, `diagnosis`,
    and `cause_history` if probable cause changes) rather than spawning duplicates.
  - A single normal tick transitions `active` -> `recovered` (NOT immediately resolved).
  - Recurring anomaly during cooldown reopens `recovered` -> `active` (same ID).
  - After `cooldown_ticks` consecutive normal ticks, `recovered` -> `resolved`.
  - A fault recurring AFTER resolution opens a new incident ID.
  - When `snapshot.run_id` changes (simulation reset), previous-run open incidents
    are closed/isolated so new-run observations never merge into old incidents.
"""

from __future__ import annotations

from dataclasses import replace

from app.intelligence.impact import (
    DEFAULT_SEVERITY_CONFIG,
    SeverityConfig,
    aggregate_network_health,
    assess_incident_severity,
    estimate_tower_impact,
)
from app.intelligence.models import (
    CombinedDetectionMethod,
    IncidentRecord,
    IncidentSeverity,
    NetworkHealthSummary,
    ProbableCause,
)
from app.intelligence.root_cause import classify_root_cause
from app.ml.baseline import DEFAULT_THRESHOLD_CONFIG, ThresholdConfig
from app.ml.detector import HybridAnomalyDetector
from app.ml.features import is_heartbeat_unavailable
from app.simulation.models import NetworkSnapshot, TowerTelemetry

SEVERITY_RANK: dict[IncidentSeverity, int] = {
    "low": 1,
    "medium": 2,
    "high": 3,
    "critical": 4,
}


def is_high_impact_threshold_breach(
    tel: TowerTelemetry,
    *,
    cfg: ThresholdConfig = DEFAULT_THRESHOLD_CONFIG,
) -> bool:
    """Deterministic safety net for severe observable KPI violations missed by ML."""
    if is_heartbeat_unavailable(tel):
        return True
    assert tel.latency_ms is not None
    assert tel.packet_loss_pct is not None
    assert tel.signal_strength_dbm is not None
    assert tel.backhaul_utilization is not None

    return (
        tel.unserved_users > 0
        or tel.offered_load_ratio >= max(0.95, cfg.max_offered_load_ratio)
        or tel.latency_ms >= max(75.0, cfg.max_latency_ms)
        or tel.packet_loss_pct >= max(3.0, cfg.max_packet_loss_pct)
        or tel.signal_strength_dbm <= min(-98.0, cfg.min_signal_strength_dbm)
        or tel.backhaul_utilization >= max(0.92, cfg.max_backhaul_utilization)
    )


def _baseline_flag(
    tel: TowerTelemetry,
    cfg: ThresholdConfig = DEFAULT_THRESHOLD_CONFIG,
) -> bool:
    if is_heartbeat_unavailable(tel):
        return True
    assert tel.latency_ms is not None
    assert tel.packet_loss_pct is not None
    assert tel.signal_strength_dbm is not None
    assert tel.backhaul_utilization is not None
    return (
        tel.utilization >= cfg.max_utilization
        or tel.offered_load_ratio >= cfg.max_offered_load_ratio
        or tel.latency_ms >= cfg.max_latency_ms
        or tel.packet_loss_pct >= cfg.max_packet_loss_pct
        or tel.signal_strength_dbm <= cfg.min_signal_strength_dbm
        or tel.backhaul_utilization >= cfg.max_backhaul_utilization
    )


def _resolve_detection_method(
    *,
    is_outage: bool,
    ml_detected: bool,
    high_impact_threshold: bool,
) -> CombinedDetectionMethod | None:
    if is_outage:
        return "heartbeat_outage"
    if ml_detected and high_impact_threshold:
        return "combined_ml_and_threshold"
    if ml_detected:
        return "isolation_forest"
    if high_impact_threshold:
        return "threshold_safety_net"
    return None


class IncidentManager:
    """Stateful pure-domain incident deduplication and lifecycle tracker."""

    def __init__(
        self,
        *,
        detector: HybridAnomalyDetector | None = None,
        cooldown_ticks: int = 3,
        severity_cfg: SeverityConfig = DEFAULT_SEVERITY_CONFIG,
        threshold_cfg: ThresholdConfig = DEFAULT_THRESHOLD_CONFIG,
    ) -> None:
        if cooldown_ticks < 1:
            raise ValueError("cooldown_ticks must be >= 1")
        self._detector = detector
        self._cooldown_ticks = cooldown_ticks
        self._severity_cfg = severity_cfg
        self._threshold_cfg = threshold_cfg

        self._seq: int = 0
        self._current_run_id: str | None = None
        self._open_by_key: dict[str, IncidentRecord] = {}
        self._resolved: list[IncidentRecord] = []

    @property
    def cooldown_ticks(self) -> int:
        return self._cooldown_ticks

    def get_active_incidents(self) -> list[IncidentRecord]:
        return [
            inc for inc in self._open_by_key.values() if inc.status == "active"
        ]

    def get_open_incidents(self) -> list[IncidentRecord]:
        """Return both `active` and `recovered` (awaiting cooldown) incidents."""
        return sorted(
            self._open_by_key.values(),
            key=lambda i: (-SEVERITY_RANK[i.severity_assessment.severity], -i.last_seen_tick, i.incident_id),
        )

    def get_all_incidents(self, *, run_id: str | None = None) -> list[IncidentRecord]:
        combined = list(self._open_by_key.values()) + list(self._resolved)
        if run_id is not None:
            combined = [i for i in combined if i.run_id == run_id]
        return sorted(
            combined,
            key=lambda i: (
                0 if i.status == "active" else (1 if i.status == "recovered" else 2),
                -SEVERITY_RANK[i.severity_assessment.severity],
                -i.last_seen_tick,
                i.incident_id,
            ),
        )

    def _handle_run_change(self, new_run_id: str, tick: int) -> None:
        if self._current_run_id is None:
            self._current_run_id = new_run_id
            return
        if new_run_id == self._current_run_id:
            return
        # Isolate previous run: resolve any still-open incidents from the old run.
        for key, inc in list(self._open_by_key.items()):
            self._resolved.append(
                replace(
                    inc,
                    status="resolved",
                    resolved_at_tick=tick,
                )
            )
            del self._open_by_key[key]
        self._current_run_id = new_run_id

    def process_snapshot(
        self,
        snapshot: NetworkSnapshot,
    ) -> tuple[list[IncidentRecord], NetworkHealthSummary]:
        """Evaluate one snapshot, update incident lifecycle, and return network health."""
        self._handle_run_change(snapshot.run_id, snapshot.tick)
        tmap = snapshot.telemetry_map()
        total_native = snapshot.totals.total_native_offered_demand

        # Run ML detector once across snapshot if available (separate from threshold baseline).
        ml_results = (
            self._detector.detect_snapshot(snapshot.telemetry, snapshot.topology)
            if self._detector is not None
            else {}
        )

        # Count simultaneously anomalous towers for blast-radius context.
        tower_flags: dict[str, tuple[CombinedDetectionMethod, bool, bool, float | None]] = {}
        for tel in snapshot.telemetry:
            unavail = is_heartbeat_unavailable(tel)
            ml_res = ml_results.get(tel.tower_id)
            ml_det = bool(ml_res.is_anomaly) if (ml_res and not unavail) else False
            ml_score = ml_res.anomaly_score if (ml_res and not unavail) else None
            thresh_flag = _baseline_flag(tel, self._threshold_cfg)
            safety_net = is_high_impact_threshold_breach(tel, cfg=self._threshold_cfg)

            method = _resolve_detection_method(
                is_outage=unavail,
                ml_detected=ml_det,
                high_impact_threshold=safety_net,
            )
            if method is not None:
                tower_flags[tel.tower_id] = (method, ml_det, thresh_flag, ml_score)

        blast_count = max(1, len(tower_flags))

        for tel in snapshot.telemetry:
            dedup_key = f"{snapshot.run_id}:{tel.tower_id}"
            existing = self._open_by_key.get(dedup_key)

            if tel.tower_id in tower_flags:
                method, ml_det, thresh_flag, ml_score = tower_flags[tel.tower_id]
                diagnosis = classify_root_cause(tel, tmap, snapshot.topology)
                impact = estimate_tower_impact(tel, cfg=self._severity_cfg)

                occurrence = (existing.occurrence_count + 1) if existing else 1
                sev_assessment = assess_incident_severity(
                    impact=impact,
                    total_native_demand=total_native,
                    occurrence_count=occurrence,
                    affected_tower_count=blast_count,
                    congested_neighbor_count=diagnosis.neighbor_context.congested_neighbors,
                    is_outage=is_heartbeat_unavailable(tel),
                    cfg=self._severity_cfg,
                )

                if existing is None:
                    self._seq += 1
                    inc = IncidentRecord(
                        incident_id=f"INC-{self._seq:04d}",
                        dedup_key=dedup_key,
                        run_id=snapshot.run_id,
                        tower_ids=(tel.tower_id,),
                        detection_method=method,
                        ml_detected=ml_det,
                        threshold_detected=thresh_flag,
                        ml_anomaly_score=ml_score,
                        diagnosis=diagnosis,
                        severity_assessment=sev_assessment,
                        current_impact=impact,
                        peak_affected_customers=impact.affected_customers,
                        peak_disconnected_customers=impact.disconnected_customers,
                        peak_severity=sev_assessment.severity,
                        first_seen_tick=snapshot.tick,
                        last_seen_tick=snapshot.tick,
                        recovered_at_tick=None,
                        resolved_at_tick=None,
                        occurrence_count=1,
                        consecutive_normal_ticks=0,
                        status="active",
                        cause_history=(diagnosis.primary_cause,),
                    )
                else:
                    causes: tuple[ProbableCause, ...] = existing.cause_history
                    if not causes or causes[-1] != diagnosis.primary_cause:
                        causes = causes + (diagnosis.primary_cause,)
                    peak_sev = (
                        sev_assessment.severity
                        if SEVERITY_RANK[sev_assessment.severity]
                        > SEVERITY_RANK[existing.peak_severity]
                        else existing.peak_severity
                    )
                    inc = replace(
                        existing,
                        detection_method=method,
                        ml_detected=ml_det,
                        threshold_detected=thresh_flag,
                        ml_anomaly_score=ml_score,
                        diagnosis=diagnosis,
                        severity_assessment=sev_assessment,
                        current_impact=impact,
                        peak_affected_customers=max(
                            existing.peak_affected_customers, impact.affected_customers
                        ),
                        peak_disconnected_customers=max(
                            existing.peak_disconnected_customers,
                            impact.disconnected_customers,
                        ),
                        peak_severity=peak_sev,
                        last_seen_tick=snapshot.tick,
                        recovered_at_tick=None,
                        occurrence_count=occurrence,
                        consecutive_normal_ticks=0,
                        status="active",
                        cause_history=causes,
                    )
                self._open_by_key[dedup_key] = inc

            elif existing is not None:
                # Normal observation for an open incident -> enter/advance cooldown.
                norm_streak = existing.consecutive_normal_ticks + 1
                impact = estimate_tower_impact(tel, cfg=self._severity_cfg)
                if norm_streak >= self._cooldown_ticks:
                    resolved_inc = replace(
                        existing,
                        current_impact=impact,
                        consecutive_normal_ticks=norm_streak,
                        recovered_at_tick=existing.recovered_at_tick or snapshot.tick,
                        resolved_at_tick=snapshot.tick,
                        status="resolved",
                    )
                    self._resolved.append(resolved_inc)
                    del self._open_by_key[dedup_key]
                else:
                    self._open_by_key[dedup_key] = replace(
                        existing,
                        current_impact=impact,
                        consecutive_normal_ticks=norm_streak,
                        recovered_at_tick=existing.recovered_at_tick or snapshot.tick,
                        status="recovered",
                    )

        # Aggregate network health directly from snapshot (never from incident sums).
        active_by_sev: dict[IncidentSeverity, int] = {
            "critical": 0,
            "high": 0,
            "medium": 0,
            "low": 0,
        }
        active_count = 0
        recovered_count = 0
        for inc in self._open_by_key.values():
            if inc.status == "active":
                active_count += 1
                active_by_sev[inc.severity_assessment.severity] += 1
            elif inc.status == "recovered":
                recovered_count += 1

        resolved_count = sum(1 for i in self._resolved if i.run_id == snapshot.run_id)
        health = aggregate_network_health(
            snapshot,
            active_incidents_by_severity=active_by_sev,
            active_incident_count=active_count,
            recovered_incident_count=recovered_count,
            resolved_incident_count=resolved_count,
            cfg=self._severity_cfg,
        )
        return self.get_open_incidents(), health
