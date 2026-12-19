"""Two-stage lexicographic integer MILP optimizer using `scipy.optimize.milp` (HiGHS).

Mathematical Formulation (all decision variables integer & non-negative):
  - x_u[i,j,b] in Z>=0 : unserved restoration users moved i -> j in band b in {1,2,3}
  - x_p[i,j,b] in Z>=0 : proactive load-balance users moved i -> j in band b in {1,2,3}
  - s_u[i]     in Z>=0 : residual unserved demand at source i
  - s_p[i]     in Z>=0 : residual un-offloaded proactive demand at source i

Hard Constraints (shared identically with greedy baseline):
  1. Unserved conservation:  sum_{j,b} x_u[i,j,b] + s_u[i] = d_u[i]
  2. Proactive conservation: sum_{j,b} x_p[i,j,b] + s_p[i] = d_p[i]
  3. Band capacity ceiling:  sum_i (x_u[i,j,b] + x_p[i,j,b]) <= B[j,b]
     (sum_b B[j,b] = max(0, floor(0.85 * C_j) - N_j))
  4. Single-hop only (sources and receivers are strictly disjoint, operational receivers only,
     permitted adjacency edges only, no self-loops or cycles).

Two-Stage Lexicographic Objective:
  - Stage 1: minimize  sum_i s_u[i]  -> optimal minimum unserved U*.
  - Stage 2: enforce   sum_i s_u[i] <= U*, then minimize
             sum_i P_pro[i] * s_p[i] + sum_{i,j,b} c[i,j,b] * (x_u[i,j,b] + x_p[i,j,b])
             where c[i,j,b] = w_b + 0.6 * dist_km + health_penalty_j.
"""

from __future__ import annotations

import time
import uuid

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import lil_matrix

from app.optimization.models import (
    RecoveryPlan,
    RecoveryProblem,
    SolverStatusLabel,
    TransferEdge,
)
from app.optimization.problem import (
    BAND_COSTS,
    DISTANCE_COST_WEIGHT,
    PROACTIVE_CONGESTION_INCENTIVE,
    PROACTIVE_DEGRADED_INCENTIVE,
    aggregate_transfers,
    build_tower_deltas,
    compute_recovery_metrics,
    project_after_snapshot,
    verify_recovery_constraints,
)
from app.simulation.engine import SimulationEngine
from app.simulation.models import NetworkSnapshot

ALLOCATION_POLICY = "atomic_full_plan_replacement_on_native_demand"


def _interpret_scipy_status(status: int, success: bool, has_solution: bool) -> tuple[SolverStatusLabel, bool]:
    """Translate SciPy HiGHS status codes honestly without overclaiming optimality."""
    if success and status == 0:
        return "optimal", True
    if status == 1 and has_solution:
        return "timeout", False
    if has_solution:
        return "feasible_non_optimal", False
    if status == 1:
        return "timeout", False
    return "solver_error", False


def solve_milp_plan(
    problem: RecoveryProblem,
    snapshot: NetworkSnapshot,
    *,
    engine: SimulationEngine | None = None,
    time_limit_s: float = 2.0,
    plan_id: str | None = None,
) -> RecoveryPlan:
    """Solve the two-stage lexicographic integer recovery problem via HiGHS MILP."""
    pid = plan_id or f"PLN-OPT-{snapshot.state_version}-{uuid.uuid4().hex[:8]}"
    t0 = time.perf_counter()

    before_metrics = compute_recovery_metrics(snapshot)
    total_unserved_before = before_metrics.total_unserved_customers

    if not problem.sources:
        after_snap = project_after_snapshot(snapshot, (), engine=engine)
        after_metrics = compute_recovery_metrics(after_snap)
        check = verify_recovery_constraints(problem, snapshot, after_snap, ())
        return RecoveryPlan(
            plan_id=pid,
            run_id=problem.run_id,
            state_version=problem.state_version,
            tick=problem.tick,
            strategy="optimized",
            solver_status="no_recovery_needed",
            is_optimal=True,
            solver_message="Network within operating bounds; no recovery demand identified.",
            solver_runtime_ms=round((time.perf_counter() - t0) * 1000.0, 3),
            transfers=(),
            tower_deltas=(),
            total_unserved_demand_before=total_unserved_before,
            total_restored_unserved_users=0,
            total_proactive_moved_users=0,
            total_reallocated_users=0,
            remaining_unserved_users=total_unserved_before,
            infeasible_sources=(),
            total_transfer_cost=0.0,
            before_metrics=before_metrics,
            after_metrics=after_metrics,
            constraint_check=check,
            allocation_policy=ALLOCATION_POLICY,
            explanation=("No outage, overload, congestion, or actionable degradation sources found.",),
        )

    if not problem.edges or problem.total_receiver_headroom == 0:
        after_snap = project_after_snapshot(snapshot, (), engine=engine)
        after_metrics = compute_recovery_metrics(after_snap)
        check = verify_recovery_constraints(problem, snapshot, after_snap, ())
        infeasible = tuple(s.tower_id for s in problem.sources if s.unserved_eligible_users > 0)
        return RecoveryPlan(
            plan_id=pid,
            run_id=problem.run_id,
            state_version=problem.state_version,
            tick=problem.tick,
            strategy="optimized",
            solver_status="no_feasible_transfers",
            is_optimal=True,
            solver_message="No eligible operational adjacent receivers with safe headroom (<85%).",
            solver_runtime_ms=round((time.perf_counter() - t0) * 1000.0, 3),
            transfers=(),
            tower_deltas=build_tower_deltas(snapshot, after_snap, ()),
            total_unserved_demand_before=total_unserved_before,
            total_restored_unserved_users=0,
            total_proactive_moved_users=0,
            total_reallocated_users=0,
            remaining_unserved_users=problem.total_unserved_eligible,
            infeasible_sources=infeasible,
            total_transfer_cost=0.0,
            before_metrics=before_metrics,
            after_metrics=after_metrics,
            constraint_check=check,
            allocation_policy=ALLOCATION_POLICY,
            explanation=(
                f"{len(infeasible)} source tower(s) have unserved demand with zero eligible receiver capacity.",
            ),
        )

    src_map = {s.tower_id: s for s in problem.sources}
    recv_map = {r.tower_id: r for r in problem.receivers}
    band_caps_for = lambda r: (r.band1_cap, r.band2_cap, r.band3_cap)  # noqa: E731

    # Index decision variables cleanly.
    u_var_info: list[tuple[str, str, int, float, float]] = []  # (src, dst, band_idx, dist, cost)
    p_var_info: list[tuple[str, str, int, float, float]] = []

    for edge in problem.edges:
        src = src_map[edge.source_tower_id]
        recv = recv_map[edge.target_tower_id]
        caps = band_caps_for(recv)
        for b_idx, b_cap in enumerate(caps):
            if b_cap <= 0:
                continue
            unit_cost = (
                BAND_COSTS[b_idx]
                + DISTANCE_COST_WEIGHT * edge.distance_km
                + recv.health_penalty
            )
            if src.unserved_eligible_users > 0:
                u_var_info.append((src.tower_id, recv.tower_id, b_idx, edge.distance_km, unit_cost))
            if src.proactive_eligible_users > 0:
                p_var_info.append((src.tower_id, recv.tower_id, b_idx, edge.distance_km, unit_cost))

    n_xu = len(u_var_info)
    n_xp = len(p_var_info)
    n_src = len(problem.sources)
    offset_xp = n_xu
    offset_su = n_xu + n_xp
    offset_sp = offset_su + n_src
    n_vars = offset_sp + n_src

    src_idx_map = {s.tower_id: idx for idx, s in enumerate(problem.sources)}
    band_keys: list[tuple[str, int]] = []
    band_key_to_row: dict[tuple[str, int], int] = {}
    band_rhs: list[int] = []
    for recv in problem.receivers:
        for b_idx, b_cap in enumerate(band_caps_for(recv)):
            if b_cap > 0:
                key = (recv.tower_id, b_idx)
                band_key_to_row[key] = len(band_keys)
                band_keys.append(key)
                band_rhs.append(b_cap)

    n_band_rows = len(band_keys)
    # Row layout:
    #   [0 .. n_src-1]                  : unserved conservation (== d_u[i])
    #   [n_src .. 2*n_src-1]            : proactive conservation (== d_p[i])
    #   [2*n_src .. 2*n_src+n_band-1]   : receiver band capacities (<= B[j,b])
    n_rows = 2 * n_src + n_band_rows
    A = lil_matrix((n_rows, n_vars), dtype=float)
    lb = np.zeros(n_rows, dtype=float)
    ub = np.zeros(n_rows, dtype=float)

    for s_idx, src in enumerate(problem.sources):
        # Unserved conservation
        A[s_idx, offset_su + s_idx] = 1.0
        lb[s_idx] = float(src.unserved_eligible_users)
        ub[s_idx] = float(src.unserved_eligible_users)
        # Proactive conservation
        A[n_src + s_idx, offset_sp + s_idx] = 1.0
        lb[n_src + s_idx] = float(src.proactive_eligible_users)
        ub[n_src + s_idx] = float(src.proactive_eligible_users)

    for k, (src_id, dst_id, b_idx, _, _) in enumerate(u_var_info):
        s_row = src_idx_map[src_id]
        b_row = 2 * n_src + band_key_to_row[(dst_id, b_idx)]
        A[s_row, k] = 1.0
        A[b_row, k] = 1.0

    for k, (src_id, dst_id, b_idx, _, _) in enumerate(p_var_info):
        var_col = offset_xp + k
        s_row = n_src + src_idx_map[src_id]
        b_row = 2 * n_src + band_key_to_row[(dst_id, b_idx)]
        A[s_row, var_col] = 1.0
        A[b_row, var_col] = 1.0

    for row_i, rhs in enumerate(band_rhs):
        lb[2 * n_src + row_i] = 0.0
        ub[2 * n_src + row_i] = float(rhs)

    A_csc = A.tocsc()
    integrality = np.ones(n_vars, dtype=int)
    var_lb = np.zeros(n_vars, dtype=float)
    var_ub = np.full(n_vars, np.inf, dtype=float)
    for k, (_, dst_id, b_idx, _, _) in enumerate(u_var_info):
        var_ub[k] = float(band_caps_for(recv_map[dst_id])[b_idx])
    for k, (_, dst_id, b_idx, _, _) in enumerate(p_var_info):
        var_ub[offset_xp + k] = float(band_caps_for(recv_map[dst_id])[b_idx])
    for s_idx, src in enumerate(problem.sources):
        var_ub[offset_su + s_idx] = float(src.unserved_eligible_users)
        var_ub[offset_sp + s_idx] = float(src.proactive_eligible_users)

    bounds = Bounds(var_lb, var_ub)
    constraints_s1 = LinearConstraint(A_csc, lb, ub)
    options = {"time_limit": max(0.05, float(time_limit_s))}

    # ---------------- Stage 1: minimize total unserved demand ----------------
    c_s1 = np.zeros(n_vars, dtype=float)
    for s_idx in range(n_src):
        c_s1[offset_su + s_idx] = 1.0

    res_s1 = milp(
        c=c_s1,
        integrality=integrality,
        bounds=bounds,
        constraints=constraints_s1,
        options=options,
    )
    has_x1 = res_s1.x is not None and np.all(np.isfinite(res_s1.x))
    s1_status, s1_optimal = _interpret_scipy_status(int(res_s1.status), bool(res_s1.success), has_x1)

    if not has_x1:
        after_snap = project_after_snapshot(snapshot, (), engine=engine)
        after_metrics = compute_recovery_metrics(after_snap)
        check = verify_recovery_constraints(problem, snapshot, after_snap, ())
        return RecoveryPlan(
            plan_id=pid,
            run_id=problem.run_id,
            state_version=problem.state_version,
            tick=problem.tick,
            strategy="optimized",
            solver_status=s1_status,
            is_optimal=False,
            solver_message=f"Stage 1 failed: {res_s1.message}",
            solver_runtime_ms=round((time.perf_counter() - t0) * 1000.0, 3),
            transfers=(),
            tower_deltas=(),
            total_unserved_demand_before=total_unserved_before,
            total_restored_unserved_users=0,
            total_proactive_moved_users=0,
            total_reallocated_users=0,
            remaining_unserved_users=problem.total_unserved_eligible,
            infeasible_sources=tuple(s.tower_id for s in problem.sources if s.unserved_eligible_users > 0),
            total_transfer_cost=0.0,
            before_metrics=before_metrics,
            after_metrics=after_metrics,
            constraint_check=check,
            allocation_policy=ALLOCATION_POLICY,
            explanation=(f"Stage 1 HiGHS solver returned status={res_s1.status}: {res_s1.message}",),
        )

    optimal_unserved = int(round(float(np.sum(res_s1.x[offset_su:offset_sp]))))

    # ---------------- Stage 2: preserve U*, minimize cost & congestion risk ----------------
    stage2_row = lil_matrix((1, n_vars), dtype=float)
    for s_idx in range(n_src):
        stage2_row[0, offset_su + s_idx] = 1.0
    A_s2 = np.vstack([A_csc.toarray(), stage2_row.toarray()]) if n_rows * n_vars <= 200_000 else None
    if A_s2 is not None:
        from scipy.sparse import csc_matrix

        A_s2_mat = csc_matrix(A_s2)
    else:
        from scipy.sparse import vstack

        A_s2_mat = vstack([A_csc, stage2_row.tocsc()], format="csc")

    lb_s2 = np.append(lb, 0.0)
    ub_s2 = np.append(ub, float(optimal_unserved))
    constraints_s2 = LinearConstraint(A_s2_mat, lb_s2, ub_s2)

    c_s2 = np.zeros(n_vars, dtype=float)
    for k, (_, _, _, _, cost) in enumerate(u_var_info):
        c_s2[k] = cost
    for k, (_, _, _, _, cost) in enumerate(p_var_info):
        c_s2[offset_xp + k] = cost
    for s_idx, src in enumerate(problem.sources):
        incentive = (
            PROACTIVE_DEGRADED_INCENTIVE
            if src.is_degraded
            else PROACTIVE_CONGESTION_INCENTIVE
        )
        c_s2[offset_sp + s_idx] = incentive

    res_s2 = milp(
        c=c_s2,
        integrality=integrality,
        bounds=bounds,
        constraints=constraints_s2,
        options=options,
    )
    has_x2 = res_s2.x is not None and np.all(np.isfinite(res_s2.x))
    s2_status, s2_optimal = _interpret_scipy_status(int(res_s2.status), bool(res_s2.success), has_x2)

    if has_x2:
        sol_x = res_s2.x
        final_status: SolverStatusLabel = s2_status
        is_optimal = bool(s1_optimal and s2_optimal)
        msg = f"Stage 1: {s1_status} (min unserved={optimal_unserved}); Stage 2: {s2_status} ({res_s2.message})."
    else:
        # Safe fallback to Stage 1 feasible incumbent; never claim Stage 2 optimality.
        sol_x = res_s1.x
        final_status = "feasible_non_optimal" if s2_status != "timeout" else "timeout"
        is_optimal = False
        msg = f"Stage 1 succeeded ({s1_status}, min unserved={optimal_unserved}); Stage 2 fallback used ({res_s2.message})."

    raw_transfers: list[TransferEdge] = []
    for k, (src_id, dst_id, _, dist_km, unit_cost) in enumerate(u_var_info):
        val = int(round(float(sol_x[k])))
        if val > 0:
            raw_transfers.append(
                TransferEdge(
                    source_tower_id=src_id,
                    target_tower_id=dst_id,
                    users=val,
                    purpose="unserved_restoration",
                    distance_km=dist_km,
                    estimated_cost=val * unit_cost,
                    projected_receiver_util=0.0,
                )
            )
    for k, (src_id, dst_id, _, dist_km, unit_cost) in enumerate(p_var_info):
        val = int(round(float(sol_x[offset_xp + k])))
        if val > 0:
            raw_transfers.append(
                TransferEdge(
                    source_tower_id=src_id,
                    target_tower_id=dst_id,
                    users=val,
                    purpose="proactive_load_balance",
                    distance_km=dist_km,
                    estimated_cost=val * unit_cost,
                    projected_receiver_util=0.0,
                )
            )

    transfers = aggregate_transfers(raw_transfers, recv_map)
    runtime_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    after_snap = project_after_snapshot(snapshot, transfers, engine=engine)
    recv_used = {tr.target_tower_id for tr in transfers}
    after_metrics = compute_recovery_metrics(after_snap, receiver_ids=recv_used or None)
    check = verify_recovery_constraints(problem, snapshot, after_snap, transfers)

    restored_u = sum(tr.users for tr in transfers if tr.purpose == "unserved_restoration")
    moved_p = sum(tr.users for tr in transfers if tr.purpose == "proactive_load_balance")
    total_moved = restored_u + moved_p
    total_cost = round(sum(tr.estimated_cost for tr in transfers), 3)

    remaining_unserved_by_src: dict[str, int] = {}
    for s_idx, src in enumerate(problem.sources):
        rem = int(round(float(sol_x[offset_su + s_idx])))
        if rem > 0:
            remaining_unserved_by_src[src.tower_id] = rem

    explanation: list[str] = [
        f"Two-stage HiGHS MILP restored {restored_u}/{problem.total_unserved_eligible} eligible unserved users and proactively shifted {moved_p} users across {len(transfers)} single-hop edges.",
        f"Safe capacity cap ({int(problem.safe_capacity_ratio*100)}%) enforced on all operational receivers; recovery-induced violations = {check.recovery_induced_violations}.",
    ]
    if remaining_unserved_by_src:
        explanation.append(
            f"Residual unserved demand remains due to insufficient safe neighbor capacity on: {remaining_unserved_by_src}."
        )
    if problem.pre_existing_over_safe_towers:
        explanation.append(
            f"Pre-existing towers already >85% load excluded from incoming traffic: {list(problem.pre_existing_over_safe_towers)}."
        )

    return RecoveryPlan(
        plan_id=pid,
        run_id=problem.run_id,
        state_version=problem.state_version,
        tick=problem.tick,
        strategy="optimized",
        solver_status=final_status,
        is_optimal=is_optimal,
        solver_message=msg,
        solver_runtime_ms=runtime_ms,
        transfers=transfers,
        tower_deltas=build_tower_deltas(snapshot, after_snap, transfers),
        total_unserved_demand_before=total_unserved_before,
        total_restored_unserved_users=restored_u,
        total_proactive_moved_users=moved_p,
        total_reallocated_users=total_moved,
        remaining_unserved_users=sum(remaining_unserved_by_src.values()),
        infeasible_sources=tuple(sorted(remaining_unserved_by_src.keys())),
        total_transfer_cost=total_cost,
        before_metrics=before_metrics,
        after_metrics=after_metrics,
        constraint_check=check,
        allocation_policy=ALLOCATION_POLICY,
        explanation=tuple(explanation),
    )
