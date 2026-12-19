"""Evaluation metrics for hybrid and active-tower anomaly detection.

Computes honest, uninflated held-out test metrics comparing the Isolation Forest
detector against the transparent KPI threshold baseline across:
  1. End-to-end hybrid detection (heartbeat outage check + ML vs baseline).
  2. Active-tower detection only (excluding unavailable towers).
  3. Per-scenario recall across all 6 failure scenarios.
  4. Severity-bucketed recall (low / medium / high).
  5. Per-episode metrics (each held-out seed).
  6. False-positive analysis (by zone and high-demand normal hours).
"""

from __future__ import annotations

import time
from typing import Any

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)

from app.ml.baseline import (
    DEFAULT_THRESHOLD_CONFIG,
    ThresholdConfig,
    predict_baseline_batch,
)
from app.ml.dataset import EpisodeDataset, severity_bucket
from app.ml.detector import HybridAnomalyDetector
from app.simulation import ALL_SCENARIO_TYPES


def compute_binary_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    *,
    y_score: np.ndarray | None = None,
    inference_ms: float | None = None,
) -> dict[str, Any]:
    """Compute standard binary classification metrics + confusion matrix."""
    y_t = np.asarray(y_true, dtype=np.int64)
    y_p = np.asarray(y_pred, dtype=np.int64)
    cm = confusion_matrix(y_t, y_p, labels=[0, 1])
    tn, fp, fn, tp = (int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1]))
    fpr = fp / max(1, fp + tn)
    specificity = tn / max(1, tn + fp)

    result: dict[str, Any] = {
        "total_samples": int(len(y_t)),
        "positive_samples": int(tp + fn),
        "negative_samples": int(tn + fp),
        "accuracy": round(float(accuracy_score(y_t, y_p)), 4),
        "precision": round(float(precision_score(y_t, y_p, zero_division=0)), 4),
        "recall": round(float(recall_score(y_t, y_p, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_t, y_p, zero_division=0)), 4),
        "false_positive_rate": round(float(fpr), 4),
        "specificity": round(float(specificity), 4),
        "confusion_matrix": [[tn, fp], [fn, tp]],
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "tp": tp,
    }

    if y_score is not None and len(np.unique(y_t)) == 2:
        finite_mask = np.isfinite(y_score)
        if np.all(finite_mask):
            result["roc_auc"] = round(float(roc_auc_score(y_t, y_score)), 4)
            result["pr_auc"] = round(float(average_precision_score(y_t, y_score)), 4)
        else:
            result["roc_auc"] = None
            result["pr_auc"] = None
    else:
        result["roc_auc"] = None
        result["pr_auc"] = None

    if inference_ms is not None:
        result["inference_time_ms"] = round(float(inference_ms), 3)
        result["inference_ms_per_1k_rows"] = round(
            float(inference_ms * 1000.0 / max(1, len(y_t))), 3
        )
    return result


def _per_scenario_recall(
    dataset: EpisodeDataset,
    preds_all: np.ndarray,
) -> dict[str, dict[str, Any]]:
    stats: dict[str, dict[str, Any]] = {}
    for stype in ALL_SCENARIO_TYPES:
        idxs = [
            i
            for i, lbl in enumerate(dataset.labels)
            if lbl.is_anomalous and stype in lbl.active_scenario_types
        ]
        if not idxs:
            stats[stype] = {"samples": 0, "detected": 0, "recall": None}
            continue
        detected = int(np.sum(preds_all[idxs]))
        stats[stype] = {
            "samples": len(idxs),
            "detected": detected,
            "recall": round(detected / len(idxs), 4),
        }
    return stats


def _severity_recall(
    dataset: EpisodeDataset,
    preds_active: np.ndarray,
) -> dict[str, dict[str, Any]]:
    """Compute active-tower ML recall bucketed by fault severity."""
    buckets: dict[str, list[int]] = {"low": [], "medium": [], "high": []}
    for local_i, global_i in enumerate(dataset.active_indices):
        lbl = dataset.labels[int(global_i)]
        if lbl.is_anomalous:
            buckets[severity_bucket(lbl.max_severity)].append(local_i)

    out: dict[str, dict[str, Any]] = {}
    for name, idxs in buckets.items():
        if not idxs:
            out[name] = {"samples": 0, "detected": 0, "recall": None}
        else:
            det = int(np.sum(preds_active[idxs]))
            out[name] = {
                "samples": len(idxs),
                "detected": det,
                "recall": round(det / len(idxs), 4),
            }
    return out


def _per_episode_metrics(
    dataset: EpisodeDataset,
    preds_all: np.ndarray,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for seed in dataset.seeds:
        idxs = np.array(
            [i for i, m in enumerate(dataset.meta) if m.episode_seed == seed],
            dtype=np.int64,
        )
        m = compute_binary_metrics(dataset.y_all[idxs], preds_all[idxs])
        m["episode_seed"] = seed
        results.append(m)
    return results


def _false_positive_analysis(
    dataset: EpisodeDataset,
    preds_all: np.ndarray,
    preds_active: np.ndarray,
) -> dict[str, Any]:
    """Break down false positives on normal rows by zone and high-demand periods."""
    by_zone: dict[str, dict[str, int]] = {}
    high_demand_total = 0
    high_demand_fp = 0
    normal_total = 0
    normal_fp = 0

    for local_i, global_i in enumerate(dataset.active_indices):
        gi = int(global_i)
        lbl = dataset.labels[gi]
        if lbl.is_anomalous:
            continue
        meta = dataset.meta[gi]
        is_fp = bool(preds_active[local_i])
        normal_total += 1
        if is_fp:
            normal_fp += 1
        zstat = by_zone.setdefault(meta.zone, {"normal_samples": 0, "fp": 0})
        zstat["normal_samples"] += 1
        if is_fp:
            zstat["fp"] += 1
        if meta.utilization >= 0.70 or meta.offered_load_ratio >= 0.70:
            high_demand_total += 1
            if is_fp:
                high_demand_fp += 1

    # Confirm zero false alarms from heartbeat on normal rows.
    heartbeat_fp = sum(
        1
        for i, m in enumerate(dataset.meta)
        if m.heartbeat_unavailable and not dataset.labels[i].is_anomalous and preds_all[i]
    )

    zone_summary = {
        zone: {
            "normal_samples": vals["normal_samples"],
            "false_positives": vals["fp"],
            "fpr": round(vals["fp"] / max(1, vals["normal_samples"]), 4),
        }
        for zone, vals in sorted(by_zone.items())
    }

    return {
        "active_normal_samples": normal_total,
        "active_false_positives": normal_fp,
        "active_fpr": round(normal_fp / max(1, normal_total), 4),
        "high_demand_normal_samples": high_demand_total,
        "high_demand_false_positives": high_demand_fp,
        "high_demand_fpr": round(high_demand_fp / max(1, high_demand_total), 4),
        "heartbeat_false_positives": heartbeat_fp,
        "by_zone": zone_summary,
    }


def evaluate_detector_vs_baseline(
    detector: HybridAnomalyDetector,
    dataset: EpisodeDataset,
    *,
    baseline_cfg: ThresholdConfig = DEFAULT_THRESHOLD_CONFIG,
) -> dict[str, Any]:
    """Run full comparison of `detector` vs threshold baseline on `dataset`."""
    # Active-tower Isolation Forest inference (timed).
    t0 = time.perf_counter()
    ml_active_preds, ml_active_scores = detector.predict_active_matrix(dataset.X_active)
    ml_active_ms = (time.perf_counter() - t0) * 1000.0

    # Build end-to-end hybrid prediction vector (heartbeat outages + active ML).
    hybrid_preds = np.zeros(dataset.total_samples, dtype=np.int64)
    for i, m in enumerate(dataset.meta):
        if m.heartbeat_unavailable:
            hybrid_preds[i] = 1
    hybrid_preds[dataset.active_indices] = ml_active_preds.astype(np.int64)

    # Threshold baseline inference (timed).
    t1 = time.perf_counter()
    base_all_preds_list, base_all_scores_list, _ = predict_baseline_batch(
        dataset.meta, baseline_cfg
    )
    base_ms = (time.perf_counter() - t1) * 1000.0

    base_all_preds = np.array([1 if p else 0 for p in base_all_preds_list], dtype=np.int64)
    base_all_scores = np.array(base_all_scores_list, dtype=np.float64)
    base_active_preds = base_all_preds[dataset.active_indices]
    base_active_scores = base_all_scores[dataset.active_indices]

    return {
        "split_name": dataset.split_name,
        "seeds": list(dataset.seeds),
        "dataset_summary": {
            "total_samples": dataset.total_samples,
            "active_samples": dataset.active_samples,
            "outage_samples": dataset.outage_samples,
            "positive_samples": dataset.positive_samples,
            "negative_samples": dataset.negative_samples,
            "positive_rate": round(
                dataset.positive_samples / max(1, dataset.total_samples), 4
            ),
            "active_positive_samples": dataset.active_positive_samples,
            "active_negative_samples": dataset.active_negative_samples,
            "active_positive_rate": round(
                dataset.active_positive_samples / max(1, dataset.active_samples), 4
            ),
        },
        "end_to_end": {
            "isolation_forest_hybrid": compute_binary_metrics(
                dataset.y_all, hybrid_preds, inference_ms=ml_active_ms
            ),
            "threshold_baseline": compute_binary_metrics(
                dataset.y_all, base_all_preds, inference_ms=base_ms
            ),
        },
        "active_towers_only": {
            "isolation_forest": compute_binary_metrics(
                dataset.y_active,
                ml_active_preds.astype(np.int64),
                y_score=ml_active_scores,
                inference_ms=ml_active_ms,
            ),
            "threshold_baseline": compute_binary_metrics(
                dataset.y_active,
                base_active_preds,
                y_score=base_active_scores,
                inference_ms=base_ms,
            ),
        },
        "per_scenario_recall": {
            "isolation_forest_hybrid": _per_scenario_recall(dataset, hybrid_preds),
            "threshold_baseline": _per_scenario_recall(dataset, base_all_preds),
        },
        "per_severity_active_recall": {
            "isolation_forest": _severity_recall(dataset, ml_active_preds),
            "threshold_baseline": _severity_recall(dataset, base_active_preds),
        },
        "per_episode": {
            "isolation_forest_hybrid": _per_episode_metrics(dataset, hybrid_preds),
            "threshold_baseline": _per_episode_metrics(dataset, base_all_preds),
        },
        "false_positive_analysis": {
            "isolation_forest": _false_positive_analysis(
                dataset, hybrid_preds, ml_active_preds
            ),
            "threshold_baseline": _false_positive_analysis(
                dataset, base_all_preds, base_active_preds
            ),
        },
    }
