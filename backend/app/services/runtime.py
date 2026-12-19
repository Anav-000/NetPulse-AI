"""Centralized single-process SimulationRuntime orchestrating the full backend.

Architecture note (MVP):
  This runtime manages a single authoritative in-memory `SimulationEngine` per
  FastAPI process, guarded by an `asyncio.Lock`. Heavy synchronous work (SQLite
  writes, HiGHS MILP solves, multi-scenario benchmarks) is offloaded via
  `asyncio.to_thread()` so the event loop stays responsive.

Restart semantics:
  On startup, the runtime initializes a fresh simulation run (configured seed)
  while retaining historical `simulation_runs`, `telemetry_samples`, `incidents`,
  `recovery_events`, and `ml_evaluations` in SQLite. Full mid-run live-state
  checkpoint restoration is intentionally out of scope for the MVP.
"""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
import logging
from pathlib import Path
from typing import Any
import uuid

import numpy as np

from app.config import Settings
from app.db.database import DatabaseManager
from app.intelligence import (
    IncidentManager,
    NetworkHealthSummary,
    classify_root_cause,
    estimate_tower_impact,
)
from app.intelligence.models import IncidentRecord
from app.ml.detector import HybridAnomalyDetector
from app.optimization import (
    ALL_BENCHMARK_KEYS,
    DuplicateApplicationError,
    InvalidPlanError,
    OptimizationStrategy,
    PreviewBundle,
    RecoveryPlan,
    RecoveryService,
    StalePlanError,
    build_benchmark_scenario_engine,
    compare_plans,
)
from app.services import repository as repo
from app.services.ws_manager import WebSocketManager
from app.simulation import (
    NetworkSnapshot,
    SimulationEngine,
    TowerTelemetry,
)

logger = logging.getLogger("netpulse.runtime")

ML_REGENERATE_COMMAND = (
    "backend\\.venv\\Scripts\\python.exe backend\\scripts\\run_phase3_ml.py"
)
WS_SCHEMA_VERSION = "1.0"
MAX_CACHED_PREVIEWS = 50


class PlanNotFoundError(Exception):
    """Raised when applying an unknown or evicted plan_id."""


class IdempotencyConflictError(Exception):
    """Raised when an idempotency key is reused with a different request payload."""


class RuntimeApiError(Exception):
    """Structured runtime error translated cleanly to HTTP status + JSON."""

    def __init__(self, status_code: int, error_code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.message = message
        self.details = details or {}


def _serialize_tower(
    tel: TowerTelemetry,
    snapshot: NetworkSnapshot,
    ml_flags: dict[str, tuple[bool, float | None, str | None]],
) -> dict[str, Any]:
    spec = snapshot.topology.get_tower(tel.tower_id)
    is_anom, score, method = ml_flags.get(tel.tower_id, (False, None, None))
    return {
        "tower_id": tel.tower_id,
        "name": spec.name,
        "zone": spec.zone,
        "lat": spec.lat,
        "lon": spec.lon,
        "x": spec.x,
        "y": spec.y,
        "tick": tel.tick,
        "sim_timestamp": tel.sim_timestamp,
        "status": tel.status,
        "max_capacity_users": spec.max_capacity_users,
        "radio_capacity_mbps": spec.radio_capacity_mbps,
        "backhaul_capacity_mbps": spec.backhaul_capacity_mbps,
        "native_offered_demand_users": tel.native_offered_demand_users,
        "incoming_redistributed_users": tel.incoming_redistributed_users,
        "outgoing_redistributed_users": tel.outgoing_redistributed_users,
        "offered_demand_users": tel.offered_demand_users,
        "served_users": tel.served_users,
        "unserved_users": tel.unserved_users,
        "connected_users": tel.connected_users,
        "utilization": tel.utilization,
        "offered_load_ratio": tel.offered_load_ratio,
        "latency_ms": tel.latency_ms,
        "packet_loss_pct": tel.packet_loss_pct,
        "signal_strength_dbm": tel.signal_strength_dbm,
        "throughput_mbps": tel.throughput_mbps,
        "backhaul_utilization": tel.backhaul_utilization,
        "tower_availability": tel.tower_availability,
        "is_anomaly": is_anom,
        "anomaly_score": score,
        "detection_method": method,
        "neighbors": [asdict(n) for n in spec.neighbors],
    }


def _serialize_incident(inc: IncidentRecord) -> dict[str, Any]:
    return {
        "incident_id": inc.incident_id,
        "dedup_key": inc.dedup_key,
        "run_id": inc.run_id,
        "tower_ids": list(inc.tower_ids),
        "status": inc.status,
        "detection_method": inc.detection_method,
        "ml_detected": inc.ml_detected,
        "threshold_detected": inc.threshold_detected,
        "ml_anomaly_score": inc.ml_anomaly_score,
        "probable_cause": inc.diagnosis.primary_cause,
        "confirmation_status": inc.diagnosis.confirmation_status,
        "evidence_strength": inc.diagnosis.evidence_strength,
        "evidence": [asdict(e) for e in inc.diagnosis.evidence],
        "diagnosis": asdict(inc.diagnosis),
        "severity": inc.severity_assessment.severity,
        "priority": inc.severity_assessment.priority,
        "severity_score": inc.severity_assessment.score,
        "severity_assessment": asdict(inc.severity_assessment),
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
        "cause_history": list(inc.cause_history),
    }


def _serialize_plan(plan: RecoveryPlan) -> dict[str, Any]:
    return asdict(plan)


def _request_fingerprint(plan_id: str, strategy: str) -> str:
    return hashlib.sha256(f"{plan_id}:{strategy}".encode("utf-8")).hexdigest()[:32]


class SimulationRuntime:
    """Single-process runtime coordinating simulation, ML, intelligence, optimizer, DB, and WS."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.db = DatabaseManager(settings.database_url)
        self.ws = WebSocketManager(
            max_queue_size=settings.ws_queue_maxsize,
            send_timeout_s=settings.ws_send_timeout_s,
        )
        # Full UUID4 boot suffix prevents run_id collisions in SQLite across restarts.
        boot_token = str(uuid.uuid4())
        self.engine = SimulationEngine(
            seed=settings.simulation_seed, run_id_suffix=boot_token
        )
        self.recovery = RecoveryService(time_limit_s=settings.recovery_time_limit_s)
        self.detector: HybridAnomalyDetector | None = None
        self.ml_status: str = "uninitialized"
        self.ml_eval_report: dict[str, Any] | None = None
        self.incident_manager = IncidentManager(
            detector=None, cooldown_ticks=settings.simulation_cooldown_ticks
        )

        self._lock = asyncio.Lock()
        self._is_running: bool = False
        self._tick_interval_ms: int = settings.simulation_tick_interval_ms
        self._loop_task: asyncio.Task[None] | None = None
        self._stopping: bool = False

        # Cached latest computed state for instant reads without blocking.
        self._latest_snapshot: NetworkSnapshot = self.engine.clone_snapshot()
        self._latest_health: NetworkHealthSummary | None = None
        self._latest_open_incidents: list[IncidentRecord] = []
        self._latest_ml_flags: dict[str, tuple[bool, float | None, str | None]] = {}

        # Bounded LRU cache of previewed RecoveryPlans (plan_id -> RecoveryPlan).
        self._preview_cache: OrderedDict[str, RecoveryPlan] = OrderedDict()

    def _load_ml_artifacts(self) -> None:
        """Load trusted local joblib model & evaluation JSON (NEVER retrains on startup)."""
        model_path = Path(self.settings.ml_model_path)
        eval_path = Path(self.settings.ml_eval_json_path)

        if not model_path.exists():
            self.detector = None
            self.ml_status = "degraded_missing_artifact"
            logger.warning(
                "ML model artifact missing at %s; running threshold safety net only. Regenerate with: %s",
                model_path,
                ML_REGENERATE_COMMAND,
            )
        else:
            try:
                loaded = HybridAnomalyDetector.load(model_path)
                self.detector = loaded
                self.ml_status = "ready"
                logger.info(
                    "Loaded ML detector from %s (threshold=%.6f)",
                    model_path,
                    loaded.threshold,
                )
            except Exception as exc:
                self.detector = None
                self.ml_status = "degraded_invalid_artifact"
                logger.error("Failed to load ML artifact %s: %s", model_path, exc)

        if eval_path.exists():
            try:
                self.ml_eval_report = json.loads(eval_path.read_text(encoding="utf-8"))
            except Exception as exc:
                logger.error("Failed to parse ML evaluation JSON %s: %s", eval_path, exc)
                self.ml_eval_report = None
        else:
            self.ml_eval_report = None

        self.incident_manager = IncidentManager(
            detector=self.detector,
            cooldown_ticks=self.settings.simulation_cooldown_ticks,
        )

    async def startup(self) -> None:
        """Initialize DB schema, load ML artifacts, seed run metadata, and optionally start loop."""
        await asyncio.to_thread(self.db.create_schema)
        await asyncio.to_thread(self._load_ml_artifacts)

        if self.ml_eval_report is not None:
            await asyncio.to_thread(
                repo.persist_ml_evaluation,
                self.db,
                artifact_name=Path(self.settings.ml_model_path).name,
                report=self.ml_eval_report,
            )

        async with self._lock:
            snap = self.engine.clone_snapshot()
            open_incs, health = await asyncio.to_thread(
                self.incident_manager.process_snapshot, snap
            )
            self._latest_snapshot = snap
            self._latest_open_incidents = open_incs
            self._latest_health = health
            self._latest_ml_flags = self._extract_ml_flags(open_incs, snap)

            await asyncio.to_thread(
                repo.persist_run_start,
                self.db,
                snap,
                self.engine.active_scenarios,
                max_retained_runs=self.settings.max_retained_runs,
            )
            await asyncio.to_thread(
                repo.persist_tick_state,
                self.db,
                snap,
                self.engine.active_scenarios,
                self.incident_manager.get_all_incidents(run_id=snap.run_id),
                {k: (v[0], v[1]) for k, v in self._latest_ml_flags.items()},
                retention_ticks=self.settings.telemetry_retention_ticks,
            )

        if self.settings.simulation_auto_start:
            await self.start_loop()

    async def shutdown(self) -> None:
        """Cleanly cancel tick loop, close WebSockets, and dispose DB pool."""
        self._stopping = True
        self._is_running = False
        if self._loop_task is not None and not self._loop_task.done():
            self._loop_task.cancel()
            try:
                await self._loop_task
            except asyncio.CancelledError:
                pass
        await self.ws.shutdown()
        await asyncio.to_thread(self.db.dispose)

    def _extract_ml_flags(
        self,
        open_incidents: list[IncidentRecord],
        snapshot: NetworkSnapshot,
    ) -> dict[str, tuple[bool, float | None, str | None]]:
        flags: dict[str, tuple[bool, float | None, str | None]] = {
            t.tower_id: (False, None, None) for t in snapshot.telemetry
        }
        for inc in open_incidents:
            if inc.status == "active":
                for tid in inc.tower_ids:
                    flags[tid] = (True, inc.ml_anomaly_score, inc.detection_method)
        return flags

    async def start_loop(self) -> None:
        """Start the single background simulation tick loop (idempotent)."""
        if self._loop_task is None or self._loop_task.done():
            self._stopping = False
            self._loop_task = asyncio.create_task(
                self._tick_loop(), name="netpulse-sim-loop"
            )
        self._is_running = True
        self.ws.broadcast(self.build_status_message())

    async def pause_loop(self) -> None:
        self._is_running = False
        self.ws.broadcast(self.build_status_message())

    async def _tick_loop(self) -> None:
        while not self._stopping:
            await asyncio.sleep(self._tick_interval_ms / 1000.0)
            if not self._is_running or self._stopping:
                continue
            try:
                await self.step_once()
            except Exception as exc:
                logger.exception("Simulation tick failed: %s", exc)

    async def _refresh_and_persist_locked(
        self,
        *,
        broadcast_type: str = "telemetry_update",
        rebalance_if_needed: bool = False,
    ) -> NetworkSnapshot:
        """Recompute incidents/health from current engine state, persist off-loop, broadcast."""
        if rebalance_if_needed:
            await asyncio.to_thread(self.recovery.revalidate_or_rebalance, self.engine)

        snap = self.engine.clone_snapshot()
        open_incs, health = await asyncio.to_thread(
            self.incident_manager.process_snapshot, snap
        )
        self._latest_snapshot = snap
        self._latest_open_incidents = open_incs
        self._latest_health = health
        self._latest_ml_flags = self._extract_ml_flags(open_incs, snap)

        all_run_incs = self.incident_manager.get_all_incidents(run_id=snap.run_id)
        await asyncio.to_thread(
            repo.persist_tick_state,
            self.db,
            snap,
            self.engine.active_scenarios,
            all_run_incs,
            {k: (v[0], v[1]) for k, v in self._latest_ml_flags.items()},
            retention_ticks=self.settings.telemetry_retention_ticks,
        )
        self.ws.broadcast(self.build_ws_message(broadcast_type))
        return snap

    async def step_once(self) -> dict[str, Any]:
        async with self._lock:
            self.engine.step()
            await self._refresh_and_persist_locked(
                broadcast_type="telemetry_update", rebalance_if_needed=True
            )
            return self.get_summary()

    async def control(
        self,
        *,
        action: str,
        seed: int | None = None,
        tick_interval_ms: int | None = None,
    ) -> dict[str, Any]:
        if tick_interval_ms is not None:
            self._tick_interval_ms = tick_interval_ms

        if action in ("start", "resume"):
            await self.start_loop()
            return self.get_simulation_status()
        if action == "pause":
            await self.pause_loop()
            return self.get_simulation_status()
        if action == "step":
            await self.step_once()
            return self.get_simulation_status()
        if action == "configure":
            self.ws.broadcast(self.build_status_message())
            return self.get_simulation_status()
        if action == "reset":
            async with self._lock:
                self.engine.reset(seed=seed)
                self._preview_cache.clear()
                snap = self.engine.clone_snapshot()
                await asyncio.to_thread(
                    repo.persist_run_start,
                    self.db,
                    snap,
                    self.engine.active_scenarios,
                    max_retained_runs=self.settings.max_retained_runs,
                )
                await self._refresh_and_persist_locked(broadcast_type="snapshot")
            return self.get_simulation_status()

        raise RuntimeApiError(400, "invalid_action", f"Unsupported action: {action}")

    async def inject_scenario(
        self,
        *,
        scenario_type: str,
        target_tower_ids: list[str] | None,
        severity: float,
        duration_ticks: int,
        start_tick: int | None,
    ) -> dict[str, Any]:
        async with self._lock:
            try:
                sc = self.engine.inject_scenario(
                    scenario_type,  # type: ignore[arg-type]
                    target_tower_ids=target_tower_ids,
                    severity=severity,
                    duration_ticks=duration_ticks,
                    start_tick=start_tick,
                )
            except ValueError as exc:
                raise RuntimeApiError(400, "invalid_scenario", str(exc)) from exc
            await self._refresh_and_persist_locked(broadcast_type="telemetry_update")
            return {
                "scenario": asdict(sc),
                "run_id": self._latest_snapshot.run_id,
                "state_version": self._latest_snapshot.state_version,
                "summary": self.get_summary(),
            }

    async def clear_scenarios(self, scenario_id: str | None = None) -> dict[str, Any]:
        async with self._lock:
            removed = self.engine.clear_scenario(scenario_id)
            await self._refresh_and_persist_locked(broadcast_type="telemetry_update")
            return {
                "removed": removed,
                "run_id": self._latest_snapshot.run_id,
                "state_version": self._latest_snapshot.state_version,
                "summary": self.get_summary(),
            }

    async def preview_recovery(self, *, allow_degraded_offload: bool = True) -> dict[str, Any]:
        """Non-mutating side-by-side preview (MILP + greedy) run off the event loop."""
        async with self._lock:
            # Capture consistent snapshot under lock; solve outside event loop.
            bundle: PreviewBundle = await asyncio.to_thread(
                self.recovery.preview,
                self.engine,
                allow_degraded_offload=allow_degraded_offload,
            )
            for plan in (bundle.optimized, bundle.greedy):
                self._preview_cache[plan.plan_id] = plan
                self._preview_cache.move_to_end(plan.plan_id)
            while len(self._preview_cache) > MAX_CACHED_PREVIEWS:
                self._preview_cache.popitem(last=False)

        cmp = compare_plans("Live network state", self.engine.seed, bundle.optimized, bundle.greedy)
        note = (
            "Simulation is paused — previewed plan can be applied verbatim."
            if not self._is_running
            else "Simulation is running — pause before applying to avoid stale state_version (409)."
        )
        return {
            "run_id": bundle.run_id,
            "state_version": bundle.state_version,
            "tick": bundle.tick,
            "is_simulation_paused": not self._is_running,
            "workflow_note": note,
            "optimized": _serialize_plan(bundle.optimized),
            "greedy": _serialize_plan(bundle.greedy),
            "comparison": {
                "served_delta_opt_minus_greedy": cmp.served_delta_opt_minus_greedy,
                "unserved_delta_opt_minus_greedy": cmp.unserved_delta_opt_minus_greedy,
                "health_delta_opt_minus_greedy": cmp.health_delta_opt_minus_greedy,
                "latency_delta_opt_minus_greedy_ms": cmp.latency_delta_opt_minus_greedy_ms,
                "util_std_delta_opt_minus_greedy": cmp.util_std_delta_opt_minus_greedy,
                "cost_delta_opt_minus_greedy": cmp.cost_delta_opt_minus_greedy,
                "outcome_summary": cmp.outcome_summary,
            },
        }

    async def apply_recovery(
        self,
        *,
        plan_id: str,
        strategy: OptimizationStrategy,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        """Atomically apply a previously previewed plan (never accepts raw transfer lists)."""
        idem_key = idempotency_key or plan_id
        fingerprint = _request_fingerprint(plan_id, strategy)

        # Idempotent replay / conflict detection via persistent SQLite audit table.
        existing = await asyncio.to_thread(repo.find_recovery_event_by_key, self.db, idem_key)
        if existing is not None:
            if existing["request_fingerprint"] != fingerprint:
                raise RuntimeApiError(
                    409,
                    "idempotency_conflict",
                    f"Idempotency key '{idem_key}' was already used with a different recovery request.",
                )
            return {
                "idempotent_replay": True,
                "receipt": {
                    "plan_id": existing["plan_id"],
                    "idempotency_key": existing["idempotency_key"],
                    "strategy": existing["strategy"],
                    "based_on_run_id": existing["run_id"],
                    "based_on_state_version": existing["based_on_state_version"],
                    "applied_state_version": existing["applied_state_version"],
                    "tick": existing["tick"],
                    "reallocated_users": existing["reallocated_users"],
                    "restored_unserved_users": existing["restored_unserved_users"],
                    "remaining_unserved_users": existing["remaining_unserved_users"],
                },
                "event": existing,
                "summary": self.get_summary(),
            }

        async with self._lock:
            plan = self._preview_cache.get(plan_id)
            if plan is None:
                raise RuntimeApiError(
                    404,
                    "plan_not_found",
                    f"Recovery plan '{plan_id}' was not found or has expired from preview cache.",
                )
            if plan.strategy != strategy:
                raise RuntimeApiError(
                    400,
                    "strategy_mismatch",
                    f"Plan '{plan_id}' belongs to strategy '{plan.strategy}', not '{strategy}'.",
                )

            if plan.run_id != self.engine.run_id or plan.state_version != self.engine.state_version:
                raise RuntimeApiError(
                    409,
                    "stale_plan",
                    "Recovery plan is stale because simulation state has advanced or reset.",
                    details={
                        "plan_run_id": plan.run_id,
                        "plan_state_version": plan.state_version,
                        "current_run_id": self.engine.run_id,
                        "current_state_version": self.engine.state_version,
                        "hint": "Pause simulation, request a fresh preview, review allocations, then apply.",
                    },
                )

            prev_allocs = list(self.engine.active_allocations)
            try:
                receipt = self.recovery.apply_plan(
                    self.engine,
                    plan,
                    idempotency_key=idem_key,
                    recompute_if_stale=False,
                )
            except StalePlanError as exc:
                raise RuntimeApiError(409, "stale_plan", str(exc)) from exc
            except DuplicateApplicationError as exc:
                raise RuntimeApiError(409, "duplicate_apply", str(exc)) from exc
            except InvalidPlanError as exc:
                raise RuntimeApiError(400, "invalid_plan", str(exc)) from exc

            # Persist atomically; roll back live engine state if DB commit fails.
            try:
                event_dict = await asyncio.to_thread(
                    repo.persist_recovery_event,
                    self.db,
                    plan=plan,
                    idempotency_key=idem_key,
                    request_fingerprint=fingerprint,
                    applied_state_version=receipt.applied_state_version,
                )
            except Exception as exc:
                self.engine.set_recovery_allocations(prev_allocs)
                # Remove key from in-memory applied set so retry after DB fix succeeds.
                self.recovery._applied_keys.pop(idem_key, None)  # noqa: SLF001
                self.recovery._applied_plan_ids.discard(plan.plan_id)  # noqa: SLF001
                logger.error("DB write failed during recovery apply; rolled back live state: %s", exc)
                raise RuntimeApiError(
                    500,
                    "persistence_failed",
                    "Recovery application was rolled back because database persistence failed.",
                ) from exc

            await self._refresh_and_persist_locked(broadcast_type="telemetry_update")
            return {
                "idempotent_replay": False,
                "receipt": asdict(receipt),
                "event": event_dict,
                "summary": self.get_summary(),
            }

    async def run_benchmark_preview(self) -> dict[str, Any]:
        """Execute read-only 12-scenario recovery benchmark off the event loop."""
        def _run() -> list[dict[str, Any]]:
            svc = RecoveryService(time_limit_s=self.settings.recovery_time_limit_s)
            rows: list[dict[str, Any]] = []
            for key in ALL_BENCHMARK_KEYS:
                eng, label = build_benchmark_scenario_engine(key, seed=self.engine.seed)
                b = svc.preview(eng)
                c = compare_plans(label, self.engine.seed, b.optimized, b.greedy)
                rows.append(
                    {
                        "scenario_key": key,
                        "scenario_name": label,
                        "seed": self.engine.seed,
                        "before_unserved": c.optimized.before_metrics.total_unserved_customers,
                        "before_health": c.optimized.before_metrics.network_health_score,
                        "optimized_after_unserved": c.optimized.after_metrics.total_unserved_customers,
                        "greedy_after_unserved": c.greedy.after_metrics.total_unserved_customers,
                        "optimized_health": c.optimized.after_metrics.network_health_score,
                        "greedy_health": c.greedy.after_metrics.network_health_score,
                        "optimized_cost": c.optimized.total_transfer_cost,
                        "greedy_cost": c.greedy.total_transfer_cost,
                        "optimized_runtime_ms": c.optimized.solver_runtime_ms,
                        "greedy_runtime_ms": c.greedy.solver_runtime_ms,
                        "outcome_summary": c.outcome_summary,
                    }
                )
            return rows

        results = await asyncio.to_thread(_run)
        return {
            "seed": self.engine.seed,
            "solver": "scipy.optimize.milp (HiGHS)",
            "results": results,
        }

    # -------------------- Read-only accessors --------------------

    def get_summary(self) -> dict[str, Any]:
        snap = self._latest_snapshot
        health = self._latest_health
        lats = [t.latency_ms for t in snap.telemetry if t.latency_ms is not None]
        losses = [t.packet_loss_pct for t in snap.telemetry if t.packet_loss_pct is not None]
        avg_lat = round(float(np.mean(lats)), 2) if lats else None
        p95_lat = round(float(np.percentile(lats, 95)), 2) if lats else None
        avg_loss = round(float(np.mean(losses)), 3) if losses else None

        return {
            "run_id": snap.run_id,
            "seed": snap.seed,
            "tick": snap.tick,
            "state_version": snap.state_version,
            "sim_timestamp": snap.sim_timestamp,
            "total_towers": snap.totals.total_towers,
            "healthy_towers": health.healthy_towers if health else snap.totals.operational_towers,
            "degraded_towers": health.degraded_towers if health else snap.totals.degraded_towers,
            "congested_towers": health.congested_towers if health else snap.totals.congested_towers,
            "offline_towers": health.offline_towers if health else snap.totals.outage_towers,
            "total_capacity_users": snap.totals.total_capacity_users,
            "total_native_demand": snap.totals.total_native_offered_demand,
            "total_served_customers": snap.totals.total_served_users,
            "total_unserved_customers": snap.totals.total_unserved_users,
            "total_redistributed_users": snap.totals.total_redistributed_users,
            "estimated_degraded_customers": health.estimated_degraded_customers if health else 0,
            "estimated_affected_customers": health.estimated_affected_customers if health else 0,
            "tower_availability_pct": snap.totals.tower_availability_pct,
            "customer_service_availability_pct": health.customer_service_availability_pct if health else snap.totals.user_availability_pct,
            "avg_latency_ms": avg_lat,
            "p95_latency_ms": p95_lat,
            "avg_packet_loss_pct": avg_loss,
            "network_health_score": health.network_health_score if health else 0.0,
            "health_score_components": health.health_score_components if health else {},
            "active_incidents_by_severity": health.active_incidents_by_severity if health else {},
            "active_incident_count": health.active_incident_count if health else 0,
            "recovered_incident_count": health.recovered_incident_count if health else 0,
            "resolved_incident_count": health.resolved_incident_count if health else 0,
            "synthetic_estimate_note": (
                "All telemetry, latency, packet loss, throughput, and customer impact values are synthetic model estimates."
            ),
        }

    def get_topology(self) -> dict[str, Any]:
        snap = self._latest_snapshot
        return {
            "run_id": snap.run_id,
            "seed": snap.seed,
            "tick": snap.tick,
            "state_version": snap.state_version,
            "towers": [_serialize_tower(t, snap, self._latest_ml_flags) for t in snap.telemetry],
            "edges": [
                {"source": u, "target": v, "distance_km": d}
                for u, v, d in snap.topology.edges
            ],
            "active_allocations": [asdict(a) for a in snap.active_allocations],
        }

    def list_towers(
        self,
        *,
        zone: str | None = None,
        status: str | None = None,
    ) -> list[dict[str, Any]]:
        snap = self._latest_snapshot
        out = []
        for t in snap.telemetry:
            if zone is not None and t.zone != zone:
                continue
            if status is not None and t.status != status:
                continue
            out.append(_serialize_tower(t, snap, self._latest_ml_flags))
        return out

    async def get_tower_detail(self, tower_id: str, history_limit: int = 40) -> dict[str, Any]:
        snap = self._latest_snapshot
        tmap = snap.telemetry_map()
        if tower_id not in tmap:
            raise RuntimeApiError(404, "tower_not_found", f"Unknown tower_id: {tower_id}")

        tel = tmap[tower_id]
        spec = snap.topology.get_tower(tower_id)
        diag = classify_root_cause(tel, tmap, snap.topology)
        impact = estimate_tower_impact(tel)
        nbrs = [
            {
                "tower_id": link.neighbor_id,
                "distance_km": link.distance_km,
                "status": tmap[link.neighbor_id].status,
                "utilization": tmap[link.neighbor_id].utilization,
                "latency_ms": tmap[link.neighbor_id].latency_ms,
                "served_users": tmap[link.neighbor_id].served_users,
                "max_capacity_users": tmap[link.neighbor_id].max_capacity_users,
            }
            for link in spec.neighbors
        ]
        history = await asyncio.to_thread(
            repo.query_telemetry_history,
            self.db,
            run_id=snap.run_id,
            tower_id=tower_id,
            limit=history_limit,
        )
        return {
            "run_id": snap.run_id,
            "state_version": snap.state_version,
            "tower": _serialize_tower(tel, snap, self._latest_ml_flags),
            "neighbor_statuses": nbrs,
            "probable_diagnosis": asdict(diag),
            "customer_impact": asdict(impact),
            "recent_history": history,
        }

    def get_simulation_status(self) -> dict[str, Any]:
        snap = self._latest_snapshot
        return {
            "run_id": snap.run_id,
            "seed": snap.seed,
            "tick": snap.tick,
            "state_version": snap.state_version,
            "sim_timestamp": snap.sim_timestamp,
            "is_running": self._is_running,
            "tick_interval_ms": self._tick_interval_ms,
            "ml_status": self.ml_status,
            "ml_model_loaded": self.detector is not None,
            "active_scenarios": [
                {
                    "scenario_id": sc.scenario_id,
                    "scenario_type": sc.scenario_type,
                    "target_tower_ids": list(sc.target_tower_ids),
                    "severity": sc.severity,
                    "start_tick": sc.start_tick,
                    "duration_ticks": sc.duration_ticks,
                    "end_tick": sc.end_tick,
                }
                for sc in self.engine.active_scenarios
            ],
            "active_allocation_count": len(snap.active_allocations),
            "connected_ws_clients": self.ws.client_count,
            "restart_policy": (
                "Single-process MVP: restart initializes a new simulation run while retaining historical DB records."
            ),
        }

    def build_status_message(self) -> dict[str, Any]:
        return {
            "type": "simulation_status",
            "schema_version": WS_SCHEMA_VERSION,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "simulation_status": self.get_simulation_status(),
        }

    def build_ws_message(self, message_type: str = "telemetry_update") -> dict[str, Any]:
        snap = self._latest_snapshot
        return {
            "type": message_type,
            "schema_version": WS_SCHEMA_VERSION,
            "run_id": snap.run_id,
            "state_version": snap.state_version,
            "tick": snap.tick,
            "timestamp": snap.sim_timestamp,
            "simulation_status": self.get_simulation_status(),
            "summary": self.get_summary(),
            "towers": [_serialize_tower(t, snap, self._latest_ml_flags) for t in snap.telemetry],
            "incidents": [_serialize_incident(i) for i in self._latest_open_incidents],
            "active_allocations": [asdict(a) for a in snap.active_allocations],
        }
