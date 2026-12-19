"""State-versioned non-mutating preview and atomic idempotent recovery application."""

from __future__ import annotations

from dataclasses import dataclass

from app.ml.features import is_heartbeat_unavailable
from app.optimization.greedy import solve_greedy_plan
from app.optimization.models import (
    OptimizationStrategy,
    RecoveryPlan,
    SAFE_CAPACITY_RATIO,
    TARGET_UTIL_RATIO,
)
from app.optimization.problem import (
    build_recovery_problem,
    project_after_snapshot,
    verify_recovery_constraints,
)
from app.optimization.solver import solve_milp_plan
from app.simulation.engine import SimulationEngine
from app.simulation.models import NetworkSnapshot


class RecoveryError(Exception):
    """Base error for recovery preview/apply failures."""


class StalePlanError(RecoveryError):
    """Raised when applying a plan whose `run_id` or `state_version` no longer matches."""


class DuplicateApplicationError(RecoveryError):
    """Raised when attempting to apply the same plan or idempotency key twice."""


class InvalidPlanError(RecoveryError):
    """Raised when a plan fails hard constraint verification before apply."""


@dataclass(frozen=True)
class PreviewBundle:
    """Side-by-side non-mutating preview for both strategies on identical state."""

    run_id: str
    state_version: int
    tick: int
    optimized: RecoveryPlan
    greedy: RecoveryPlan


@dataclass(frozen=True)
class ApplyReceipt:
    """Immutable receipt emitted after an atomic recovery plan application."""

    plan_id: str
    idempotency_key: str
    strategy: OptimizationStrategy
    based_on_run_id: str
    based_on_state_version: int
    applied_state_version: int
    tick: int
    reallocated_users: int
    restored_unserved_users: int
    remaining_unserved_users: int
    recomputed: bool


class RecoveryService:
    """Coordinates read-only preview, atomic versioned apply, and allocation revalidation."""

    def __init__(
        self,
        *,
        safe_capacity_ratio: float = SAFE_CAPACITY_RATIO,
        target_util_ratio: float = TARGET_UTIL_RATIO,
        time_limit_s: float = 2.0,
        allow_degraded_offload: bool = True,
    ) -> None:
        self._safe_ratio = safe_capacity_ratio
        self._target_ratio = target_util_ratio
        self._time_limit_s = time_limit_s
        self._allow_degraded_offload = allow_degraded_offload
        self._applied_keys: dict[str, ApplyReceipt] = {}
        self._applied_plan_ids: set[str] = set()

    def preview(
        self,
        engine: SimulationEngine,
        *,
        allow_degraded_offload: bool | None = None,
    ) -> PreviewBundle:
        """Generate non-mutating previews for BOTH optimized and greedy strategies."""
        snapshot = engine.clone_snapshot()
        return self.preview_from_snapshot(
            snapshot,
            engine=engine,
            allow_degraded_offload=allow_degraded_offload,
        )

    def preview_from_snapshot(
        self,
        snapshot: NetworkSnapshot,
        *,
        engine: SimulationEngine | None = None,
        allow_degraded_offload: bool | None = None,
    ) -> PreviewBundle:
        """Pure snapshot preview (zero mutation to `snapshot` or `engine`)."""
        use_deg = (
            self._allow_degraded_offload
            if allow_degraded_offload is None
            else allow_degraded_offload
        )
        problem = build_recovery_problem(
            snapshot,
            safe_capacity_ratio=self._safe_ratio,
            target_util_ratio=self._target_ratio,
            allow_degraded_offload=use_deg,
        )
        opt_plan = solve_milp_plan(
            problem,
            snapshot,
            engine=engine,
            time_limit_s=self._time_limit_s,
        )
        grd_plan = solve_greedy_plan(
            problem,
            snapshot,
            engine=engine,
        )
        return PreviewBundle(
            run_id=snapshot.run_id,
            state_version=snapshot.state_version,
            tick=snapshot.tick,
            optimized=opt_plan,
            greedy=grd_plan,
        )

    def apply_plan(
        self,
        engine: SimulationEngine,
        plan: RecoveryPlan,
        *,
        idempotency_key: str | None = None,
        recompute_if_stale: bool = False,
    ) -> ApplyReceipt:
        """Validate, recheck all hard constraints, and atomically apply `plan`.

        Leaves `engine` completely unchanged if any validation or apply step fails.
        """
        idem_key = idempotency_key or plan.plan_id

        if idem_key in self._applied_keys or plan.plan_id in self._applied_plan_ids:
            raise DuplicateApplicationError(
                f"Recovery plan already applied (plan_id={plan.plan_id}, key={idem_key})."
            )

        recomputed = False
        active_plan = plan

        if plan.run_id != engine.run_id or plan.state_version != engine.state_version:
            if not recompute_if_stale:
                raise StalePlanError(
                    f"Plan is stale: plan=(run={plan.run_id}, v={plan.state_version}), "
                    f"live=(run={engine.run_id}, v={engine.state_version})."
                )
            fresh_bundle = self.preview(engine)
            active_plan = (
                fresh_bundle.optimized
                if plan.strategy == "optimized"
                else fresh_bundle.greedy
            )
            recomputed = True

        # Re-build problem and independently verify every single hard constraint on live state.
        live_snap = engine.clone_snapshot()
        problem = build_recovery_problem(
            live_snap,
            safe_capacity_ratio=self._safe_ratio,
            target_util_ratio=self._target_ratio,
            allow_degraded_offload=self._allow_degraded_offload,
        )
        projected = project_after_snapshot(
            live_snap, active_plan.transfers, engine=engine
        )
        check = verify_recovery_constraints(
            problem, live_snap, projected, active_plan.transfers
        )
        if not check.all_passed:
            raise InvalidPlanError(
                f"Recovery plan failed hard constraint verification: {'; '.join(check.errors)}"
            )

        # Collapse multi-purpose transfers on identical (src, dst) into integer edges.
        merged: dict[tuple[str, str], int] = {}
        for tr in active_plan.transfers:
            key = (tr.source_tower_id, tr.target_tower_id)
            merged[key] = merged.get(key, 0) + tr.users
        alloc_pairs = [
            (src, dst, users) for (src, dst), users in sorted(merged.items()) if users > 0
        ]

        # Atomic replacement with rollback safety if engine raises unexpectedly.
        prev_allocs = list(engine.active_allocations)
        try:
            engine.set_recovery_allocations(
                alloc_pairs,
                note=f"{active_plan.strategy}:{active_plan.plan_id}",
            )
        except Exception as exc:
            engine.set_recovery_allocations(prev_allocs)
            raise InvalidPlanError(f"Atomic apply rolled back: {exc}") from exc

        receipt = ApplyReceipt(
            plan_id=active_plan.plan_id,
            idempotency_key=idem_key,
            strategy=active_plan.strategy,
            based_on_run_id=plan.run_id,
            based_on_state_version=plan.state_version,
            applied_state_version=engine.state_version,
            tick=engine.tick,
            reallocated_users=active_plan.total_reallocated_users,
            restored_unserved_users=active_plan.total_restored_unserved_users,
            remaining_unserved_users=active_plan.remaining_unserved_users,
            recomputed=recomputed,
        )
        self._applied_keys[idem_key] = receipt
        self._applied_plan_ids.add(plan.plan_id)
        self._applied_plan_ids.add(active_plan.plan_id)
        return receipt

    def revalidate_or_rebalance(
        self,
        engine: SimulationEngine,
    ) -> RecoveryPlan | None:
        """Detect invalidated persistent allocations (e.g., receiver failed) and rebalance safely.

        Returns the newly applied replacement `RecoveryPlan` if rebalancing was needed,
        otherwise `None`.
        """
        if not engine.active_allocations:
            return None

        snap = engine.clone_snapshot()
        tmap = snap.telemetry_map()
        needs_rebalance = False

        for alloc in engine.active_allocations:
            dst = tmap.get(alloc.target_tower_id)
            if dst is None or is_heartbeat_unavailable(dst):
                needs_rebalance = True
                break
            if dst.served_users > dst.max_capacity_users or dst.unserved_users > 0:
                needs_rebalance = True
                break

        if not needs_rebalance:
            return None

        # Atomically replace invalidated allocations with a fresh optimized plan.
        fresh = self.preview(engine).optimized
        merged: dict[tuple[str, str], int] = {}
        for tr in fresh.transfers:
            key = (tr.source_tower_id, tr.target_tower_id)
            merged[key] = merged.get(key, 0) + tr.users
        alloc_pairs = [
            (src, dst, users) for (src, dst), users in sorted(merged.items()) if users > 0
        ]
        engine.set_recovery_allocations(
            alloc_pairs,
            note=f"rebalanced:{fresh.plan_id}",
        )
        return fresh
