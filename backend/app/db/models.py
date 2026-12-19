"""SQLAlchemy ORM tables for NetPulse AI SQLite WAL persistence."""

from __future__ import annotations

from sqlalchemy import (
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class SimulationRunRow(Base):
    """Metadata for each simulation run (preserved across restarts)."""

    __tablename__ = "simulation_runs"

    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    seed: Mapped[int] = mapped_column(Integer, nullable=False)
    started_at: Mapped[str] = mapped_column(String(40), nullable=False)
    ended_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    last_tick: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_state_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    active_scenarios_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class TowerRow(Base):
    """Static topology metadata and latest observed status for each tower."""

    __tablename__ = "towers"

    tower_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    zone: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lon: Mapped[float] = mapped_column(Float, nullable=False)
    x: Mapped[float] = mapped_column(Float, nullable=False)
    y: Mapped[float] = mapped_column(Float, nullable=False)
    max_capacity_users: Mapped[int] = mapped_column(Integer, nullable=False)
    radio_capacity_mbps: Mapped[float] = mapped_column(Float, nullable=False)
    backhaul_capacity_mbps: Mapped[float] = mapped_column(Float, nullable=False)
    neighbors_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="operational")
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False)


class TelemetrySampleRow(Base):
    """Bounded rolling telemetry history per `(run_id, tower_id, tick)`."""

    __tablename__ = "telemetry_samples"
    __table_args__ = (
        Index("ix_telemetry_run_tick", "run_id", "tick"),
        Index("ix_telemetry_run_tower_tick", "run_id", "tower_id", "tick"),
        Index("ix_telemetry_tower_ts", "tower_id", "sim_timestamp"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("simulation_runs.run_id", ondelete="CASCADE"), nullable=False
    )
    tick: Mapped[int] = mapped_column(Integer, nullable=False)
    state_version: Mapped[int] = mapped_column(Integer, nullable=False)
    sim_timestamp: Mapped[str] = mapped_column(String(40), nullable=False)
    tower_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("towers.tower_id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    native_offered_demand_users: Mapped[int] = mapped_column(Integer, nullable=False)
    incoming_redistributed_users: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    outgoing_redistributed_users: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    offered_demand_users: Mapped[int] = mapped_column(Integer, nullable=False)
    served_users: Mapped[int] = mapped_column(Integer, nullable=False)
    unserved_users: Mapped[int] = mapped_column(Integer, nullable=False)
    utilization: Mapped[float] = mapped_column(Float, nullable=False)
    offered_load_ratio: Mapped[float] = mapped_column(Float, nullable=False)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    packet_loss_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    signal_strength_dbm: Mapped[float | None] = mapped_column(Float, nullable=True)
    throughput_mbps: Mapped[float | None] = mapped_column(Float, nullable=True)
    backhaul_utilization: Mapped[float | None] = mapped_column(Float, nullable=True)
    tower_availability: Mapped[float] = mapped_column(Float, nullable=False)
    is_anomaly: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    anomaly_score: Mapped[float | None] = mapped_column(Float, nullable=True)


class IncidentRow(Base):
    """Deduplicated incident records preserved across simulation restarts."""

    __tablename__ = "incidents"
    __table_args__ = (
        UniqueConstraint("incident_id", "run_id", name="uq_incident_id_run"),
        Index("ix_incidents_status", "status"),
        Index("ix_incidents_run_status", "run_id", "status"),
        Index("ix_incidents_severity", "severity"),
        Index("ix_incidents_last_seen", "last_seen_tick"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    incident_id: Mapped[str] = mapped_column(String(48), nullable=False)
    dedup_key: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    run_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("simulation_runs.run_id", ondelete="CASCADE"), nullable=False
    )
    tower_ids_json: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    detection_method: Mapped[str] = mapped_column(String(40), nullable=False)
    ml_detected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    threshold_detected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ml_anomaly_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    probable_cause: Mapped[str] = mapped_column(String(48), nullable=False)
    confirmation_status: Mapped[str] = mapped_column(String(32), nullable=False)
    evidence_strength: Mapped[float] = mapped_column(Float, nullable=False)
    evidence_json: Mapped[str] = mapped_column(Text, nullable=False)
    diagnosis_json: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    priority: Mapped[str] = mapped_column(String(8), nullable=False)
    severity_score: Mapped[float] = mapped_column(Float, nullable=False)
    severity_json: Mapped[str] = mapped_column(Text, nullable=False)
    affected_customers: Mapped[int] = mapped_column(Integer, nullable=False)
    disconnected_customers: Mapped[int] = mapped_column(Integer, nullable=False)
    degraded_customers: Mapped[int] = mapped_column(Integer, nullable=False)
    peak_affected_customers: Mapped[int] = mapped_column(Integer, nullable=False)
    peak_disconnected_customers: Mapped[int] = mapped_column(Integer, nullable=False)
    peak_severity: Mapped[str] = mapped_column(String(16), nullable=False)
    first_seen_tick: Mapped[int] = mapped_column(Integer, nullable=False)
    last_seen_tick: Mapped[int] = mapped_column(Integer, nullable=False)
    recovered_at_tick: Mapped[int | None] = mapped_column(Integer, nullable=True)
    resolved_at_tick: Mapped[int | None] = mapped_column(Integer, nullable=True)
    occurrence_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    consecutive_normal_ticks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cause_history_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False)


class RecoveryEventRow(Base):
    """Idempotent audit trail of applied recovery plans."""

    __tablename__ = "recovery_events"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_recovery_idempotency_key"),
        UniqueConstraint("plan_id", name="uq_recovery_plan_id"),
        Index("ix_recovery_run_tick", "run_id", "tick"),
        Index("ix_recovery_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    plan_id: Mapped[str] = mapped_column(String(80), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(128), nullable=False)
    run_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("simulation_runs.run_id", ondelete="CASCADE"), nullable=False
    )
    based_on_state_version: Mapped[int] = mapped_column(Integer, nullable=False)
    applied_state_version: Mapped[int] = mapped_column(Integer, nullable=False)
    tick: Mapped[int] = mapped_column(Integer, nullable=False)
    strategy: Mapped[str] = mapped_column(String(24), nullable=False)
    solver_status: Mapped[str] = mapped_column(String(32), nullable=False)
    reallocated_users: Mapped[int] = mapped_column(Integer, nullable=False)
    restored_unserved_users: Mapped[int] = mapped_column(Integer, nullable=False)
    remaining_unserved_users: Mapped[int] = mapped_column(Integer, nullable=False)
    total_transfer_cost: Mapped[float] = mapped_column(Float, nullable=False)
    transfers_json: Mapped[str] = mapped_column(Text, nullable=False)
    infeasible_sources_json: Mapped[str] = mapped_column(Text, nullable=False)
    before_metrics_json: Mapped[str] = mapped_column(Text, nullable=False)
    after_metrics_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)


class MlEvaluationRow(Base):
    """Persisted metadata referencing reproducible ML evaluation reports."""

    __tablename__ = "ml_evaluations"
    __table_args__ = (Index("ix_ml_eval_created_at", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    artifact_name: Mapped[str] = mapped_column(String(128), nullable=False)
    schema_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0")
    active_f1: Mapped[float | None] = mapped_column(Float, nullable=True)
    hybrid_f1: Mapped[float | None] = mapped_column(Float, nullable=True)
    threshold: Mapped[float | None] = mapped_column(Float, nullable=True)
    report_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)
