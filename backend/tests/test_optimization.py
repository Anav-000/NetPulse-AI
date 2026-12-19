"""Comprehensive tests for Phase 5 HiGHS MILP self-healing optimization."""

from dataclasses import replace

import numpy as np
import pytest

from app.optimization import (
    DuplicateApplicationError,
    InvalidPlanError,
    NetworkRecoveryMetrics,
    PermittedEdge,
    ReceiverCapacity,
    RecoveryProblem,
    RecoveryService,
    StalePlanError,
    TowerRecoveryDemand,
    TransferEdge,
    build_benchmark_scenario_engine,
    build_recovery_problem,
    compare_plans,
    compute_receiver_bands,
    solve_greedy_plan,
    solve_milp_plan,
)
from app.simulation import (
    NeighborLink,
    NetworkSnapshot,
    NetworkTopology,
    SimulationEngine,
    TowerSpec,
    compute_network_totals,
    compute_tower_telemetry,
)


def _build_4node_shared_capacity_fixture() -> tuple[NetworkSnapshot, RecoveryProblem]:
    """Construct a textbook 4-node shared-capacity graph where greedy strands users.

    Topology:
      - S1 (outage, demand=100) connected to R_BIG only
      - S2 (outage, demand=100) connected to R_BIG and R_ALT
      - R_BIG (safe headroom=100)
      - R_ALT (safe headroom=100)

    Because S2 ties with S1 on unserved demand (both 100), let's make S2 demand=120
    and S1 demand=80, with R_BIG headroom=120 and R_ALT headroom=80:
      - Greedy processes largest outage first (S2=120) -> sends ALL 120 to R_BIG
        (since R_BIG has highest headroom 120 > 80!). Then S1=80 has ONLY R_BIG
        as neighbor, which now has 0 headroom -> S1 strands 80 users! Total served = 120.
      - MILP jointly solves: S2 -> R_ALT (80) + S2 -> R_BIG (40), S1 -> R_BIG (80).
        Total served = 200 (0 unserved!).
    """
    def _spec(tid: str, cap: int, nbrs: tuple[tuple[str, float], ...]) -> TowerSpec:
        return TowerSpec(
            tower_id=tid,
            name=tid,
            zone="core_cbd",
            lat=28.6,
            lon=77.2,
            x=0.0,
            y=0.0,
            max_capacity_users=cap,
            radio_capacity_mbps=float(cap),
            backhaul_capacity_mbps=float(cap * 1.2),
            base_latency_ms=16.0,
            base_rsrp_dbm=-75.0,
            diurnal_phase_rad=0.0,
            baseline_load_ratio=0.5,
            neighbors=tuple(NeighborLink(n, d) for n, d in nbrs),
        )

    towers = (
        _spec("S1", 200, (("R_BIG", 1.0),)),
        _spec("S2", 200, (("R_BIG", 1.0), ("R_ALT", 1.5))),
        _spec("R_BIG", 200, (("S1", 1.0), ("S2", 1.0))),
        _spec("R_ALT", 200, (("S2", 1.5),)),
    )
    edges = (("R_ALT", "S2", 1.5), ("R_BIG", "S1", 1.0), ("R_BIG", "S2", 1.0))
    topo = NetworkTopology(seed=1, towers=towers, edges=edges)

    # Safe cap at 85% of 200 = 170. Give R_BIG native=50 (headroom=120), R_ALT native=90 (headroom=80).
    tels = (
        compute_tower_telemetry(
            spec=towers[0], tick=0, native_offered_demand_users=80,
            incoming_redistributed_users=0, outgoing_redistributed_users=0, is_outage=True,
        ),
        compute_tower_telemetry(
            spec=towers[1], tick=0, native_offered_demand_users=120,
            incoming_redistributed_users=0, outgoing_redistributed_users=0, is_outage=True,
        ),
        compute_tower_telemetry(
            spec=towers[2], tick=0, native_offered_demand_users=50,
            incoming_redistributed_users=0, outgoing_redistributed_users=0, is_outage=False,
        ),
        compute_tower_telemetry(
            spec=towers[3], tick=0, native_offered_demand_users=90,
            incoming_redistributed_users=0, outgoing_redistributed_users=0, is_outage=False,
        ),
    )
    snap = NetworkSnapshot(
        run_id="toy-4node",
        seed=1,
        tick=0,
        state_version=1,
        sim_timestamp="2026-01-01T00:00:00Z",
        topology=topo,
        telemetry=tels,
        active_allocations=(),
        totals=compute_network_totals(tels),
    )
    problem = build_recovery_problem(snap)
    return snap, problem


def test_shared_capacity_milp_matches_exhaustive_optimum_and_beats_greedy() -> None:
    snap, problem = _build_4node_shared_capacity_fixture()

    # Exhaustive reference enumeration over feasible integer allocations.
    best_restored = -1
    for s1_to_big in range(0, 81):
        for s2_to_big in range(0, min(120, 120 - s1_to_big) + 1):
            s2_to_alt = min(120 - s2_to_big, 80)
            total = s1_to_big + s2_to_big + s2_to_alt
            if total > best_restored:
                best_restored = total
    assert best_restored == 200

    opt = solve_milp_plan(problem, snap)
    grd = solve_greedy_plan(problem, snap)

    assert opt.is_optimal is True
    assert opt.solver_status == "optimal"
    assert opt.constraint_check.all_passed is True
    assert grd.constraint_check.all_passed is True
    assert opt.total_restored_unserved_users == best_restored
    assert opt.remaining_unserved_users == 0
    # Greedy picks S2->R_BIG(120) first and strands S1(80)!
    assert grd.total_restored_unserved_users == 120
    assert grd.remaining_unserved_users == 80
    assert opt.total_restored_unserved_users > grd.total_restored_unserved_users


def test_all_12_benchmark_scenarios_satisfy_hard_constraints() -> None:
    svc = RecoveryService()
    keys = (
        "1_single_tower_outage",
        "2_severe_congestion",
        "3_sudden_traffic_spike",
        "4_backhaul_degradation",
        "5_signal_interference",
        "6_multi_tower_failure",
        "7_insufficient_neighbor_capacity",
        "8_no_eligible_receivers",
        "9_healthy_network",
        "10_shared_receiver_competition",
        "11_existing_allocation",
        "12_receiver_failure_after_recovery",
    )
    for key in keys:
        engine, label = build_benchmark_scenario_engine(key, seed=42)
        before_snap = engine.clone_snapshot()
        before_ver = engine.state_version
        before_tick = engine.tick

        bundle = svc.preview(engine)

        # Preview must NEVER mutate live simulation state, clock, or version.
        assert engine.state_version == before_ver
        assert engine.tick == before_tick
        assert engine.clone_snapshot().telemetry == before_snap.telemetry

        for plan in (bundle.optimized, bundle.greedy):
            assert plan.constraint_check.all_passed is True, f"{label} ({plan.strategy}): {plan.constraint_check.errors}"
            assert plan.constraint_check.recovery_induced_violations == 0
            assert plan.constraint_check.customer_conservation_exact is True
            assert plan.constraint_check.operational_receivers_only is True
            assert plan.constraint_check.permitted_adjacency_only is True
            assert plan.constraint_check.no_self_loops_or_cycles is True
            assert plan.constraint_check.integer_non_negative is True

        # If Stage 1 is proven optimal, MILP must restore >= greedy unserved users.
        if bundle.optimized.is_optimal:
            assert (
                bundle.optimized.total_restored_unserved_users
                >= bundle.greedy.total_restored_unserved_users
            )

        if key == "9_healthy_network":
            assert bundle.optimized.solver_status == "no_recovery_needed"
            assert bundle.optimized.total_reallocated_users == 0
        if key == "8_no_eligible_receivers":
            assert bundle.optimized.remaining_unserved_users > 0
            assert len(bundle.optimized.infeasible_sources) >= 1


def test_receiver_bands_pre_existing_overload_and_zero_demand() -> None:
    safe_cap, b1, b2, b3 = compute_receiver_bands(native_demand=500, max_capacity=1000)
    assert safe_cap == 850
    assert b1 == 150  # 500 -> 650
    assert b2 == 130  # 650 -> 780
    assert b3 == 70   # 780 -> 850
    assert b1 + b2 + b3 == 350

    # Pre-existing overload (>85%) must return zero headroom without error.
    safe_ov, ob1, ob2, ob3 = compute_receiver_bands(native_demand=920, max_capacity=1000)
    assert safe_ov == 850
    assert (ob1, ob2, ob3) == (0, 0, 0)

    # Zero-demand healthy tower requires no recovery.
    engine = SimulationEngine(seed=42)
    snap = engine.clone_snapshot()
    zero_tels = tuple(
        replace(
            t,
            native_offered_demand_users=0,
            offered_demand_users=0,
            served_users=0,
            connected_users=0,
            unserved_users=0,
            utilization=0.0,
            offered_load_ratio=0.0,
        )
        for t in snap.telemetry
    )
    zero_snap = replace(snap, telemetry=zero_tels)
    prob = build_recovery_problem(zero_snap)
    assert prob.sources == ()
    plan = solve_milp_plan(prob, zero_snap)
    assert plan.solver_status == "no_recovery_needed"
    assert plan.total_reallocated_users == 0


def test_state_versioning_stale_reject_duplicate_prevent_reset_and_rollback() -> None:
    engine = SimulationEngine(seed=42)
    engine.inject_scenario("tower_outage", target_tower_ids=("TWR-007",), severity=1.0, duration_ticks=10)
    svc = RecoveryService()

    bundle = svc.preview(engine)
    plan = bundle.optimized
    assert plan.total_reallocated_users > 0

    # Apply succeeds atomically and persists across future ticks.
    receipt = svc.apply_plan(engine, plan, idempotency_key="apply-key-1")
    assert receipt.applied_state_version > receipt.based_on_state_version
    assert len(engine.active_allocations) == len(plan.transfers)

    next_snap = engine.step()
    assert len(next_snap.active_allocations) == len(plan.transfers)
    assert next_snap.totals.total_redistributed_users > 0

    # Duplicate apply (same key or same plan_id) rejected.
    with pytest.raises(DuplicateApplicationError):
        svc.apply_plan(engine, plan, idempotency_key="apply-key-1")
    with pytest.raises(DuplicateApplicationError):
        svc.apply_plan(engine, plan, idempotency_key="different-key")

    # Stale plan rejected after tick advances.
    stale_plan = svc.preview(engine).optimized
    engine.step()
    with pytest.raises(StalePlanError):
        svc.apply_plan(engine, stale_plan, recompute_if_stale=False)

    # Same stale plan with recompute_if_stale=True safely recomputes and applies.
    recomp_receipt = svc.apply_plan(engine, stale_plan, recompute_if_stale=True)
    assert recomp_receipt.recomputed is True

    # Reset invalidates any prior run's plan.
    old_plan = svc.preview(engine).optimized
    engine.reset(seed=99)
    engine.inject_scenario("tower_outage", target_tower_ids=("TWR-007",), severity=1.0, duration_ticks=10)
    with pytest.raises(StalePlanError):
        svc.apply_plan(engine, old_plan, recompute_if_stale=False)

    # Invalid tampered plan (non-adjacent / offline target) fails and leaves state untouched.
    live_snap = engine.clone_snapshot()
    pre_allocs = engine.active_allocations
    bad_transfer = TransferEdge(
        source_tower_id="TWR-007",
        target_tower_id="TWR-007",  # illegal self-loop!
        users=50,
        purpose="unserved_restoration",
        distance_km=0.0,
        estimated_cost=0.0,
        projected_receiver_util=0.5,
    )
    bad_plan = replace(
        svc.preview(engine).optimized,
        plan_id="BAD-PLAN-1",
        transfers=(bad_transfer,),
    )
    with pytest.raises(InvalidPlanError):
        svc.apply_plan(engine, bad_plan)
    assert engine.active_allocations == pre_allocs
    assert engine.state_version == live_snap.state_version


def test_receiver_failure_after_recovery_triggers_safe_rebalance() -> None:
    engine = SimulationEngine(seed=42)
    engine.inject_scenario("tower_outage", target_tower_ids=("TWR-007",), severity=1.0, duration_ticks=10)
    svc = RecoveryService()

    initial_plan = svc.preview(engine).optimized
    svc.apply_plan(engine, initial_plan, idempotency_key="init-rebal")
    failed_receiver = max(initial_plan.transfers, key=lambda tr: tr.users).target_tower_id

    # Now the receiver itself suffers an outage.
    engine.inject_scenario("tower_outage", target_tower_ids=(failed_receiver,), severity=1.0, duration_ticks=10)
    rebalanced = svc.revalidate_or_rebalance(engine)

    assert rebalanced is not None
    assert rebalanced.constraint_check.all_passed is True
    # Failed receiver must receive ZERO incoming users in the rebalanced plan.
    assert all(tr.target_tower_id != failed_receiver for tr in rebalanced.transfers)
    assert all(a.target_tower_id != failed_receiver for a in engine.active_allocations)


def test_randomized_100_recovery_problems_preserve_all_invariants() -> None:
    rng = np.random.default_rng(202605)
    svc = RecoveryService(time_limit_s=1.0)
    scenario_choices = (
        "tower_outage",
        "congestion",
        "traffic_spike",
        "backhaul_degradation",
        "signal_interference",
        "multi_tower_failure",
    )

    non_optimal_count = 0
    for idx in range(100):
        seed = 500 + idx
        engine = SimulationEngine(seed=seed)
        warmup = int(rng.integers(0, 6))
        for _ in range(warmup):
            engine.step()

        n_faults = int(rng.integers(1, 4))
        tower_ids = [t.tower_id for t in engine.topology.towers]
        for _ in range(n_faults):
            stype = str(rng.choice(scenario_choices))
            k = 2 if stype == "multi_tower_failure" else int(rng.integers(1, 3))
            chosen = tuple(str(x) for x in rng.choice(tower_ids, size=k, replace=False))
            sev = round(float(rng.uniform(0.3, 1.0)), 2)
            engine.inject_scenario(stype, target_tower_ids=chosen, severity=sev, duration_ticks=8)  # type: ignore[arg-type]

        engine.step()
        bundle = svc.preview(engine)
        opt, grd = bundle.optimized, bundle.greedy

        assert opt.constraint_check.all_passed is True, f"iter {idx}: {opt.constraint_check.errors}"
        assert grd.constraint_check.all_passed is True, f"iter {idx}: {grd.constraint_check.errors}"
        assert opt.constraint_check.recovery_induced_violations == 0
        assert grd.constraint_check.recovery_induced_violations == 0
        assert opt.total_reallocated_users + opt.remaining_unserved_users >= opt.total_restored_unserved_users

        if opt.is_optimal:
            assert opt.total_restored_unserved_users >= grd.total_restored_unserved_users
        else:
            non_optimal_count += 1

    # Sanity expectation: HiGHS solves all small 30-tower problems cleanly within 1s.
    assert non_optimal_count == 0
