"""Honest side-by-side comparison and 12-scenario recovery benchmark suite."""

from __future__ import annotations

from app.optimization.models import RecoveryPlan, StrategyBenchmarkResult
from app.optimization.service import RecoveryService
from app.simulation import SimulationEngine, default_targets_for_scenario


def compare_plans(
    scenario_name: str,
    seed: int,
    optimized: RecoveryPlan,
    greedy: RecoveryPlan,
) -> StrategyBenchmarkResult:
    """Compute honest delta metrics (Optimized - Greedy), explicitly labeling ties."""
    served_delta = (
        optimized.after_metrics.total_served_customers
        - greedy.after_metrics.total_served_customers
    )
    unserved_delta = (
        optimized.after_metrics.total_unserved_customers
        - greedy.after_metrics.total_unserved_customers
    )
    health_delta = round(
        optimized.after_metrics.network_health_score
        - greedy.after_metrics.network_health_score,
        2,
    )
    util_std_delta = round(
        optimized.after_metrics.utilization_std_dev
        - greedy.after_metrics.utilization_std_dev,
        4,
    )
    cost_delta = round(optimized.total_transfer_cost - greedy.total_transfer_cost, 3)

    lat_delta: float | None = None
    if (
        optimized.after_metrics.demand_weighted_latency_ms is not None
        and greedy.after_metrics.demand_weighted_latency_ms is not None
    ):
        lat_delta = round(
            optimized.after_metrics.demand_weighted_latency_ms
            - greedy.after_metrics.demand_weighted_latency_ms,
            2,
        )

    if served_delta > 0:
        outcome = f"Optimized served +{served_delta} more customers"
    elif served_delta < 0:
        outcome = f"Greedy served +{-served_delta} more customers"
    elif cost_delta < -0.01:
        outcome = f"Tie on served; optimized lower cost ({cost_delta:+.2f})"
    elif cost_delta > 0.01:
        outcome = f"Tie on served; greedy lower cost ({cost_delta:+.2f})"
    else:
        outcome = "Exact tie on served demand and transfer cost"

    return StrategyBenchmarkResult(
        scenario_name=scenario_name,
        seed=seed,
        run_id=optimized.run_id,
        state_version=optimized.state_version,
        optimized=optimized,
        greedy=greedy,
        served_delta_opt_minus_greedy=served_delta,
        unserved_delta_opt_minus_greedy=unserved_delta,
        health_delta_opt_minus_greedy=health_delta,
        latency_delta_opt_minus_greedy_ms=lat_delta,
        util_std_delta_opt_minus_greedy=util_std_delta,
        cost_delta_opt_minus_greedy=cost_delta,
        outcome_summary=outcome,
    )


def build_benchmark_scenario_engine(
    scenario_key: str,
    *,
    seed: int = 42,
) -> tuple[SimulationEngine, str]:
    """Build reproducible pre-recovery engine state for each of the 12 benchmark cases."""
    engine = SimulationEngine(seed=seed)
    for _ in range(4):
        engine.step()
    topo = engine.topology

    if scenario_key == "1_single_tower_outage":
        targets = default_targets_for_scenario(topo, "tower_outage")
        engine.inject_scenario("tower_outage", target_tower_ids=targets, severity=1.0, duration_ticks=10)
        return engine, "Single-tower outage"

    if scenario_key == "2_severe_congestion":
        targets = default_targets_for_scenario(topo, "congestion")
        engine.inject_scenario("congestion", target_tower_ids=targets, severity=1.0, duration_ticks=10)
        engine.step()
        engine.step()
        return engine, "Severe network congestion"

    if scenario_key == "3_sudden_traffic_spike":
        targets = default_targets_for_scenario(topo, "traffic_spike")
        engine.inject_scenario("traffic_spike", target_tower_ids=targets, severity=1.0, duration_ticks=8)
        return engine, "Sudden traffic spike"

    if scenario_key == "4_backhaul_degradation":
        targets = default_targets_for_scenario(topo, "backhaul_degradation")
        engine.inject_scenario("backhaul_degradation", target_tower_ids=targets, severity=0.9, duration_ticks=8)
        return engine, "Backhaul degradation"

    if scenario_key == "5_signal_interference":
        targets = default_targets_for_scenario(topo, "signal_interference")
        engine.inject_scenario("signal_interference", target_tower_ids=targets, severity=0.9, duration_ticks=8)
        return engine, "Signal interference"

    if scenario_key == "6_multi_tower_failure":
        targets = default_targets_for_scenario(topo, "multi_tower_failure")
        engine.inject_scenario("multi_tower_failure", target_tower_ids=targets, severity=1.0, duration_ticks=10)
        return engine, "Multi-tower failure"

    if scenario_key == "7_insufficient_neighbor_capacity":
        # Take down a suburban edge tower + surge its neighbors past safe cap so full recovery is impossible.
        sub = next(t for t in topo.towers if t.zone == "suburban_edge")
        engine.inject_scenario("tower_outage", target_tower_ids=(sub.tower_id,), severity=1.0, duration_ticks=10)
        nbrs = sub.neighbor_ids
        engine.inject_scenario("traffic_spike", target_tower_ids=nbrs, severity=0.95, duration_ticks=10)
        return engine, "Insufficient neighboring capacity"

    if scenario_key == "8_no_eligible_receivers":
        # Fail a tower AND all of its direct neighbors -> zero eligible receivers for the isolated source tower.
        sub = next(t for t in topo.towers if t.zone == "suburban_edge")
        targets = (sub.tower_id,) + sub.neighbor_ids
        engine.inject_scenario("multi_tower_failure", target_tower_ids=targets, severity=1.0, duration_ticks=10)
        return engine, "No eligible operational receivers (isolated source tower)"

    if scenario_key == "9_healthy_network":
        return engine, "Healthy network (no recovery needed)"

    if scenario_key == "10_shared_receiver_competition":
        # Take down 3 clustered CBD/Transit towers sharing neighbors + add heavy spike on neighbors.
        cbd = [t.tower_id for t in topo.towers if t.zone == "core_cbd"][:3]
        engine.inject_scenario("multi_tower_failure", target_tower_ids=tuple(cbd), severity=1.0, duration_ticks=10)
        # Raise load on remaining CBD towers to create tight shared headroom.
        rest_cbd = tuple(t.tower_id for t in topo.towers if t.zone == "core_cbd")[3:]
        engine.inject_scenario("traffic_spike", target_tower_ids=rest_cbd, severity=0.75, duration_ticks=10)
        return engine, "Shared receiver competition"

    if scenario_key == "11_existing_allocation":
        # Apply an existing partial manual allocation before re-optimizing (tests zero double-counting).
        out_id = default_targets_for_scenario(topo, "tower_outage")[0]
        nbr_id = topo.get_tower(out_id).neighbors[0].neighbor_id
        engine.inject_scenario("tower_outage", target_tower_ids=(out_id,), severity=1.0, duration_ticks=10)
        engine.set_recovery_allocations([(out_id, nbr_id, 150)], note="prior-manual-alloc")
        return engine, "Previously applied recovery allocation"

    if scenario_key == "12_receiver_failure_after_recovery":
        # Apply recovery for outage A -> B, then fail receiver B -> must safely rebalance!
        out_id = default_targets_for_scenario(topo, "tower_outage")[0]
        engine.inject_scenario("tower_outage", target_tower_ids=(out_id,), severity=1.0, duration_ticks=10)
        svc = RecoveryService()
        first_plan = svc.preview(engine).optimized
        svc.apply_plan(engine, first_plan, idempotency_key="bench-init-12")
        # Fail the largest receiver tower used by first plan!
        assert first_plan.transfers
        failed_recv = max(first_plan.transfers, key=lambda tr: tr.users).target_tower_id
        engine.inject_scenario("tower_outage", target_tower_ids=(failed_recv,), severity=1.0, duration_ticks=10)
        return engine, "Receiver failure following recovery"

    raise ValueError(f"Unknown benchmark scenario key: {scenario_key}")


ALL_BENCHMARK_KEYS: tuple[str, ...] = (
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


def run_benchmark_suite(
    *,
    seeds: tuple[int, ...] = (42, 77, 123),
) -> list[StrategyBenchmarkResult]:
    """Run all 12 benchmark cases across `seeds` using identical cloned states."""
    svc = RecoveryService()
    results: list[StrategyBenchmarkResult] = []
    for key in ALL_BENCHMARK_KEYS:
        for seed in seeds:
            engine, label = build_benchmark_scenario_engine(key, seed=seed)
            bundle = svc.preview(engine)
            results.append(
                compare_plans(
                    scenario_name=label,
                    seed=seed,
                    optimized=bundle.optimized,
                    greedy=bundle.greedy,
                )
            )
    return results
