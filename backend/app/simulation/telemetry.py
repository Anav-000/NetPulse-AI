"""Correlated synthetic telemetry equations for NetPulse AI.

All metrics are synthetic model estimates derived from documented queueing,
radio-link, and backhaul approximations. Units are explicit in field names:
  - latency_ms: milliseconds (ms)
  - packet_loss_pct: percentage [0.0, 100.0]
  - signal_strength_dbm: RSRP-like dBm [-125.0, -52.0]
  - throughput_mbps: aggregate Mbps >= 0.0
  - utilization, offered_load_ratio, backhaul_utilization: unitless ratio
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import math

import numpy as np

from app.simulation.models import (
    NetworkTotals,
    TowerSpec,
    TowerStatus,
    TowerTelemetry,
)

SIM_EPOCH = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
TICK_DURATION_SECONDS = 300  # 5 synthetic minutes per tick (288 ticks = 24h)
DIURNAL_PERIOD_TICKS = 288

# AR(1) temporal correlation parameters
AR_RHO_DEMAND = 0.78
AR_SIGMA_DEMAND = 0.055
AR_RHO_KPI = 0.65


def sim_timestamp_for_tick(tick: int) -> str:
    """Return deterministic ISO-8601 UTC timestamp for a simulation tick."""
    ts = SIM_EPOCH + timedelta(seconds=tick * TICK_DURATION_SECONDS)
    return ts.isoformat().replace("+00:00", "Z")


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def diurnal_load_factor(spec: TowerSpec, tick: int) -> float:
    """Smooth 24-hour diurnal load factor centered on the tower's baseline."""
    angle = (2.0 * math.pi * tick / DIURNAL_PERIOD_TICKS) + spec.diurnal_phase_rad
    return clamp(spec.baseline_load_ratio + 0.14 * math.sin(angle), 0.25, 0.80)


def compute_native_demand(
    spec: TowerSpec,
    tick: int,
    demand_ar_z: float,
    demand_multiplier: float = 1.0,
    demand_add_users: float = 0.0,
) -> int:
    """Compute non-negative integer native offered demand for one tower."""
    base_ratio = clamp(diurnal_load_factor(spec, tick) + demand_ar_z, 0.18, 0.88)
    raw = spec.max_capacity_users * base_ratio * demand_multiplier + demand_add_users
    return max(10, int(round(raw)))


def classify_observable_status(
    *,
    is_outage: bool,
    utilization: float,
    offered_load_ratio: float,
    latency_ms: float | None,
    packet_loss_pct: float | None,
    signal_strength_dbm: float | None,
    backhaul_utilization: float | None,
) -> TowerStatus:
    """Determine operational status strictly from observable metrics."""
    if is_outage:
        return "outage"
    if offered_load_ratio >= 0.90 or utilization >= 0.88:
        return "congested"
    if (
        (latency_ms is not None and latency_ms >= 65.0)
        or (packet_loss_pct is not None and packet_loss_pct >= 2.0)
        or (signal_strength_dbm is not None and signal_strength_dbm <= -95.0)
        or (backhaul_utilization is not None and backhaul_utilization >= 0.88)
    ):
        return "degraded"
    return "operational"


def compute_tower_telemetry(
    *,
    spec: TowerSpec,
    tick: int,
    native_offered_demand_users: int,
    incoming_redistributed_users: int,
    outgoing_redistributed_users: int,
    is_outage: bool,
    latency_add_ms: float = 0.0,
    packet_loss_add_pct: float = 0.0,
    rsrp_drop_dbm: float = 0.0,
    backhaul_add: float = 0.0,
    kpi_noise: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0),
) -> TowerTelemetry:
    """Compute correlated observable telemetry for a single tower.

    `kpi_noise` holds AR(1)-smoothed zero-mean noise terms:
    `(lat_ms_noise, loss_pct_noise, rsrp_dbm_noise, backhaul_noise)`.

    This pure function is reused in Phase 5 recovery benchmarking so before/after
    KPI estimates follow identical synthetic equations.
    """
    if native_offered_demand_users < 0:
        raise ValueError("native_offered_demand_users must be non-negative")
    if incoming_redistributed_users < 0 or outgoing_redistributed_users < 0:
        raise ValueError("redistributed user counts must be non-negative")
    if outgoing_redistributed_users > native_offered_demand_users:
        raise ValueError(
            "outgoing_redistributed_users cannot exceed native_offered_demand_users"
        )

    offered_demand = (
        native_offered_demand_users
        - outgoing_redistributed_users
        + incoming_redistributed_users
    )
    offered_load_ratio = offered_demand / max(1, spec.max_capacity_users)
    timestamp = sim_timestamp_for_tick(tick)

    if is_outage:
        return TowerTelemetry(
            tower_id=spec.tower_id,
            zone=spec.zone,
            tick=tick,
            sim_timestamp=timestamp,
            status="outage",
            max_capacity_users=spec.max_capacity_users,
            native_offered_demand_users=native_offered_demand_users,
            incoming_redistributed_users=incoming_redistributed_users,
            outgoing_redistributed_users=outgoing_redistributed_users,
            offered_demand_users=offered_demand,
            served_users=0,
            unserved_users=offered_demand,
            connected_users=0,
            utilization=0.0,
            offered_load_ratio=round(offered_load_ratio, 4),
            latency_ms=None,
            packet_loss_pct=None,
            signal_strength_dbm=None,
            throughput_mbps=None,
            backhaul_utilization=None,
            tower_availability=0.0,
        )

    served_users = min(offered_demand, spec.max_capacity_users)
    unserved_users = offered_demand - served_users
    utilization = served_users / max(1, spec.max_capacity_users)
    overload_excess = max(0.0, offered_load_ratio - 1.0)

    lat_noise, loss_noise, rsrp_noise, bh_noise = kpi_noise

    # RSRP degrades mildly with cell loading (breathing) and sharply under interference.
    signal_strength_dbm = round(
        clamp(
            spec.base_rsrp_dbm - 5.5 * utilization - rsrp_drop_dbm + rsrp_noise,
            -125.0,
            -52.0,
        ),
        2,
    )

    # Backhaul utilization tracks served traffic plus overload signaling and impairments.
    backhaul_utilization = round(
        clamp(
            0.70 * utilization
            + 0.12 * overload_excess
            + backhaul_add
            + bh_noise,
            0.05,
            1.0,
        ),
        4,
    )

    # Latency follows a smooth queueing curve plus overload, backhaul, and injected delays.
    u_queue = min(utilization, 0.96)
    queue_term = 3.2 * ((u_queue / (1.0 - u_queue)) ** 0.92)
    overload_lat = 75.0 * max(0.0, offered_load_ratio - 0.92)
    backhaul_lat = 30.0 * max(0.0, backhaul_utilization - 0.80)
    latency_ms = round(
        clamp(
            spec.base_latency_ms
            + queue_term
            + overload_lat
            + backhaul_lat
            + latency_add_ms
            + lat_noise,
            8.0,
            1200.0,
        ),
        2,
    )

    # Packet loss accelerates under congestion, overload, poor RSRP, and backhaul faults.
    congestion_loss = 22.0 * (max(0.0, utilization - 0.78) ** 1.55)
    overload_loss = 16.0 * overload_excess
    rsrp_loss = 0.22 * max(0.0, -88.0 - signal_strength_dbm)
    packet_loss_pct = round(
        clamp(
            0.06
            + congestion_loss
            + overload_loss
            + rsrp_loss
            + packet_loss_add_pct
            + loss_noise,
            0.0,
            100.0,
        ),
        3,
    )

    # Throughput scales with active load, degraded by packet loss, poor RSRP, and contention.
    eta_rsrp = clamp(1.0 - 0.028 * max(0.0, -82.0 - signal_strength_dbm), 0.15, 1.0)
    eta_load = clamp(
        1.0 - 0.42 * max(0.0, utilization - 0.80) - 0.35 * overload_excess,
        0.25,
        1.0,
    )
    throughput_mbps = round(
        max(
            0.0,
            spec.radio_capacity_mbps
            * utilization
            * (1.0 - packet_loss_pct / 100.0)
            * eta_rsrp
            * eta_load,
        ),
        2,
    )

    status = classify_observable_status(
        is_outage=False,
        utilization=utilization,
        offered_load_ratio=offered_load_ratio,
        latency_ms=latency_ms,
        packet_loss_pct=packet_loss_pct,
        signal_strength_dbm=signal_strength_dbm,
        backhaul_utilization=backhaul_utilization,
    )

    return TowerTelemetry(
        tower_id=spec.tower_id,
        zone=spec.zone,
        tick=tick,
        sim_timestamp=timestamp,
        status=status,
        max_capacity_users=spec.max_capacity_users,
        native_offered_demand_users=native_offered_demand_users,
        incoming_redistributed_users=incoming_redistributed_users,
        outgoing_redistributed_users=outgoing_redistributed_users,
        offered_demand_users=offered_demand,
        served_users=served_users,
        unserved_users=unserved_users,
        connected_users=served_users,
        utilization=round(utilization, 4),
        offered_load_ratio=round(offered_load_ratio, 4),
        latency_ms=latency_ms,
        packet_loss_pct=packet_loss_pct,
        signal_strength_dbm=signal_strength_dbm,
        throughput_mbps=throughput_mbps,
        backhaul_utilization=backhaul_utilization,
        tower_availability=1.0,
    )


def compute_network_totals(
    telemetry: tuple[TowerTelemetry, ...],
) -> NetworkTotals:
    """Aggregate tower telemetry into network-level accounting totals."""
    total_towers = len(telemetry)
    operational = sum(1 for t in telemetry if t.status == "operational")
    degraded = sum(1 for t in telemetry if t.status == "degraded")
    congested = sum(1 for t in telemetry if t.status == "congested")
    outage = sum(1 for t in telemetry if t.status == "outage")

    total_cap = sum(t.max_capacity_users for t in telemetry)
    total_native = sum(t.native_offered_demand_users for t in telemetry)
    total_redist = sum(t.outgoing_redistributed_users for t in telemetry)
    total_served = sum(t.served_users for t in telemetry)
    total_unserved = sum(t.unserved_users for t in telemetry)

    tower_avail_pct = (
        round(((total_towers - outage) / total_towers) * 100.0, 2)
        if total_towers > 0
        else 0.0
    )
    user_avail_pct = (
        round((total_served / total_native) * 100.0, 2)
        if total_native > 0
        else 100.0
    )

    return NetworkTotals(
        total_towers=total_towers,
        operational_towers=operational,
        degraded_towers=degraded,
        congested_towers=congested,
        outage_towers=outage,
        total_capacity_users=total_cap,
        total_native_offered_demand=total_native,
        total_redistributed_users=total_redist,
        total_served_users=total_served,
        total_unserved_users=total_unserved,
        tower_availability_pct=tower_avail_pct,
        user_availability_pct=user_avail_pct,
    )


def advance_ar1(
    prev: np.ndarray,
    rng: np.random.Generator,
    rho: float,
    sigma: float,
) -> np.ndarray:
    """Advance an AR(1) stationary Gaussian process vector."""
    innovation_scale = math.sqrt(max(0.0, 1.0 - rho * rho)) * sigma
    return rho * prev + rng.normal(0.0, innovation_scale, size=prev.shape)
