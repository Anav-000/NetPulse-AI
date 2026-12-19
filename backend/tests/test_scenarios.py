"""Unit tests for all 6 failure scenarios, lifecycle, overlap, and RNG isolation."""

import pytest

from app.simulation import (
    ALL_SCENARIO_TYPES,
    SimulationEngine,
    default_targets_for_scenario,
)


def test_all_six_scenarios_produce_distinct_observable_effects() -> None:
    for stype in ALL_SCENARIO_TYPES:
        engine = SimulationEngine(seed=42)
        baseline_snap = engine.clone_snapshot()
        baseline_map = baseline_snap.telemetry_map()

        targets = default_targets_for_scenario(engine.topology, stype)
        sc = engine.inject_scenario(
            stype,
            target_tower_ids=targets,
            severity=0.9,
            duration_ticks=5,
        )
        # Advance 2 ticks so gradual congestion ramp reaches near full strength.
        engine.step()
        during_snap = engine.step()
        during_map = during_snap.telemetry_map()
        gt = engine.get_ground_truth_labels()

        for tid in targets:
            assert gt[tid].is_anomalous is True
            assert stype in gt[tid].active_scenario_types
            base = baseline_map[tid]
            cur = during_map[tid]

            if stype in ("tower_outage", "multi_tower_failure"):
                assert cur.status == "outage"
                assert cur.served_users == 0
                assert cur.unserved_users == cur.offered_demand_users
                assert cur.latency_ms is None
                assert cur.packet_loss_pct is None
                assert cur.signal_strength_dbm is None
                assert cur.throughput_mbps is None
            elif stype == "congestion":
                assert cur.offered_load_ratio > base.offered_load_ratio + 0.25
                assert cur.latency_ms is not None and base.latency_ms is not None
                assert cur.latency_ms > base.latency_ms
                assert cur.status in ("congested", "degraded")
            elif stype == "traffic_spike":
                assert cur.offered_load_ratio > base.offered_load_ratio + 0.45
                assert cur.status == "congested"
            elif stype == "backhaul_degradation":
                assert cur.latency_ms is not None and base.latency_ms is not None
                assert cur.packet_loss_pct is not None and base.packet_loss_pct is not None
                assert cur.latency_ms > base.latency_ms + 80.0
                assert cur.packet_loss_pct > base.packet_loss_pct + 4.0
                assert cur.signal_strength_dbm is not None and cur.signal_strength_dbm > -92.0
            elif stype == "signal_interference":
                assert cur.signal_strength_dbm is not None and base.signal_strength_dbm is not None
                assert cur.signal_strength_dbm < base.signal_strength_dbm - 20.0
                assert cur.packet_loss_pct is not None and base.packet_loss_pct is not None
                assert cur.packet_loss_pct > base.packet_loss_pct + 2.0

        if stype == "multi_tower_failure":
            assert len(targets) >= 2

        # Advance until expiration.
        while engine.tick < sc.end_tick:
            engine.step()

        assert len(engine.active_scenarios) == 0
        gt_after = engine.get_ground_truth_labels()
        for tid in targets:
            assert gt_after[tid].is_anomalous is False


def test_scenario_activation_and_expiration_timing() -> None:
    engine = SimulationEngine(seed=42)
    target = "TWR-005"
    engine.inject_scenario(
        "tower_outage",
        target_tower_ids=(target,),
        severity=1.0,
        start_tick=3,
        duration_ticks=2,  # active on ticks 3 and 4, expired at tick 5
    )

    for expected_tick in (1, 2):
        snap = engine.step()
        assert snap.tick == expected_tick
        assert snap.telemetry_map()[target].status != "outage"

    for expected_tick in (3, 4):
        snap = engine.step()
        assert snap.tick == expected_tick
        assert snap.telemetry_map()[target].status == "outage"

    snap5 = engine.step()
    assert snap5.tick == 5
    assert snap5.telemetry_map()[target].status != "outage"
    assert len(engine.active_scenarios) == 0


def test_overlapping_scenarios_deterministic_resolution() -> None:
    e1 = SimulationEngine(seed=55)
    e2 = SimulationEngine(seed=55)
    target = "TWR-001"

    # Inject in opposite order; precedence resolution must produce identical output.
    e1.inject_scenario(
        "congestion", target_tower_ids=(target,), severity=0.6, duration_ticks=5, scenario_id="S-A"
    )
    e1.inject_scenario(
        "backhaul_degradation", target_tower_ids=(target,), severity=0.7, duration_ticks=5, scenario_id="S-B"
    )

    e2.inject_scenario(
        "backhaul_degradation", target_tower_ids=(target,), severity=0.7, duration_ticks=5, scenario_id="S-B"
    )
    e2.inject_scenario(
        "congestion", target_tower_ids=(target,), severity=0.6, duration_ticks=5, scenario_id="S-A"
    )

    assert e1.clone_snapshot().telemetry_map()[target] == e2.clone_snapshot().telemetry_map()[target]
    gt1 = e1.get_ground_truth_labels()[target]
    gt2 = e2.get_ground_truth_labels()[target]
    assert gt1.primary_scenario_type == "backhaul_degradation"
    assert gt1.active_scenario_types == gt2.active_scenario_types

    # Outage dominates overlapping active impairments.
    e1.inject_scenario(
        "tower_outage", target_tower_ids=(target,), severity=1.0, duration_ticks=3, scenario_id="S-C"
    )
    assert e1.clone_snapshot().telemetry_map()[target].status == "outage"
    assert e1.get_ground_truth_labels()[target].primary_scenario_type == "tower_outage"


def test_scenario_does_not_perturb_unaffected_normal_rng() -> None:
    clean = SimulationEngine(seed=42)
    injected = SimulationEngine(seed=42)
    target = "TWR-001"
    unaffected = "TWR-030"

    injected.inject_scenario(
        "signal_interference",
        target_tower_ids=(target,),
        severity=0.9,
        duration_ticks=6,
    )

    for _ in range(10):
        s_clean = clean.step().telemetry_map()
        s_inj = injected.step().telemetry_map()
        assert s_clean[unaffected] == s_inj[unaffected]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"scenario_type": "congestion", "severity": 0.0},
        {"scenario_type": "congestion", "severity": 1.5},
        {"scenario_type": "congestion", "start_tick": -1},
        {"scenario_type": "congestion", "duration_ticks": 0},
        {"scenario_type": "congestion", "target_tower_ids": ()},
        {"scenario_type": "congestion", "target_tower_ids": ("TWR-999",)},
        {"scenario_type": "congestion", "target_tower_ids": ("TWR-001", "TWR-001")},
        {"scenario_type": "multi_tower_failure", "target_tower_ids": ("TWR-001",)},
    ],
)
def test_invalid_scenario_parameters_rejected(kwargs: dict[str, object]) -> None:
    engine = SimulationEngine(seed=42)
    with pytest.raises(ValueError):
        engine.inject_scenario(**kwargs)  # type: ignore[arg-type]
