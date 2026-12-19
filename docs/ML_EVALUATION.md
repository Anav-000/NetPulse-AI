# ML Anomaly Detection Evaluation Report

> Generated automatically by `backend/scripts/run_phase3_ml.py` from real synthetic episodes. **These metrics describe performance on NetPulse AI's synthetic digital twin and MUST NOT be presented as real-world telecom carrier accuracy.**

## 1. Reproducible Execution

```powershell
backend\.venv\Scripts\python.exe backend\scripts\run_phase3_ml.py
```

- **Artifact Bundle:** `backend/artifacts/isolation_forest_bundle.joblib`
- **Machine-Readable Report:** `backend/artifacts/ml_evaluation.json`
- **Dataset Generation Time:** `3217.17 ms` | **Model Fit Time:** `742.10 ms`

## 2. Disjoint Episode Splits & Class Distributions

| Split | Seeds | Total Rows | Active Rows | Outage Rows | Anomalous (All) | Normal (All) | Active Anomalous | Active Positive Rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Train (normal only) | `[101, 102, 103, 104, 105, 106]` | 25,920 | 25,920 | 0 | 0 | 25,920 | 0 | 0.00% |
| Validation (calibration) | `[201, 202, 203]` | 16,200 | 16,053 | 147 | 428 | 15,772 | 281 | 1.75% |
| Held-out Test | `[301, 302, 303, 304, 305]` | 27,000 | 26,757 | 243 | 722 | 26,278 | 479 | 1.79% |

**Ground-truth labeling policy:** A `(seed, tick, tower_id)` row is labeled anomalous (`1`) iff at least one injected scenario is active on that tower at that tick. Overlapping scenarios resolve `primary_scenario_type` via `SCENARIO_PRECEDENCE`. Post-expiration recovery ticks are labeled normal (`0`).

## 3. Feature Selection & Validation-Only Ablation

- **Selected Schema (`raw_throughput_mbps`):** `['utilization', 'offered_load_ratio', 'latency_ms', 'packet_loss_pct', 'signal_strength_dbm', 'throughput_mbps', 'backhaul_utilization', 'neighbor_avg_latency_delta']`
- **Forbidden / Excluded:** `tower_id`, `seed`, `tick`, `zone`, `status`, `tower_availability`, all scenario metadata, severity, and latent fault deltas.
- **Missing values:** Outage rows (`tower_availability == 0` or missing active KPIs) are routed strictly to the deterministic heartbeat detector; missing neighbor latencies fall back to `0.0` deviation.

| Feature Schema (Validation Active Towers) | Val F1 | Val Precision | Val Recall | Val FPR | Threshold |
|---|---:|---:|---:|---:|---:|
| `normalized_throughput_ratio` | 0.8853 | 0.8107 | 0.9751 | 0.0041 | 0.0465 |
| `raw_throughput_mbps` | 0.8975 | 0.8503 | 0.9502 | 0.0030 | 0.0544 |

## 4. Model Configuration & Validation-Only Threshold Calibration

- **Pipeline:** `StandardScaler` (fit on normal train only) → `IsolationForest(n_estimators=200, max_samples=auto, contamination=0.01, random_state=42, n_jobs=1)`
- **Score direction:** `anomaly_score = -pipeline.decision_function(X)` (**higher score = more anomalous**).
- **Calibration objective:** Maximize validation active-tower F1 subject to `FPR <= 3.0%` (satisfied: `True`).
- **Selected threshold:** `0.054352` (Val F1 `0.8975`, Precision `0.8503`, Recall `0.9502`, FPR `0.0030`).
- **Fixed threshold baseline (finalized before test):** `utilization >= 0.85`, `offered_load_ratio >= 0.88`, `latency_ms >= 55.0`, `packet_loss_pct >= 1.8`, `signal_strength_dbm <= -94.0`, `backhaul_utilization >= 0.85`.

## 5. Held-Out Test Results (Seeds 301–305)

### A. End-to-End Hybrid Detection (Heartbeat + Active Detector, All Rows)

| Model | Accuracy | Precision | Recall | F1 | FPR | Specificity | Confusion Matrix | Inference (ms / 1k rows) |
|---|---:|---:|---:|---:|---:|---:|---|---:|
| Isolation Forest (Hybrid) | 0.9949 | 0.8542 | 0.9737 | 0.9100 | 0.0046 | 0.9954 | TN=26158, FP=120, FN=19, TP=703 | 14.103 |
| Threshold Baseline | 0.9946 | 0.8463 | 0.9765 | 0.9068 | 0.0049 | 0.9951 | TN=26150, FP=128, FN=17, TP=705 | 0.831 |

### B. Active-Tower Detection Only (Excludes Unavailable/Outage Towers)

| Model | Accuracy | Precision | Recall | F1 | FPR | Specificity | ROC-AUC | PR-AUC | Confusion Matrix |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Isolation Forest | 0.9948 | 0.7931 | 0.9603 | 0.8687 | 0.0046 | 0.9954 | 0.9983 | 0.8778 | TN=26158, FP=120, FN=19, TP=460 |
| Threshold Baseline | 0.9946 | 0.7831 | 0.9645 | 0.8644 | 0.0049 | 0.9951 | 0.9959 | 0.9764 | TN=26150, FP=128, FN=17, TP=462 |

## 6. Per-Scenario Held-Out Recall (End-to-End)

| Scenario | Test Samples | Isolation Forest Hybrid Recall | Threshold Baseline Recall |
|---|---:|---:|---:|
| `congestion` | 174 | 0.9598 (167/174) | 0.9310 (162/174) |
| `tower_outage` | 77 | 1.0000 (77/77) | 1.0000 (77/77) |
| `traffic_spike` | 77 | 1.0000 (77/77) | 0.9351 (72/77) |
| `backhaul_degradation` | 150 | 1.0000 (150/150) | 1.0000 (150/150) |
| `signal_interference` | 111 | 0.8919 (99/111) | 1.0000 (111/111) |
| `multi_tower_failure` | 166 | 1.0000 (166/166) | 1.0000 (166/166) |

## 7. Severity-Bucketed Active-Tower Recall

| Severity Bucket | Samples | Isolation Forest Recall | Threshold Baseline Recall |
|---|---:|---:|---:|
| `low` | 156 | 0.9295 | 0.9615 |
| `medium` | 218 | 0.9725 | 0.9633 |
| `high` | 105 | 0.9810 | 0.9714 |

## 8. False-Positive Analysis (Held-Out Normal Rows)

- **Active normal FPR:** Isolation Forest `0.46%` (120/26278) vs Baseline `0.49%` (128/26278)
- **High-demand normal hours (`util/offered >= 0.70`):** Isolation Forest `2.12%` (119/5621) vs Baseline `2.28%` (128/5621)
- **Heartbeat outage false positives:** `0`

## 9. Per-Episode Held-Out Test Summary (Hybrid Isolation Forest)

| Episode Seed | Accuracy | Precision | Recall | F1 | FPR |
|---|---:|---:|---:|---:|---:|
| `301` | 0.9969 | 0.8954 | 0.9928 | 0.9416 | 0.0030 |
| `302` | 0.9924 | 0.7799 | 0.9538 | 0.8581 | 0.0066 |
| `303` | 0.9952 | 0.8670 | 0.9939 | 0.9261 | 0.0048 |
| `304` | 0.9956 | 0.8599 | 0.9854 | 0.9184 | 0.0042 |
| `305` | 0.9943 | 0.8675 | 0.9412 | 0.9028 | 0.0042 |

## 10. Honest Limitations

- Trained and tested on synthetic telemetry generated by NetPulse AI's mathematical model; real carrier KPIs include seasonal drift, hardware quirks, handover bursts, and unmodeled noise.
- Low-severity gradual congestion in the first ramp tick resembles high-load normal operation, contributing to missed detections or borderline scores.
- Post-scenario recovery ticks immediately drop ground-truth labels to `0`, whereas AR(1) background noise decays gradually — a mild boundary ambiguity inherent to tick-level labeling.
- Static threshold baselines can be competitive or even stronger on single-axis sharp faults (e.g., severe backhaul spikes); unsupervised Isolation Forest shines primarily on multivariate shifts and adaptive scoring without manual per-KPI thresholds.
