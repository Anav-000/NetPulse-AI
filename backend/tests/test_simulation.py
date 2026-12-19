"""Comprehensive unit and 1,000-tick stress tests for the digital twin."""

from collections import deque
from dataclasses import FrozenInstanceError, fields

import numpy as np
import pytest

from app.simulation import (
    ALL_ZONES,
    SimulationEngine,
    TowerTelemetry,
    build_topology,
)


def _assert_accounting_invariants(snapshot) -> None:
    """Assert exact customer accounting and capacity bounds across all towers."""
    sum_native = 0
    sum_offered = 0
    sum_served = 0
    sum_unserved = 0
    sum_in = 0
    sum_out = 0

    for t in snapshot.telemetry:
        assert isinstance(t.native_offered_demand_users, int)
        assert isinstance(t.served_users, int)
        assert isinstance(t.unserved_users, int)
        assert isinstance(t.incoming_redistributed_users, int)
        assert isinstance(t.outgoing_redistributed_users, int)
        assert t.native_offered_demand_users >= 0
        assert t.incoming_redistributed_users >= 0
        assert t.outgoing_redistributed_users >= 0
        assert t.outgoing_redistributed_users <= t.native_offered_demand_users
        assert (
            t.offered_demand_users
            == t.native_offered_demand_users
            - t.outgoing_redistributed_users
            + t.incoming_redistributed_users
        )
        assert t.served_users + t.unserved_users == t.offered_demand_users
        assert 0 <= t.served_users <= t.max_capacity_users
        assert t.connected_users == t.served_users
        assert 0.0 <= t.utilization <= 1.0

        if t.status == "outage":
            assert t.served_users == 0
            assert t.connected_users == 0
            assert t.unserved_users == t.offered_demand_users
            assert t.tower_availability == 0.0
            assert t.latency_ms is None
            assert t.packet_loss_pct is None
            assert t.signal_strength_dbm is None
            assert t.throughput_mbps is None
            assert t.backhaul_utilization is None
        else:
            assert t.tower_availability == 1.0
            assert t.latency_ms is not None and 8.0 <= t.latency_ms <= 1200.0
            assert t.packet_loss_pct is not None and 0.0 <= t.packet_loss_pct <= 100.0
            assert (
                t.signal_strength_dbm is not None
                and -125.0 <= t.signal_strength_dbm <= -52.0
            )
            assert t.throughput_mbps is not None and t.throughput_mbps >= 0.0
            assert (
                t.backhaul_utilization is not None
                and 0.0 <= t.backhaul_utilization <= 1.0
            )

        sum_native += t.native_offered_demand_users
        sum_offered += t.offered_demand_users
        sum_served += t.served_users
        sum_unserved += t.unserved_users
        sum_in += t.incoming_redistributed_users
        sum_out += t.outgoing_redistributed_users

    assert sum_in == sum_out
    assert sum_offered == sum_native
    assert sum_served + sum_unserved == sum_native
    assert snapshot.totals.total_native_offered_demand == sum_native
    assert snapshot.totals.total_served_users == sum_served
    assert snapshot.totals.total_unserved_users == sum_unserved
    assert snapshot.totals.total_redistributed_users == sum_out


def test_topology_30_towers_5_zones_connected_and_symmetric() -> None:
    topo = build_topology(seed=42)
    assert len(topo.towers) == 30

    zones_present = {t.zone for t in topo.towers}
    assert zones_present == set(ALL_ZONES)

    ids = {t.tower_id for t in topo.towers}
    assert len(ids) == 30

    # No self-loops, no duplicate edges, symmetric adjacency, positive distances.
    seen_pairs: set[tuple[str, str]] = set()
    for u, v, dist in topo.edges:
        assert u != v
        assert u in ids and v in ids
        assert dist > 0
        pair = (u, v) if u < v else (v, u)
        assert pair not in seen_pairs
        seen_pairs.add(pair)

    tmap = topo.tower_map()
    for t in topo.towers:
        assert t.max_capacity_users > 0
        nbr_ids = [link.neighbor_id for link in t.neighbors]
        assert len(nbr_ids) == len(set(nbr_ids))
        assert t.tower_id not in nbr_ids
        for link in t.neighbors:
            assert link.distance_km > 0
            assert t.tower_id in tmap[link.neighbor_id].neighbor_ids
            reverse = next(
                r for r in tmap[link.neighbor_id].neighbors if r.neighbor_id == t.tower_id
            )
            assert reverse.distance_km == link.distance_km

    # BFS reachability verifies single connected component.
    start = topo.towers[0].tower_id
    visited = {start}
    queue = deque([start])
    while queue:
        cur = queue.popleft()
        for nbr in tmap[cur].neighbor_ids:
            if nbr not in visited:
                visited.add(nbr)
                queue.append(nbr)
    assert visited == ids


def test_topology_reproducible_and_seed_variable() -> None:
    t1 = build_topology(seed=42)
    t2 = build_topology(seed=42)
    t3 = build_topology(seed=99)

    assert t1 == t2
    assert t1.edges != t3.edges or [x.lat for x in t1.towers] != [x.lat for x in t3.towers]


def test_engine_identical_seed_reproducibility_and_telemetry_isolation() -> None:
    e1 = SimulationEngine(seed=123)
    e2 = SimulationEngine(seed=123)

    for _ in range(15):
        s1 = e1.step()
        s2 = e2.step()
        assert s1.telemetry == s2.telemetry
        assert s1.sim_timestamp == s2.sim_timestamp
        assert s1.totals == s2.totals

    # Ensure zero ground-truth or scenario leakage in TowerTelemetry fields.
    telemetry_field_names = {f.name for f in fields(TowerTelemetry)}
    forbidden = {
        "is_anomalous",
        "scenario_type",
        "scenario_id",
        "fault_label",
        "injected_fault",
        "ground_truth",
        "latency_add_ms",
        "packet_loss_add_pct",
        "rsrp_drop_dbm",
    }
    assert telemetry_field_names.isdisjoint(forbidden)


def test_snapshot_isolation_and_monotonic_state_versions() -> None:
    engine = SimulationEngine(seed=42)
    snap0 = engine.clone_snapshot()
    initial_run = snap0.run_id
    v0 = snap0.state_version

    # Frozen dataclass prevents external mutation of live state.
    with pytest.raises(FrozenInstanceError):
        snap0.tick = 999  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        snap0.telemetry[0].served_users = 0  # type: ignore[misc]

    snap1 = engine.step()
    assert snap1.state_version > v0
    assert snap0.tick == 0
    assert snap1.tick == 1

    sc = engine.inject_scenario("congestion", severity=0.8, duration_ticks=5)
    assert engine.state_version > snap1.state_version
    v_after_inject = engine.state_version

    engine.clear_scenario(sc.scenario_id)
    assert engine.state_version > v_after_inject
    v_after_clear = engine.state_version

    snap_reset = engine.reset(seed=42)
    assert snap_reset.tick == 0
    assert snap_reset.state_version > v_after_clear
    assert snap_reset.run_id != initial_run


def test_persistent_recovery_allocations_across_ticks() -> None:
    engine = SimulationEngine(seed=42)
    src = engine.topology.towers[0].tower_id
    dst = engine.topology.towers[0].neighbors[0].neighbor_id

    engine.inject_scenario("tower_outage", target_tower_ids=(src,), duration_ticks=10)
    before = engine.clone_snapshot().telemetry_map()
    assert before[src].served_users == 0
    assert before[src].unserved_users == before[src].native_offered_demand_users

    engine.set_recovery_allocations([(src, dst, 250)], note="manual-phase2-test")
    for _ in range(4):
        snap = engine.step()
        _assert_accounting_invariants(snap)
        tmap = snap.telemetry_map()
        assert len(snap.active_allocations) == 1
        assert tmap[src].outgoing_redistributed_users == 250
        assert tmap[dst].incoming_redistributed_users == 250
        assert tmap[src].served_users == 0

    # Invalid allocation edge rejected.
    non_nbr = next(
        t.tower_id
        for t in engine.topology.towers
        if t.tower_id != src and t.tower_id not in engine.topology.get_tower(src).neighbor_ids
    )
    with pytest.raises(ValueError, match="non-adjacent"):
        engine.set_recovery_allocations([(src, non_nbr, 50)])

    with pytest.raises(ValueError, match="Self-loop"):
        engine.set_recovery_allocations([(src, src, 50)])

    with pytest.raises(ValueError, match="non-negative"):
        engine.set_recovery_allocations([(src, dst, -10)])

    engine.clear_recovery_allocations()
    assert len(engine.active_allocations) == 0


def test_statistical_telemetry_correlations() -> None:
    engine = SimulationEngine(seed=77)
    utils: list[float] = []
    lats: list[float] = []
    losses: list[float] = []

    # Collect normal + congestion samples across ticks.
    for tick in range(80):
        if tick == 20:
            engine.inject_scenario(
                "congestion",
                target_tower_ids=("TWR-001", "TWR-002", "TWR-003", "TWR-004"),
                severity=0.9,
                duration_ticks=40,
            )
        snap = engine.step()
        for t in snap.telemetry:
            if t.status != "outage" and t.latency_ms is not None and t.packet_loss_pct is not None:
                utils.append(t.utilization)
                lats.append(t.latency_ms)
                losses.append(t.packet_loss_pct)

    corr_util_lat = float(np.corrcoef(utils, lats)[0, 1])
    corr_util_loss = float(np.corrcoef(utils, losses)[0, 1])
    assert corr_util_lat > 0.55
    assert corr_util_loss > 0.45


def test_1000_tick_stress_stability() -> None:
    engine = SimulationEngine(seed=2026)
    prev_version = engine.state_version

    for tick in range(1, 1001):
        if tick == 100:
            engine.inject_scenario("congestion", severity=0.85, duration_ticks=30)
        elif tick == 250:
            engine.inject_scenario("tower_outage", severity=1.0, duration_ticks=25)
        elif tick == 420:
            engine.inject_scenario("traffic_spike", severity=0.9, duration_ticks=15)
        elif tick == 580:
            engine.inject_scenario("backhaul_degradation", severity=0.8, duration_ticks=20)
        elif tick == 740:
            engine.inject_scenario("signal_interference", severity=0.85, duration_ticks=20)
        elif tick == 880:
            engine.inject_scenario("multi_tower_failure", severity=1.0, duration_ticks=15)

        snap = engine.step()
        assert snap.tick == tick
        assert snap.state_version > prev_version
        prev_version = snap.state_version
        _assert_accounting_invariants(snap)

    # Confirm all scenarios expired cleanly by tick 1000.
    assert len(engine.active_scenarios) == 0
    assert engine.clone_snapshot().totals.outage_towers == 0
