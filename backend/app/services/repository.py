"""Synchronous SQLAlchemy repository helpers (always invoked off the event loop)."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
import json
from typing import Any

from sqlalchemy import delete, select, text, update

from app.db.database import DatabaseManager
from app.db.models import (
    IncidentRow,
    MlEvaluationRow,
    RecoveryEventRow,
    SimulationRunRow,
    TelemetrySampleRow,
    TowerRow,
)
from app.intelligence.models import IncidentRecord
from app.optimization.models import RecoveryPlan
from app.simulation.models import NetworkSnapshot, ScenarioDefinition


def _now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def check_db_connectivity(db: DatabaseManager) -> bool:
    try:
        with db.session_scope() as session:
            session.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def persist_run_start(
    db: DatabaseManager,
    snapshot: NetworkSnapshot,
    active_scenarios: tuple[ScenarioDefinition, ...],
    *,
    max_retained_runs: int = 0,
) -> None:
    """Mark prior runs non-current, upsert topology, and register the new simulation run.

    When `max_retained_runs > 0`, prunes only the oldest non-current runs beyond
    that cap. Default `0` retains all historical runs safely.
    """
    now = _now_utc()
    with db.session_scope() as session:
        session.execute(
            update(SimulationRunRow)
            .where(SimulationRunRow.is_current.is_(True))
            .values(is_current=False, ended_at=now)
        )
        run_row = SimulationRunRow(
            run_id=snapshot.run_id,
            seed=snapshot.seed,
            started_at=now,
            last_tick=snapshot.tick,
            last_state_version=snapshot.state_version,
            active_scenarios_json=json.dumps([asdict(s) for s in active_scenarios]),
            is_current=True,
        )
        session.merge(run_row)

        tmap = snapshot.telemetry_map()
        for spec in snapshot.topology.towers:
            tel = tmap[spec.tower_id]
            session.merge(
                TowerRow(
                    tower_id=spec.tower_id,
                    name=spec.name,
                    zone=spec.zone,
                    lat=spec.lat,
                    lon=spec.lon,
                    x=spec.x,
                    y=spec.y,
                    max_capacity_users=spec.max_capacity_users,
                    radio_capacity_mbps=spec.radio_capacity_mbps,
                    backhaul_capacity_mbps=spec.backhaul_capacity_mbps,
                    neighbors_json=json.dumps([asdict(n) for n in spec.neighbors]),
                    status=tel.status,
                    updated_at=now,
                )
            )

        if max_retained_runs > 0:
            old_run_ids = list(
                session.execute(
                    select(SimulationRunRow.run_id)
                    .where(SimulationRunRow.is_current.is_(False))
                    .order_by(SimulationRunRow.started_at.desc())
                    .offset(max(0, max_retained_runs - 1))
                ).scalars().all()
            )
            if old_run_ids:
                session.execute(
                    delete(SimulationRunRow).where(
                        SimulationRunRow.run_id.in_(old_run_ids)
                    )
                )


def persist_tick_state(
    db: DatabaseManager,
    snapshot: NetworkSnapshot,
    active_scenarios: tuple[ScenarioDefinition, ...],
    incidents: list[IncidentRecord],
    ml_flags: dict[str, tuple[bool, float | None]],
    *,
    retention_ticks: int = 200,
) -> None:
    """Persist telemetry batch, update run/tower state, upsert incidents, enforce retention."""
    now = _now_utc()
    with db.session_scope() as session:
        session.execute(
            update(SimulationRunRow)
            .where(SimulationRunRow.run_id == snapshot.run_id)
            .values(
                last_tick=snapshot.tick,
                last_state_version=snapshot.state_version,
                active_scenarios_json=json.dumps([asdict(s) for s in active_scenarios]),
            )
        )

        batch: list[TelemetrySampleRow] = []
        for tel in snapshot.telemetry:
            is_anom, score = ml_flags.get(tel.tower_id, (False, None))
            batch.append(
                TelemetrySampleRow(
                    run_id=snapshot.run_id,
                    tick=snapshot.tick,
                    state_version=snapshot.state_version,
                    sim_timestamp=tel.sim_timestamp,
                    tower_id=tel.tower_id,
                    status=tel.status,
                    native_offered_demand_users=tel.native_offered_demand_users,
                    incoming_redistributed_users=tel.incoming_redistributed_users,
                    outgoing_redistributed_users=tel.outgoing_redistributed_users,
                    offered_demand_users=tel.offered_demand_users,
                    served_users=tel.served_users,
                    unserved_users=tel.unserved_users,
                    utilization=tel.utilization,
                    offered_load_ratio=tel.offered_load_ratio,
                    latency_ms=tel.latency_ms,
                    packet_loss_pct=tel.packet_loss_pct,
                    signal_strength_dbm=tel.signal_strength_dbm,
                    throughput_mbps=tel.throughput_mbps,
                    backhaul_utilization=tel.backhaul_utilization,
                    tower_availability=tel.tower_availability,
                    is_anomaly=is_anom,
                    anomaly_score=score,
                )
            )
            session.execute(
                update(TowerRow)
                .where(TowerRow.tower_id == tel.tower_id)
                .values(status=tel.status, updated_at=now)
            )
        session.add_all(batch)

        # Upsert deduplicated incident records preserving lifecycle across restarts.
        for inc in incidents:
            existing = session.execute(
                select(IncidentRow).where(
                    IncidentRow.incident_id == inc.incident_id,
                    IncidentRow.run_id == inc.run_id,
                )
            ).scalar_one_or_none()
            values = {
                "dedup_key": inc.dedup_key,
                "tower_ids_json": json.dumps(list(inc.tower_ids)),
                "status": inc.status,
                "detection_method": inc.detection_method,
                "ml_detected": inc.ml_detected,
                "threshold_detected": inc.threshold_detected,
                "ml_anomaly_score": inc.ml_anomaly_score,
                "probable_cause": inc.diagnosis.primary_cause,
                "confirmation_status": inc.diagnosis.confirmation_status,
                "evidence_strength": inc.diagnosis.evidence_strength,
                "evidence_json": json.dumps([asdict(e) for e in inc.diagnosis.evidence]),
                "diagnosis_json": json.dumps(asdict(inc.diagnosis)),
                "severity": inc.severity_assessment.severity,
                "priority": inc.severity_assessment.priority,
                "severity_score": inc.severity_assessment.score,
                "severity_json": json.dumps(asdict(inc.severity_assessment)),
                "affected_customers": inc.current_impact.affected_customers,
                "disconnected_customers": inc.current_impact.disconnected_customers,
                "degraded_customers": inc.current_impact.degraded_customers,
                "peak_affected_customers": inc.peak_affected_customers,
                "peak_disconnected_customers": inc.peak_disconnected_customers,
                "peak_severity": inc.peak_severity,
                "first_seen_tick": inc.first_seen_tick,
                "last_seen_tick": inc.last_seen_tick,
                "recovered_at_tick": inc.recovered_at_tick,
                "resolved_at_tick": inc.resolved_at_tick,
                "occurrence_count": inc.occurrence_count,
                "consecutive_normal_ticks": inc.consecutive_normal_ticks,
                "cause_history_json": json.dumps(list(inc.cause_history)),
                "updated_at": now,
            }
            if existing is None:
                session.add(
                    IncidentRow(
                        incident_id=inc.incident_id,
                        run_id=inc.run_id,
                        **values,
                    )
                )
            else:
                for col, val in values.items():
                    setattr(existing, col, val)

        # Bounded retention: prune samples older than `retention_ticks` for current run.
        min_keep_tick = snapshot.tick - max(1, retention_ticks)
        if min_keep_tick >= 0:
            session.execute(
                delete(TelemetrySampleRow).where(
                    TelemetrySampleRow.run_id == snapshot.run_id,
                    TelemetrySampleRow.tick < min_keep_tick,
                )
            )


def persist_recovery_event(
    db: DatabaseManager,
    *,
    plan: RecoveryPlan,
    idempotency_key: str,
    request_fingerprint: str,
    applied_state_version: int,
) -> dict[str, Any]:
    """Insert an applied recovery event atomically (DB unique constraints guard duplicates)."""
    now = _now_utc()
    row = RecoveryEventRow(
        plan_id=plan.plan_id,
        idempotency_key=idempotency_key,
        request_fingerprint=request_fingerprint,
        run_id=plan.run_id,
        based_on_state_version=plan.state_version,
        applied_state_version=applied_state_version,
        tick=plan.tick,
        strategy=plan.strategy,
        solver_status=plan.solver_status,
        reallocated_users=plan.total_reallocated_users,
        restored_unserved_users=plan.total_restored_unserved_users,
        remaining_unserved_users=plan.remaining_unserved_users,
        total_transfer_cost=plan.total_transfer_cost,
        transfers_json=json.dumps([asdict(t) for t in plan.transfers]),
        infeasible_sources_json=json.dumps(list(plan.infeasible_sources)),
        before_metrics_json=json.dumps(asdict(plan.before_metrics)),
        after_metrics_json=json.dumps(asdict(plan.after_metrics)),
        created_at=now,
    )
    with db.session_scope() as session:
        session.add(row)
        session.flush()
        return _recovery_row_to_dict(row)


def find_recovery_event_by_key(
    db: DatabaseManager,
    idempotency_key: str,
) -> dict[str, Any] | None:
    with db.session_scope() as session:
        row = session.execute(
            select(RecoveryEventRow).where(
                RecoveryEventRow.idempotency_key == idempotency_key
            )
        ).scalar_one_or_none()
        return _recovery_row_to_dict(row) if row is not None else None


def list_recovery_events(
    db: DatabaseManager,
    *,
    run_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict[str, Any]]:
    with db.session_scope() as session:
        stmt = select(RecoveryEventRow).order_by(RecoveryEventRow.id.desc())
        if run_id is not None:
            stmt = stmt.where(RecoveryEventRow.run_id == run_id)
        stmt = stmt.offset(offset).limit(limit)
        rows = session.execute(stmt).scalars().all()
        return [_recovery_row_to_dict(r) for r in rows]


def _recovery_row_to_dict(row: RecoveryEventRow) -> dict[str, Any]:
    return {
        "id": row.id,
        "plan_id": row.plan_id,
        "idempotency_key": row.idempotency_key,
        "request_fingerprint": row.request_fingerprint,
        "run_id": row.run_id,
        "based_on_state_version": row.based_on_state_version,
        "applied_state_version": row.applied_state_version,
        "tick": row.tick,
        "strategy": row.strategy,
        "solver_status": row.solver_status,
        "reallocated_users": row.reallocated_users,
        "restored_unserved_users": row.restored_unserved_users,
        "remaining_unserved_users": row.remaining_unserved_users,
        "total_transfer_cost": row.total_transfer_cost,
        "transfers": json.loads(row.transfers_json),
        "infeasible_sources": json.loads(row.infeasible_sources_json),
        "before_metrics": json.loads(row.before_metrics_json),
        "after_metrics": json.loads(row.after_metrics_json),
        "created_at": row.created_at,
    }


def query_telemetry_history(
    db: DatabaseManager,
    *,
    run_id: str | None = None,
    tower_id: str | None = None,
    limit: int = 60,
    offset: int = 0,
) -> list[dict[str, Any]]:
    with db.session_scope() as session:
        if tower_id is not None:
            stmt = select(TelemetrySampleRow).where(
                TelemetrySampleRow.tower_id == tower_id
            )
            if run_id is not None:
                stmt = stmt.where(TelemetrySampleRow.run_id == run_id)
            stmt = (
                stmt.order_by(TelemetrySampleRow.id.desc())
                .offset(offset)
                .limit(limit)
            )
            rows = list(session.execute(stmt).scalars().all())
            rows.reverse()
            return [
                {
                    "run_id": r.run_id,
                    "tick": r.tick,
                    "state_version": r.state_version,
                    "sim_timestamp": r.sim_timestamp,
                    "tower_id": r.tower_id,
                    "status": r.status,
                    "native_offered_demand_users": r.native_offered_demand_users,
                    "offered_demand_users": r.offered_demand_users,
                    "served_users": r.served_users,
                    "unserved_users": r.unserved_users,
                    "utilization": r.utilization,
                    "offered_load_ratio": r.offered_load_ratio,
                    "latency_ms": r.latency_ms,
                    "packet_loss_pct": r.packet_loss_pct,
                    "signal_strength_dbm": r.signal_strength_dbm,
                    "throughput_mbps": r.throughput_mbps,
                    "backhaul_utilization": r.backhaul_utilization,
                    "tower_availability": r.tower_availability,
                    "is_anomaly": r.is_anomaly,
                    "anomaly_score": r.anomaly_score,
                }
                for r in rows
            ]

        # Network-wide aggregate time series grouped by (run_id, tick).
        stmt = select(TelemetrySampleRow)
        if run_id is not None:
            stmt = stmt.where(TelemetrySampleRow.run_id == run_id)
        stmt = stmt.order_by(TelemetrySampleRow.tick.desc()).limit(limit * 30 + offset * 30)
        rows = session.execute(stmt).scalars().all()
        grouped: dict[tuple[str, int], list[TelemetrySampleRow]] = {}
        for r in rows:
            grouped.setdefault((r.run_id, r.tick), []).append(r)

        ordered_keys = sorted(grouped.keys(), key=lambda k: (k[0], k[1]))
        selected = ordered_keys[max(0, len(ordered_keys) - limit - offset) : max(0, len(ordered_keys) - offset)]

        out: list[dict[str, Any]] = []
        for rk in selected:
            grp = grouped[rk]
            lats = [x.latency_ms for x in grp if x.latency_ms is not None]
            losses = [x.packet_loss_pct for x in grp if x.packet_loss_pct is not None]
            utils = [x.utilization for x in grp if x.tower_availability > 0]
            out.append(
                {
                    "run_id": rk[0],
                    "tick": rk[1],
                    "sim_timestamp": grp[0].sim_timestamp,
                    "total_native_demand": sum(x.native_offered_demand_users for x in grp),
                    "total_served_users": sum(x.served_users for x in grp),
                    "total_unserved_users": sum(x.unserved_users for x in grp),
                    "avg_utilization": round(sum(utils) / len(utils), 4) if utils else 0.0,
                    "avg_latency_ms": round(sum(lats) / len(lats), 2) if lats else None,
                    "avg_packet_loss_pct": round(sum(losses) / len(losses), 3) if losses else None,
                    "outage_towers": sum(1 for x in grp if x.tower_availability <= 0),
                    "anomalies": sum(1 for x in grp if x.is_anomaly),
                }
            )
        return out


def list_incidents_from_db(
    db: DatabaseManager,
    *,
    run_id: str | None = None,
    status: str | None = None,
    severity: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[dict[str, Any]]:
    with db.session_scope() as session:
        stmt = select(IncidentRow)
        if run_id is not None:
            stmt = stmt.where(IncidentRow.run_id == run_id)
        if status is not None and status != "all":
            stmt = stmt.where(IncidentRow.status == status)
        if severity is not None:
            stmt = stmt.where(IncidentRow.severity == severity)
        stmt = stmt.order_by(IncidentRow.id.desc()).offset(offset).limit(limit)
        rows = session.execute(stmt).scalars().all()
        return [_incident_row_to_dict(r) for r in rows]


def get_incident_from_db(
    db: DatabaseManager,
    incident_id: str,
    *,
    run_id: str | None = None,
) -> dict[str, Any] | None:
    with db.session_scope() as session:
        stmt = select(IncidentRow).where(IncidentRow.incident_id == incident_id)
        if run_id is not None:
            stmt = stmt.where(IncidentRow.run_id == run_id)
        stmt = stmt.order_by(IncidentRow.id.desc()).limit(1)
        row = session.execute(stmt).scalar_one_or_none()
        return _incident_row_to_dict(row) if row is not None else None


def _incident_row_to_dict(row: IncidentRow) -> dict[str, Any]:
    return {
        "incident_id": row.incident_id,
        "dedup_key": row.dedup_key,
        "run_id": row.run_id,
        "tower_ids": json.loads(row.tower_ids_json),
        "status": row.status,
        "detection_method": row.detection_method,
        "ml_detected": row.ml_detected,
        "threshold_detected": row.threshold_detected,
        "ml_anomaly_score": row.ml_anomaly_score,
        "probable_cause": row.probable_cause,
        "confirmation_status": row.confirmation_status,
        "evidence_strength": row.evidence_strength,
        "evidence": json.loads(row.evidence_json),
        "diagnosis": json.loads(row.diagnosis_json),
        "severity": row.severity,
        "priority": row.priority,
        "severity_score": row.severity_score,
        "severity_assessment": json.loads(row.severity_json),
        "affected_customers": row.affected_customers,
        "disconnected_customers": row.disconnected_customers,
        "degraded_customers": row.degraded_customers,
        "peak_affected_customers": row.peak_affected_customers,
        "peak_disconnected_customers": row.peak_disconnected_customers,
        "peak_severity": row.peak_severity,
        "first_seen_tick": row.first_seen_tick,
        "last_seen_tick": row.last_seen_tick,
        "recovered_at_tick": row.recovered_at_tick,
        "resolved_at_tick": row.resolved_at_tick,
        "occurrence_count": row.occurrence_count,
        "consecutive_normal_ticks": row.consecutive_normal_ticks,
        "cause_history": json.loads(row.cause_history_json),
        "updated_at": row.updated_at,
    }


def persist_ml_evaluation(
    db: DatabaseManager,
    *,
    artifact_name: str,
    report: dict[str, Any],
) -> None:
    test_ev = report.get("test_evaluation", {})
    act_f1 = test_ev.get("active_towers_only", {}).get("isolation_forest", {}).get("f1_score")
    hyb_f1 = test_ev.get("end_to_end", {}).get("isolation_forest_hybrid", {}).get("f1_score")
    thr = report.get("model", {}).get("calibration", {}).get("threshold")
    with db.session_scope() as session:
        session.add(
            MlEvaluationRow(
                artifact_name=artifact_name,
                schema_version="1.0",
                active_f1=act_f1,
                hybrid_f1=hyb_f1,
                threshold=thr,
                report_json=json.dumps(report),
                created_at=_now_utc(),
            )
        )
