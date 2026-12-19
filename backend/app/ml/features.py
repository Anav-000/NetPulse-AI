"""Leakage-free observable feature extraction for active cell towers.

Only metrics observable at the current tick (plus topology capacity and active
neighbor latency) are allowed. Ground-truth labels, scenario names, severities,
tower IDs, simulation seeds, and derived operational status labels are strictly
excluded from the feature vector.
"""

from __future__ import annotations

import numpy as np

from app.simulation.models import NetworkTopology, TowerTelemetry

# Locked feature ordering for the primary normalized schema.
FEATURE_NAMES: tuple[str, ...] = (
    "utilization",
    "offered_load_ratio",
    "latency_ms",
    "packet_loss_pct",
    "signal_strength_dbm",
    "throughput_ratio",
    "backhaul_utilization",
    "neighbor_avg_latency_delta",
)

# Alternate schema kept solely for validation-set ablation (raw vs normalized throughput).
RAW_THROUGHPUT_FEATURE_NAMES: tuple[str, ...] = (
    "utilization",
    "offered_load_ratio",
    "latency_ms",
    "packet_loss_pct",
    "signal_strength_dbm",
    "throughput_mbps",
    "backhaul_utilization",
    "neighbor_avg_latency_delta",
)

# Explicit forbidden names checked by automated leakage tests.
FORBIDDEN_FEATURE_NAMES: frozenset[str] = frozenset(
    {
        "tower_id",
        "seed",
        "run_id",
        "tick",
        "zone",
        "status",
        "tower_availability",
        "is_anomalous",
        "is_anomaly",
        "scenario_type",
        "primary_scenario_type",
        "active_scenario_types",
        "scenario_id",
        "severity",
        "max_severity",
        "fault_label",
        "ground_truth",
        "is_outage",
        "latency_add_ms",
        "packet_loss_add_pct",
        "rsrp_drop_dbm",
        "backhaul_add",
        "demand_multiplier",
    }
)


def is_heartbeat_unavailable(telemetry: TowerTelemetry) -> bool:
    """Return True if tower heartbeat is lost or required active KPIs are missing."""
    return (
        telemetry.tower_availability <= 0.0
        or telemetry.latency_ms is None
        or telemetry.packet_loss_pct is None
        or telemetry.signal_strength_dbm is None
        or telemetry.throughput_mbps is None
        or telemetry.backhaul_utilization is None
    )


def neighbor_avg_latency_delta(
    tower_id: str,
    tower_latency_ms: float,
    telemetry_by_id: dict[str, TowerTelemetry],
    topology: NetworkTopology,
) -> float:
    """Compute latency difference against operational adjacent towers.

    If all neighbors are currently unavailable/outage (no valid observations),
    returns `0.0` explicitly rather than imputing zero latency into neighbor averages.
    """
    spec = topology.get_tower(tower_id)
    active_nbr_lats: list[float] = []
    for link in spec.neighbors:
        nbr = telemetry_by_id.get(link.neighbor_id)
        if nbr is not None and not is_heartbeat_unavailable(nbr) and nbr.latency_ms is not None:
            active_nbr_lats.append(nbr.latency_ms)
    if not active_nbr_lats:
        return 0.0
    return float(tower_latency_ms - (sum(active_nbr_lats) / len(active_nbr_lats)))


def extract_active_feature_vector(
    telemetry: TowerTelemetry,
    telemetry_by_id: dict[str, TowerTelemetry],
    topology: NetworkTopology,
    *,
    normalize_throughput: bool = True,
) -> np.ndarray | None:
    """Extract ordered numeric feature vector for an operational tower.

    Returns `None` when heartbeat is unavailable or required active KPIs are
    missing, ensuring outage rows are handled exclusively by the deterministic
    heartbeat detector and never imputed as healthy zeros.
    """
    if is_heartbeat_unavailable(telemetry):
        return None

    assert telemetry.latency_ms is not None
    assert telemetry.packet_loss_pct is not None
    assert telemetry.signal_strength_dbm is not None
    assert telemetry.throughput_mbps is not None
    assert telemetry.backhaul_utilization is not None

    spec = topology.get_tower(telemetry.tower_id)
    if normalize_throughput:
        throughput_feat = telemetry.throughput_mbps / max(1.0, spec.radio_capacity_mbps)
    else:
        throughput_feat = telemetry.throughput_mbps

    nbr_delta = neighbor_avg_latency_delta(
        telemetry.tower_id,
        telemetry.latency_ms,
        telemetry_by_id,
        topology,
    )

    vector = np.array(
        [
            float(telemetry.utilization),
            float(telemetry.offered_load_ratio),
            float(telemetry.latency_ms),
            float(telemetry.packet_loss_pct),
            float(telemetry.signal_strength_dbm),
            float(throughput_feat),
            float(telemetry.backhaul_utilization),
            float(nbr_delta),
        ],
        dtype=np.float64,
    )
    if not np.all(np.isfinite(vector)):
        return None
    return vector
