"""Comprehensive tests for Phase 4 incident intelligence & customer impact."""

from dataclasses import replace

import pytest

from app.intelligence import (
    CONFIRMATION_STATUS_UNCONFIRMED,
    IncidentManager,
    aggregate_network_health,
    assess_incident_severity,
    classify_root_cause,
    estimate_tower_impact,
)
from app.simulation import (
    NetworkSnapshot,
    NetworkTotals,
    SimulationEngine,
    TowerTelemetry,
    default_targets_for_scenario,
)


def _make_active_telemetry(
    base: TowerTelemetry,
    *,
    util: float = 0.55,
    load: float | None = None,
    lat: float = 22.0,
    loss: float = 0.1,
    rsrp: float = -78.0,
    tp: float = 550.0,
    bh: float = 0.42,
    unserved: int = 0,
) -> TowerTelemetry:
    offered_load = util if load is None else load
    served = int(round(base.max_capacity_users * min(util, 1.0)))
    return replace(
        base,
        status="operational",
        offered_demand_users=served + unserved,
        native_offered_demand_users=served + unserved,
        served_users=served,
        connected_users=served,
        unserved_users=unserved,
        utilization=util,
        offered_load_ratio=offered_load,
        latency_ms=lat,
        packet_loss_pct=loss,
        signal_strength_dbm=rsrp,
        throughput_mbps=tp,
        backhaul_utilization=bh,
        tower_availability=1.0,
    )


def test_all_five_root_cause_classes_and_evidence_and_no_leakage() -> None:
    engine = SimulationEngine(seed=42)
    topo = engine.topology
    snap = engine.clone_snapshot()
    tmap = snap.telemetry_map()
    base = tmap["TWR-001"]

    # 1. tower_outage
    out_tel = replace(
        base,
        status="outage",
        served_users=0,
        connected_users=0,
        unserved_users=base.offered_demand_users,
        utilization=0.0,
        latency_ms=None,
        packet_loss_pct=None,
        signal_strength_dbm=None,
        throughput_mbps=None,
        backhaul_utilization=None,
        tower_availability=0.0,
    )
    d_out = classify_root_cause(out_tel, {**tmap, "TWR-001": out_tel}, topo)
    assert d_out.primary_cause == "tower_outage"
    assert d_out.confirmation_status == CONFIRMATION_STATUS_UNCONFIRMED
    assert len(d_out.evidence) >= 2
    assert len(d_out.recommended_actions) >= 1

    # 2. congestion
    cong_tel = _make_active_telemetry(base, util=0.98, load=1.12, lat=112.0, loss=4.2, rsrp=-80.0, bh=0.78)
    d_cong = classify_root_cause(cong_tel, {**tmap, "TWR-001": cong_tel}, topo)
    assert d_cong.primary_cause == "congestion"
    assert d_cong.confirmation_status == CONFIRMATION_STATUS_UNCONFIRMED
    assert any(e.metric == "offered_load_ratio" for e in d_cong.evidence)

    # 3. backhaul_degradation
    bh_tel = _make_active_telemetry(base, util=0.52, load=0.52, lat=165.0, loss=7.5, rsrp=-79.0, bh=0.86)
    d_bh = classify_root_cause(bh_tel, {**tmap, "TWR-001": bh_tel}, topo)
    assert d_bh.primary_cause == "backhaul_degradation"
    assert d_bh.confirmation_status == CONFIRMATION_STATUS_UNCONFIRMED
    assert any(e.metric == "backhaul_utilization" for e in d_bh.evidence)

    # 4. signal_interference
    rf_tel = _make_active_telemetry(base, util=0.50, load=0.50, lat=32.0, loss=5.4, rsrp=-108.0, tp=180.0, bh=0.38)
    d_rf = classify_root_cause(rf_tel, {**tmap, "TWR-001": rf_tel}, topo)
    assert d_rf.primary_cause == "signal_interference"
    assert d_rf.confirmation_status == CONFIRMATION_STATUS_UNCONFIRMED
    assert any(e.metric == "signal_strength_dbm" for e in d_rf.evidence)

    # 5. unknown_anomaly fallback (mild/ambiguous telemetry)
    unk_tel = _make_active_telemetry(base, util=0.68, load=0.68, lat=42.0, loss=0.8, rsrp=-84.0, tp=500.0, bh=0.50)
    d_unk = classify_root_cause(unk_tel, {**tmap, "TWR-001": unk_tel}, topo)
    assert d_unk.primary_cause == "unknown_anomaly"
    assert d_unk.confirmation_status == CONFIRMATION_STATUS_UNCONFIRMED
    assert len(d_unk.evidence) >= 1


def test_overlapping_causes_surface_alternative_causes() -> None:
    engine = SimulationEngine(seed=42)
    snap = engine.clone_snapshot()
    tmap = snap.telemetry_map()
    base = tmap["TWR-001"]

    # High load + severe interference simultaneously -> both plausible!
    mixed = _make_active_telemetry(
        base, util=0.95, load=0.96, lat=92.0, loss=6.5, rsrp=-106.0, tp=210.0, bh=0.72
    )
    diag = classify_root_cause(mixed, {**tmap, "TWR-001": mixed}, engine.topology)
    assert diag.primary_cause in ("congestion", "signal_interference")
    alt_names = {c for c, _ in diag.alternative_causes}
    assert len(alt_names) >= 1
    assert {"congestion", "signal_interference"}.issubset({diag.primary_cause} | alt_names)


def test_customer_impact_bounds_zero_demand_and_no_double_counting() -> None:
    engine = SimulationEngine(seed=42)
    src = default_targets_for_scenario(engine.topology, "tower_outage")[0]
    dst = engine.topology.get_tower(src).neighbors[0].neighbor_id
    engine.inject_scenario("tower_outage", target_tower_ids=(src,), duration_ticks=5)
    engine.set_recovery_allocations([(src, dst, 200)])
    snap = engine.step()

    health = aggregate_network_health(snap)
    assert health.total_served_customers + health.total_unserved_customers == health.total_native_demand
    assert 0 <= health.estimated_degraded_customers <= health.total_served_customers
    assert health.estimated_affected_customers == min(
        health.total_native_demand,
        health.total_unserved_customers + health.estimated_degraded_customers,
    )
    assert health.tower_availability_pct != health.customer_service_availability_pct
    assert 0.0 <= health.network_health_score <= 100.0

    # Zero-demand snapshot edge case.
    zero_rows = tuple(
        replace(
            t,
            native_offered_demand_users=0,
            incoming_redistributed_users=0,
            outgoing_redistributed_users=0,
            offered_demand_users=0,
            served_users=0,
            connected_users=0,
            unserved_users=0,
            utilization=0.0,
            offered_load_ratio=0.0,
        )
        for t in snap.telemetry
        if t.status != "outage"
    )
    zero_snap = NetworkSnapshot(
        run_id="zero-run",
        seed=1,
        tick=0,
        state_version=1,
        sim_timestamp=snap.sim_timestamp,
        topology=snap.topology,
        telemetry=zero_rows,
        active_allocations=(),
        totals=NetworkTotals(
            total_towers=len(zero_rows),
            operational_towers=len(zero_rows),
            degraded_towers=0,
            congested_towers=0,
            outage_towers=0,
            total_capacity_users=1000,
            total_native_offered_demand=0,
            total_redistributed_users=0,
            total_served_users=0,
            total_unserved_users=0,
            tower_availability_pct=100.0,
            user_availability_pct=100.0,
        ),
    )
    zero_health = aggregate_network_health(zero_snap)
    assert zero_health.customer_service_availability_pct == 100.0
    assert zero_health.estimated_affected_customers == 0
    assert zero_health.total_native_demand == 0


def test_healthy_vs_all_outage_health_score() -> None:
    engine = SimulationEngine(seed=42)
    healthy_snap = engine.step()
    h_ok = aggregate_network_health(healthy_snap)
    assert h_ok.network_health_score > 90.0
    assert h_ok.offline_towers == 0

    all_ids = tuple(t.tower_id for t in engine.topology.towers)
    engine.inject_scenario("multi_tower_failure", target_tower_ids=all_ids, duration_ticks=2)
    dead_snap = engine.step()
    h_dead = aggregate_network_health(dead_snap)
    assert h_dead.network_health_score == 0.0
    assert h_dead.tower_availability_pct == 0.0
    assert h_dead.customer_service_availability_pct == 0.0


def test_severity_scoring_boundaries_and_ml_alone_not_critical() -> None:
    engine = SimulationEngine(seed=42)
    base = engine.clone_snapshot().telemetry[0]

    # Tiny low-impact anomaly must stay LOW / P4 even if ML flags it.
    low_imp = estimate_tower_impact(
        _make_active_telemetry(base, util=0.72, lat=36.0, loss=0.3, rsrp=-82.0)
    )
    sev_low = assess_incident_severity(
        impact=low_imp,
        total_native_demand=20000,
        occurrence_count=1,
        affected_tower_count=1,
        congested_neighbor_count=0,
        is_outage=False,
    )
    assert sev_low.severity == "low"
    assert sev_low.priority == "P4"

    # Large multi-tower outage -> CRITICAL / P1.
    crit_imp = replace(
        low_imp,
        disconnected_customers=1800,
        degraded_customers=0,
        affected_customers=1800,
        service_degradation_pct=100.0,
    )
    sev_crit = assess_incident_severity(
        impact=crit_imp,
        total_native_demand=20000,
        occurrence_count=5,
        affected_tower_count=3,
        congested_neighbor_count=2,
        is_outage=True,
    )
    assert sev_crit.severity == "critical"
    assert sev_crit.priority == "P1"


def test_incident_deduplication_lifecycle_reopen_cause_change_and_reset() -> None:
    engine = SimulationEngine(seed=42)
    mgr = IncidentManager(detector=None, cooldown_ticks=2)
    target = "TWR-007"

    # Inject outage for 3 ticks (1, 2, 3).
    engine.inject_scenario(
        "tower_outage", target_tower_ids=(target,), start_tick=1, duration_ticks=3
    )
    open1, _ = mgr.process_snapshot(engine.step())  # tick 1
    assert len(open1) == 1
    inc_id = open1[0].incident_id
    assert open1[0].status == "active"
    assert open1[0].occurrence_count == 1
    assert open1[0].detection_method == "heartbeat_outage"

    open2, _ = mgr.process_snapshot(engine.step())  # tick 2
    assert len(open2) == 1
    assert open2[0].incident_id == inc_id  # deduplicated!
    assert open2[0].occurrence_count == 2

    # Cause change during active incident keeps same ID and appends cause_history.
    engine.clear_scenario()
    engine.inject_scenario(
        "backhaul_degradation",
        target_tower_ids=(target,),
        severity=0.9,
        start_tick=3,
        duration_ticks=1,
    )
    open3, _ = mgr.process_snapshot(engine.step())  # tick 3
    assert len(open3) == 1
    assert open3[0].incident_id == inc_id
    assert open3[0].cause_history == ("tower_outage", "backhaul_degradation")

    # Single normal tick -> recovered (NOT immediately resolved!).
    open4, _ = mgr.process_snapshot(engine.step())  # tick 4 (normal)
    assert len(open4) == 1
    assert open4[0].status == "recovered"
    assert open4[0].consecutive_normal_ticks == 1

    # Recurring anomaly during cooldown reopens SAME incident.
    engine.inject_scenario(
        "tower_outage", target_tower_ids=(target,), start_tick=5, duration_ticks=1
    )
    open5, _ = mgr.process_snapshot(engine.step())  # tick 5
    assert open5[0].incident_id == inc_id
    assert open5[0].status == "active"
    assert open5[0].consecutive_normal_ticks == 0

    # Two consecutive normal ticks -> resolved!
    open6, _ = mgr.process_snapshot(engine.step())  # tick 6 (normal 1)
    assert open6[0].status == "recovered"
    open7, h7 = mgr.process_snapshot(engine.step())  # tick 7 (normal 2 -> resolved)
    assert len(open7) == 0
    assert h7.resolved_incident_count == 1

    # Reset simulation -> old run incidents stay isolated, new fault gets new run_id.
    engine.inject_scenario("tower_outage", target_tower_ids=(target,), start_tick=8, duration_ticks=5)
    open8, _ = mgr.process_snapshot(engine.step())  # tick 8 (new incident after resolution)
    assert len(open8) == 1
    assert open8[0].incident_id != inc_id

    reset_snap = engine.reset(seed=99)
    open_reset, _ = mgr.process_snapshot(reset_snap)
    assert len(open_reset) == 0
    all_incs = mgr.get_all_incidents()
    assert all(i.status == "resolved" for i in all_incs)


def test_threshold_safety_net_fires_without_ml_detector() -> None:
    engine = SimulationEngine(seed=42)
    # detector=None simulates ML missing/disabled; high-impact threshold still catches it.
    mgr = IncidentManager(detector=None, cooldown_ticks=2)
    engine.inject_scenario("backhaul_degradation", target_tower_ids=("TWR-010",), severity=0.95, duration_ticks=3)
    open_incs, _ = mgr.process_snapshot(engine.step())
    assert len(open_incs) == 1
    assert open_incs[0].detection_method == "threshold_safety_net"
    assert open_incs[0].threshold_detected is True
    assert open_incs[0].ml_detected is False
    assert open_incs[0].diagnosis.primary_cause == "backhaul_degradation"


def test_incident_manager_validates_cooldown() -> None:
    with pytest.raises(ValueError, match="cooldown_ticks"):
        IncidentManager(cooldown_ticks=0)
