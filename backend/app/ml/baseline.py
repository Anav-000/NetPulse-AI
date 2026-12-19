"""Transparent KPI threshold baseline for fair anomaly detection comparison.

Thresholds are fixed domain-engineering rules finalized prior to held-out test
evaluation. Both the threshold baseline and the hybrid Isolation Forest detector
use identical datasets and comparable observable inputs.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.ml.dataset import TowerSampleMeta


@dataclass(frozen=True)
class ThresholdConfig:
    """Documented static KPI limits for baseline anomaly flagging."""

    max_utilization: float = 0.85
    max_offered_load_ratio: float = 0.88
    max_latency_ms: float = 55.0
    max_packet_loss_pct: float = 1.8
    min_signal_strength_dbm: float = -94.0
    max_backhaul_utilization: float = 0.85


DEFAULT_THRESHOLD_CONFIG = ThresholdConfig()


def baseline_active_score(
    meta: TowerSampleMeta,
    cfg: ThresholdConfig = DEFAULT_THRESHOLD_CONFIG,
) -> float:
    """Continuous normalized threshold-exceedance score (higher = more anomalous).

    Value >= 1.0 corresponds to at least one threshold rule being breached.
    """
    ratios: list[float] = [
        meta.utilization / cfg.max_utilization,
        meta.offered_load_ratio / cfg.max_offered_load_ratio,
    ]
    if meta.latency_ms is not None:
        ratios.append(meta.latency_ms / cfg.max_latency_ms)
    if meta.packet_loss_pct is not None:
        ratios.append(meta.packet_loss_pct / cfg.max_packet_loss_pct)
    if meta.signal_strength_dbm is not None:
        # More negative dBm than min_signal_strength_dbm pushes ratio >= 1.0.
        ratios.append((-meta.signal_strength_dbm) / (-cfg.min_signal_strength_dbm))
    if meta.backhaul_utilization is not None:
        ratios.append(meta.backhaul_utilization / cfg.max_backhaul_utilization)
    return float(max(ratios))


def predict_baseline_sample(
    meta: TowerSampleMeta,
    cfg: ThresholdConfig = DEFAULT_THRESHOLD_CONFIG,
) -> tuple[bool, float, str]:
    """Predict `(is_anomaly, score, method)` for one sample using fixed thresholds."""
    if meta.heartbeat_unavailable:
        return True, float("inf"), "heartbeat_outage"

    score = baseline_active_score(meta, cfg)
    return score >= 1.0, score, "threshold_baseline"


def predict_baseline_batch(
    metas: tuple[TowerSampleMeta, ...],
    cfg: ThresholdConfig = DEFAULT_THRESHOLD_CONFIG,
) -> tuple[list[bool], list[float], list[str]]:
    """Run threshold baseline across a batch of sample metadata entries."""
    preds: list[bool] = []
    scores: list[float] = []
    methods: list[str] = []
    for meta in metas:
        is_anom, score, method = predict_baseline_sample(meta, cfg)
        preds.append(is_anom)
        scores.append(score)
        methods.append(method)
    return preds, scores, methods
