"""Reproducible Phase 3 ML training, validation calibration, and held-out evaluation.

Strictly follows anti-leakage protocol:
  1. Generates disjoint episode splits: train (101–106, normal only),
     validation (201–203, mixed), test (301–305, untouched held-out mixed).
  2. Compares normalized `throughput_ratio` vs raw `throughput_mbps` on
     VALIDATION ONLY before locking feature schema.
  3. Fits StandardScaler + IsolationForest strictly on normal training rows.
  4. Calibrates decision threshold strictly on validation active-tower rows.
  5. Evaluates once on the held-out test set against the fixed threshold baseline.
  6. Persists trusted local joblib bundle, machine-readable JSON, and
     `docs/ML_EVALUATION.md`.
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import sys
import time

import joblib
import numpy as np
import pandas as pd
import scipy
import sklearn

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.ml.baseline import DEFAULT_THRESHOLD_CONFIG  # noqa: E402
from app.ml.dataset import (  # noqa: E402
    DEFAULT_EVAL_TICKS,
    DEFAULT_TRAIN_TICKS,
    TEST_SEEDS,
    TRAIN_SEEDS,
    VAL_SEEDS,
    build_default_splits,
    generate_split_dataset,
)
from app.ml.detector import HybridAnomalyDetector  # noqa: E402
from app.ml.evaluate import evaluate_detector_vs_baseline  # noqa: E402
from app.ml.features import (  # noqa: E402
    FEATURE_NAMES,
    RAW_THROUGHPUT_FEATURE_NAMES,
)

MODEL_PATH = BACKEND_ROOT / "artifacts" / "isolation_forest_bundle.joblib"
EVAL_JSON_PATH = BACKEND_ROOT / "artifacts" / "ml_evaluation.json"
REPORT_MD_PATH = REPO_ROOT / "docs" / "ML_EVALUATION.md"


def _fmt_cm(cm: list[list[int]]) -> str:
    return f"TN={cm[0][0]}, FP={cm[0][1]}, FN={cm[1][0]}, TP={cm[1][1]}"


def _fmt_opt(val: float | None) -> str:
    return "N/A" if val is None else f"{val:.4f}"


def main() -> None:
    print("Generating disjoint episode datasets (norm throughput)...")
    t_data_start = time.perf_counter()
    train_norm, val_norm, test_norm = build_default_splits(normalize_throughput=True)
    data_gen_ms = (time.perf_counter() - t_data_start) * 1000.0

    # Validation-only ablation: normalized throughput_ratio vs raw throughput_mbps.
    print("Running validation-only feature ablation (normalized vs raw throughput)...")
    train_raw = generate_split_dataset(
        split_name="train",
        seeds=TRAIN_SEEDS,
        ticks_per_episode=DEFAULT_TRAIN_TICKS,
        inject_scenarios=False,
        sample_stride=2,
        normalize_throughput=False,
    )
    val_raw = generate_split_dataset(
        split_name="validation",
        seeds=VAL_SEEDS,
        ticks_per_episode=DEFAULT_EVAL_TICKS,
        inject_scenarios=True,
        sample_stride=1,
        normalize_throughput=False,
    )

    ablation_norm_det = HybridAnomalyDetector(
        feature_names=FEATURE_NAMES,
        normalize_throughput=True,
        n_estimators=200,
        contamination=0.01,
        random_state=42,
    ).fit(train_norm.X_active)
    cal_norm = ablation_norm_det.calibrate_threshold(
        val_norm.X_active, val_norm.y_active, max_fpr=0.03
    )

    ablation_raw_det = HybridAnomalyDetector(
        feature_names=RAW_THROUGHPUT_FEATURE_NAMES,
        normalize_throughput=False,
        n_estimators=200,
        contamination=0.01,
        random_state=42,
    ).fit(train_raw.X_active)
    cal_raw = ablation_raw_det.calibrate_threshold(
        val_raw.X_active, val_raw.y_active, max_fpr=0.03
    )

    ablation_summary = {
        "normalized_throughput_ratio": {
            "validation_f1": cal_norm.validation_f1,
            "validation_precision": cal_norm.validation_precision,
            "validation_recall": cal_norm.validation_recall,
            "validation_fpr": cal_norm.validation_fpr,
            "threshold": cal_norm.threshold,
        },
        "raw_throughput_mbps": {
            "validation_f1": cal_raw.validation_f1,
            "validation_precision": cal_raw.validation_precision,
            "validation_recall": cal_raw.validation_recall,
            "validation_fpr": cal_raw.validation_fpr,
            "threshold": cal_raw.threshold,
        },
    }

    # Select winner strictly on validation F1 (preferring normalized on ties).
    use_normalized = cal_norm.validation_f1 >= cal_raw.validation_f1
    ablation_summary["selected_schema"] = (
        "normalized_throughput_ratio" if use_normalized else "raw_throughput_mbps"
    )
    print(f"Ablation winner (validation F1): {ablation_summary['selected_schema']}")

    if use_normalized:
        train_ds, val_ds, test_ds = train_norm, val_norm, test_norm
        chosen_features = FEATURE_NAMES
    else:
        test_raw = generate_split_dataset(
            split_name="test",
            seeds=TEST_SEEDS,
            ticks_per_episode=DEFAULT_EVAL_TICKS,
            inject_scenarios=True,
            sample_stride=1,
            normalize_throughput=False,
        )
        train_ds, val_ds, test_ds = train_raw, val_raw, test_raw
        chosen_features = RAW_THROUGHPUT_FEATURE_NAMES

    # Fit final detector strictly on normal training episodes (timed).
    t_fit_start = time.perf_counter()
    detector = HybridAnomalyDetector(
        feature_names=chosen_features,
        normalize_throughput=use_normalized,
        n_estimators=200,
        max_samples="auto",
        contamination=0.01,
        random_state=42,
    )
    detector.fit(train_ds.X_active)
    train_time_ms = (time.perf_counter() - t_fit_start) * 1000.0

    # Calibrate threshold strictly on validation active-tower rows.
    calibration = detector.calibrate_threshold(
        val_ds.X_active, val_ds.y_active, max_fpr=0.03
    )

    # Evaluate validation split (for transparency) and ONCE on untouched held-out test split.
    val_eval = evaluate_detector_vs_baseline(detector, val_ds, baseline_cfg=DEFAULT_THRESHOLD_CONFIG)
    test_eval = evaluate_detector_vs_baseline(detector, test_ds, baseline_cfg=DEFAULT_THRESHOLD_CONFIG)

    package_versions = {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "scipy": scipy.__version__,
        "scikit_learn": sklearn.__version__,
        "joblib": joblib.__version__,
    }

    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "disclaimer": (
            "All metrics are measured on synthetic NetPulse AI digital-twin "
            "episodes and MUST NOT be interpreted as real-world telecom accuracy."
        ),
        "splits": {
            "train": {
                "seeds": list(TRAIN_SEEDS),
                "ticks_per_episode": DEFAULT_TRAIN_TICKS,
                "sample_stride": 2,
                "total_samples": train_ds.total_samples,
                "active_samples": train_ds.active_samples,
                "positive_samples": train_ds.positive_samples,
                "negative_samples": train_ds.negative_samples,
            },
            "validation": {
                "seeds": list(VAL_SEEDS),
                "ticks_per_episode": DEFAULT_EVAL_TICKS,
                "sample_stride": 1,
                "total_samples": val_ds.total_samples,
                "active_samples": val_ds.active_samples,
                "outage_samples": val_ds.outage_samples,
                "positive_samples": val_ds.positive_samples,
                "negative_samples": val_ds.negative_samples,
                "active_positive_samples": val_ds.active_positive_samples,
                "active_negative_samples": val_ds.active_negative_samples,
            },
            "test": {
                "seeds": list(TEST_SEEDS),
                "ticks_per_episode": DEFAULT_EVAL_TICKS,
                "sample_stride": 1,
                "total_samples": test_ds.total_samples,
                "active_samples": test_ds.active_samples,
                "outage_samples": test_ds.outage_samples,
                "positive_samples": test_ds.positive_samples,
                "negative_samples": test_ds.negative_samples,
                "active_positive_samples": test_ds.active_positive_samples,
                "active_negative_samples": test_ds.active_negative_samples,
            },
        },
        "feature_schema": {
            "selected_features": list(chosen_features),
            "normalize_throughput": use_normalized,
            "validation_ablation": ablation_summary,
        },
        "model": {
            "algorithm": "StandardScaler + IsolationForest",
            "params": detector.model_params,
            "score_direction": "higher_is_more_anomalous (-decision_function)",
            "calibration": asdict(calibration),
            "dataset_generation_ms": round(data_gen_ms, 2),
            "training_time_ms": round(train_time_ms, 2),
        },
        "baseline_thresholds": asdict(DEFAULT_THRESHOLD_CONFIG),
        "validation_evaluation": val_eval,
        "test_evaluation": test_eval,
        "package_versions": package_versions,
    }

    # Save trusted local model artifact & machine-readable report JSON.
    detector.save(
        MODEL_PATH,
        extra_metadata={
            "train_seeds": list(TRAIN_SEEDS),
            "validation_seeds": list(VAL_SEEDS),
            "test_seeds": list(TEST_SEEDS),
            "train_sample_count": train_ds.active_samples,
            "calibration": asdict(calibration),
            "test_active_f1": test_eval["active_towers_only"]["isolation_forest"]["f1_score"],
            "test_hybrid_f1": test_eval["end_to_end"]["isolation_forest_hybrid"]["f1_score"],
            "evaluation_summary": {
                "end_to_end": test_eval["end_to_end"],
                "active_towers_only": test_eval["active_towers_only"],
            },
        },
    )
    EVAL_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    EVAL_JSON_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")

    # Write docs/ML_EVALUATION.md directly from actual measured results.
    e2e_ml = test_eval["end_to_end"]["isolation_forest_hybrid"]
    e2e_bl = test_eval["end_to_end"]["threshold_baseline"]
    act_ml = test_eval["active_towers_only"]["isolation_forest"]
    act_bl = test_eval["active_towers_only"]["threshold_baseline"]

    lines = [
        "# ML Anomaly Detection Evaluation Report",
        "",
        "> Generated automatically by `backend/scripts/run_phase3_ml.py` from real synthetic episodes. **These metrics describe performance on NetPulse AI's synthetic digital twin and MUST NOT be presented as real-world telecom carrier accuracy.**",
        "",
        "## 1. Reproducible Execution",
        "",
        "```powershell",
        "backend\\.venv\\Scripts\\python.exe backend\\scripts\\run_phase3_ml.py",
        "```",
        "",
        "- **Artifact Bundle:** `backend/artifacts/isolation_forest_bundle.joblib`",
        "- **Machine-Readable Report:** `backend/artifacts/ml_evaluation.json`",
        f"- **Dataset Generation Time:** `{data_gen_ms:.2f} ms` | **Model Fit Time:** `{train_time_ms:.2f} ms`",
        "",
        "## 2. Disjoint Episode Splits & Class Distributions",
        "",
        "| Split | Seeds | Total Rows | Active Rows | Outage Rows | Anomalous (All) | Normal (All) | Active Anomalous | Active Positive Rate |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
        f"| Train (normal only) | `{list(TRAIN_SEEDS)}` | {train_ds.total_samples:,} | {train_ds.active_samples:,} | {train_ds.outage_samples:,} | {train_ds.positive_samples:,} | {train_ds.negative_samples:,} | {train_ds.active_positive_samples:,} | {train_ds.active_positive_samples/max(1,train_ds.active_samples)*100:.2f}% |",
        f"| Validation (calibration) | `{list(VAL_SEEDS)}` | {val_ds.total_samples:,} | {val_ds.active_samples:,} | {val_ds.outage_samples:,} | {val_ds.positive_samples:,} | {val_ds.negative_samples:,} | {val_ds.active_positive_samples:,} | {val_ds.active_positive_samples/max(1,val_ds.active_samples)*100:.2f}% |",
        f"| Held-out Test | `{list(TEST_SEEDS)}` | {test_ds.total_samples:,} | {test_ds.active_samples:,} | {test_ds.outage_samples:,} | {test_ds.positive_samples:,} | {test_ds.negative_samples:,} | {test_ds.active_positive_samples:,} | {test_ds.active_positive_samples/max(1,test_ds.active_samples)*100:.2f}% |",
        "",
        "**Ground-truth labeling policy:** A `(seed, tick, tower_id)` row is labeled anomalous (`1`) iff at least one injected scenario is active on that tower at that tick. Overlapping scenarios resolve `primary_scenario_type` via `SCENARIO_PRECEDENCE`. Post-expiration recovery ticks are labeled normal (`0`).",
        "",
        "## 3. Feature Selection & Validation-Only Ablation",
        "",
        f"- **Selected Schema (`{ablation_summary['selected_schema']}`):** `{list(chosen_features)}`",
        "- **Forbidden / Excluded:** `tower_id`, `seed`, `tick`, `zone`, `status`, `tower_availability`, all scenario metadata, severity, and latent fault deltas.",
        "- **Missing values:** Outage rows (`tower_availability == 0` or missing active KPIs) are routed strictly to the deterministic heartbeat detector; missing neighbor latencies fall back to `0.0` deviation.",
        "",
        "| Feature Schema (Validation Active Towers) | Val F1 | Val Precision | Val Recall | Val FPR | Threshold |",
        "|---|---:|---:|---:|---:|---:|",
        f"| `normalized_throughput_ratio` | {cal_norm.validation_f1:.4f} | {cal_norm.validation_precision:.4f} | {cal_norm.validation_recall:.4f} | {cal_norm.validation_fpr:.4f} | {cal_norm.threshold:.4f} |",
        f"| `raw_throughput_mbps` | {cal_raw.validation_f1:.4f} | {cal_raw.validation_precision:.4f} | {cal_raw.validation_recall:.4f} | {cal_raw.validation_fpr:.4f} | {cal_raw.threshold:.4f} |",
        "",
        "## 4. Model Configuration & Validation-Only Threshold Calibration",
        "",
        f"- **Pipeline:** `StandardScaler` (fit on normal train only) → `IsolationForest(n_estimators={detector.model_params['n_estimators']}, max_samples={detector.model_params['max_samples']}, contamination={detector.model_params['contamination']}, random_state={detector.model_params['random_state']}, n_jobs=1)`",
        "- **Score direction:** `anomaly_score = -pipeline.decision_function(X)` (**higher score = more anomalous**).",
        f"- **Calibration objective:** Maximize validation active-tower F1 subject to `FPR <= {calibration.max_fpr_constraint*100:.1f}%` (satisfied: `{calibration.constraint_satisfied}`).",
        f"- **Selected threshold:** `{calibration.threshold:.6f}` (Val F1 `{calibration.validation_f1:.4f}`, Precision `{calibration.validation_precision:.4f}`, Recall `{calibration.validation_recall:.4f}`, FPR `{calibration.validation_fpr:.4f}`).",
        f"- **Fixed threshold baseline (finalized before test):** `utilization >= {DEFAULT_THRESHOLD_CONFIG.max_utilization}`, `offered_load_ratio >= {DEFAULT_THRESHOLD_CONFIG.max_offered_load_ratio}`, `latency_ms >= {DEFAULT_THRESHOLD_CONFIG.max_latency_ms}`, `packet_loss_pct >= {DEFAULT_THRESHOLD_CONFIG.max_packet_loss_pct}`, `signal_strength_dbm <= {DEFAULT_THRESHOLD_CONFIG.min_signal_strength_dbm}`, `backhaul_utilization >= {DEFAULT_THRESHOLD_CONFIG.max_backhaul_utilization}`.",
        "",
        "## 5. Held-Out Test Results (Seeds 301–305)",
        "",
        "### A. End-to-End Hybrid Detection (Heartbeat + Active Detector, All Rows)",
        "",
        "| Model | Accuracy | Precision | Recall | F1 | FPR | Specificity | Confusion Matrix | Inference (ms / 1k rows) |",
        "|---|---:|---:|---:|---:|---:|---:|---|---:|",
        f"| Isolation Forest (Hybrid) | {e2e_ml['accuracy']:.4f} | {e2e_ml['precision']:.4f} | {e2e_ml['recall']:.4f} | {e2e_ml['f1_score']:.4f} | {e2e_ml['false_positive_rate']:.4f} | {e2e_ml['specificity']:.4f} | {_fmt_cm(e2e_ml['confusion_matrix'])} | {e2e_ml['inference_ms_per_1k_rows']:.3f} |",
        f"| Threshold Baseline | {e2e_bl['accuracy']:.4f} | {e2e_bl['precision']:.4f} | {e2e_bl['recall']:.4f} | {e2e_bl['f1_score']:.4f} | {e2e_bl['false_positive_rate']:.4f} | {e2e_bl['specificity']:.4f} | {_fmt_cm(e2e_bl['confusion_matrix'])} | {e2e_bl['inference_ms_per_1k_rows']:.3f} |",
        "",
        "### B. Active-Tower Detection Only (Excludes Unavailable/Outage Towers)",
        "",
        "| Model | Accuracy | Precision | Recall | F1 | FPR | Specificity | ROC-AUC | PR-AUC | Confusion Matrix |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
        f"| Isolation Forest | {act_ml['accuracy']:.4f} | {act_ml['precision']:.4f} | {act_ml['recall']:.4f} | {act_ml['f1_score']:.4f} | {act_ml['false_positive_rate']:.4f} | {act_ml['specificity']:.4f} | {_fmt_opt(act_ml['roc_auc'])} | {_fmt_opt(act_ml['pr_auc'])} | {_fmt_cm(act_ml['confusion_matrix'])} |",
        f"| Threshold Baseline | {act_bl['accuracy']:.4f} | {act_bl['precision']:.4f} | {act_bl['recall']:.4f} | {act_bl['f1_score']:.4f} | {act_bl['false_positive_rate']:.4f} | {act_bl['specificity']:.4f} | {_fmt_opt(act_bl['roc_auc'])} | {_fmt_opt(act_bl['pr_auc'])} | {_fmt_cm(act_bl['confusion_matrix'])} |",
        "",
        "## 6. Per-Scenario Held-Out Recall (End-to-End)",
        "",
        "| Scenario | Test Samples | Isolation Forest Hybrid Recall | Threshold Baseline Recall |",
        "|---|---:|---:|---:|",
    ]

    for stype in test_eval["per_scenario_recall"]["isolation_forest_hybrid"].keys():
        m_sc = test_eval["per_scenario_recall"]["isolation_forest_hybrid"][stype]
        b_sc = test_eval["per_scenario_recall"]["threshold_baseline"][stype]
        lines.append(
            f"| `{stype}` | {m_sc['samples']} | {_fmt_opt(m_sc['recall'])} ({m_sc['detected']}/{m_sc['samples']}) | {_fmt_opt(b_sc['recall'])} ({b_sc['detected']}/{b_sc['samples']}) |"
        )

    lines.extend(
        [
            "",
            "## 7. Severity-Bucketed Active-Tower Recall",
            "",
            "| Severity Bucket | Samples | Isolation Forest Recall | Threshold Baseline Recall |",
            "|---|---:|---:|---:|",
        ]
    )
    for sev in ("low", "medium", "high"):
        ms = test_eval["per_severity_active_recall"]["isolation_forest"][sev]
        bs = test_eval["per_severity_active_recall"]["threshold_baseline"][sev]
        lines.append(
            f"| `{sev}` | {ms['samples']} | {_fmt_opt(ms['recall'])} | {_fmt_opt(bs['recall'])} |"
        )

    fp_ml = test_eval["false_positive_analysis"]["isolation_forest"]
    fp_bl = test_eval["false_positive_analysis"]["threshold_baseline"]
    lines.extend(
        [
            "",
            "## 8. False-Positive Analysis (Held-Out Normal Rows)",
            "",
            f"- **Active normal FPR:** Isolation Forest `{fp_ml['active_fpr']*100:.2f}%` ({fp_ml['active_false_positives']}/{fp_ml['active_normal_samples']}) vs Baseline `{fp_bl['active_fpr']*100:.2f}%` ({fp_bl['active_false_positives']}/{fp_bl['active_normal_samples']})",
            f"- **High-demand normal hours (`util/offered >= 0.70`):** Isolation Forest `{fp_ml['high_demand_fpr']*100:.2f}%` ({fp_ml['high_demand_false_positives']}/{fp_ml['high_demand_normal_samples']}) vs Baseline `{fp_bl['high_demand_fpr']*100:.2f}%` ({fp_bl['high_demand_false_positives']}/{fp_bl['high_demand_normal_samples']})",
            f"- **Heartbeat outage false positives:** `{fp_ml['heartbeat_false_positives']}`",
            "",
            "## 9. Per-Episode Held-Out Test Summary (Hybrid Isolation Forest)",
            "",
            "| Episode Seed | Accuracy | Precision | Recall | F1 | FPR |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for ep in test_eval["per_episode"]["isolation_forest_hybrid"]:
        lines.append(
            f"| `{ep['episode_seed']}` | {ep['accuracy']:.4f} | {ep['precision']:.4f} | {ep['recall']:.4f} | {ep['f1_score']:.4f} | {ep['false_positive_rate']:.4f} |"
        )

    lines.extend(
        [
            "",
            "## 10. Honest Limitations",
            "",
            "- Trained and tested on synthetic telemetry generated by NetPulse AI's mathematical model; real carrier KPIs include seasonal drift, hardware quirks, handover bursts, and unmodeled noise.",
            "- Low-severity gradual congestion in the first ramp tick resembles high-load normal operation, contributing to missed detections or borderline scores.",
            "- Post-scenario recovery ticks immediately drop ground-truth labels to `0`, whereas AR(1) background noise decays gradually — a mild boundary ambiguity inherent to tick-level labeling.",
            "- Static threshold baselines can be competitive or even stronger on single-axis sharp faults (e.g., severe backhaul spikes); unsupervised Isolation Forest shines primarily on multivariate shifts and adaptive scoring without manual per-KPI thresholds.",
            "",
        ]
    )

    REPORT_MD_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_MD_PATH.write_text("\n".join(lines), encoding="utf-8")

    print(f"Saved model bundle: {MODEL_PATH}")
    print(f"Saved JSON report:  {EVAL_JSON_PATH}")
    print(f"Saved Markdown:     {REPORT_MD_PATH}")
    print(
        f"Test Active IF -> P={act_ml['precision']:.4f} R={act_ml['recall']:.4f} "
        f"F1={act_ml['f1_score']:.4f} FPR={act_ml['false_positive_rate']:.4f} "
        f"ROC-AUC={_fmt_opt(act_ml['roc_auc'])} PR-AUC={_fmt_opt(act_ml['pr_auc'])}"
    )
    print(
        f"Test Active BL -> P={act_bl['precision']:.4f} R={act_bl['recall']:.4f} "
        f"F1={act_bl['f1_score']:.4f} FPR={act_bl['false_positive_rate']:.4f} "
        f"ROC-AUC={_fmt_opt(act_bl['roc_auc'])} PR-AUC={_fmt_opt(act_bl['pr_auc'])}"
    )


if __name__ == "__main__":
    main()
