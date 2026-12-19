# Incident Intelligence & Customer Impact Report (Phase 4)

> Generated automatically by `backend/scripts/run_phase4_demo.py` using the untouched Phase 3 Isolation Forest bundle (`backend/artifacts/isolation_forest_bundle.joblib`). All customer degradation and network health values are **synthetic model estimates**, and every root cause is explicitly **`probable_unconfirmed`**.

## 1. Root Cause Classification Rules (Observable KPIs Only)

| Probable Cause | Key Observable Rules | Topology Context |
|---|---|---|
| `tower_outage` | `tower_availability == 0` or missing active KPIs (`heartbeat_outage`) | Reports neighbor operational/offline counts |
| `congestion` | High `offered_load_ratio`/`utilization` (`>= 0.85`), queueing-consistent latency (`>= 45 ms`), loss (`>= 1.0%`), healthy RSRP | Tracks congested adjacent towers |
| `backhaul_degradation` | Elevated latency (`>= 55 ms`), loss (`>= 1.8%`), disproportionate `backhaul_utilization` (`>= 0.70*util + 0.18`) at moderate radio load (`< 0.82`) | Boosts strength when neighbor(s) share elevated latency |
| `signal_interference` | Weak RSRP (`<= -93 dBm`), elevated loss (`>= 1.5%`), low per-user throughput (`< 0.72 Mbps/user`) | Distinguishes localized RF fault |
| `unknown_anomaly` | Fallback whenever no cause reaches `evidence_strength >= 0.40` | Surfaces raw KPIs for operator triage |

All diagnoses carry `confirmation_status: "probable_unconfirmed"`. Heuristic `evidence_strength` (`0.0–1.0`) is **not** a calibrated statistical probability.

## 2. Customer Impact, Severity & Network Health Formulas

- **Disconnected customers (exact simulator count):** `tower.unserved_users` (post-redistribution — zero double-counting).
- **Degraded customers (synthetic estimate):** subset of `tower.served_users` weighted by `0.35*lat_deg + 0.30*loss_deg + 0.20*rsrp_deg + 0.15*util_deg` (zeroed below `5%` threshold to avoid AR(1) noise inflation).
- **Affected customers (deduplicated):** `min(offered_demand, disconnected + degraded)`.
- **Severity score (0–100, zero points for ML flag alone):** affected share (`30`) + unserved demand (`25`) + service degradation (`20`) + persistence (`10`) + blast radius (`10`) + cascading risk (`5`). Maps to `low/P4 (<20)`, `medium/P3 (20–41.9)`, `high/P2 (42–64.9)`, `critical/P1 (>=65)`.
- **Composite Network Health Score (0–100):** `40%` demand-weighted customer service availability + `20%` tower-weighted availability + `20%` active-tower latency health + `20%` active-tower packet loss health.

## 3. All Six Failure Scenarios (Actual Pipeline Output, severity = 0.88)

| Expected Scenario | Target(s) | Detected Probable Cause | Strength | Detection Method | Severity (Priority) | Score | Lead Tower Impact | Net Health | Lifecycle |
|---|---|---|---:|---|---|---:|---|---:|---|
| `congestion` | `TWR-001, TWR-002` | `congestion` | 0.74 | `isolation_forest` | `medium (P3)` | 20.8 | `disc=0, deg=288, aff=288` | 98.6 | active -> recovered -> resolved |
| `tower_outage` | `TWR-007` | `tower_outage` | 0.95 | `heartbeat_outage` | `high (P2)` | 53.2 | `disc=411, deg=0, aff=411` | 98.2 | active -> recovered -> resolved |
| `traffic_spike` | `TWR-013` | `congestion` | 0.96 | `combined_ml_and_threshold` | `low (P4)` | 19.2 | `disc=0, deg=323, aff=323` | 99.5 | active -> recovered -> resolved |
| `backhaul_degradation` | `TWR-020, TWR-021` | `backhaul_degradation` | 0.94 | `combined_ml_and_threshold` | `medium (P3)` | 28.2 | `disc=0, deg=281, aff=281` | 97.3 | active -> recovered -> resolved |
| `signal_interference` | `TWR-003` | `signal_interference` | 0.98 | `combined_ml_and_threshold` | `medium (P3)` | 24.2 | `disc=0, deg=369, aff=369` | 99.3 | active -> recovered -> resolved |
| `multi_tower_failure` | `TWR-001, TWR-002` | `tower_outage` | 0.95 | `heartbeat_outage` | `critical (P1)` | 67.3 | `disc=653, deg=0, aff=653` | 94.9 | active -> recovered -> resolved |

## 4. Overlapping Fault Case (`congestion` + `signal_interference` on `TWR-001`)

- **Primary Probable Cause:** `signal_interference` (heuristic strength `0.90`, `confirmation_status=probable_unconfirmed`)
- **Alternative Plausible Causes:** `[('congestion', 0.88)]`
- **Detection Method:** `combined_ml_and_threshold` | **Severity:** `high (P2)` | **Net Health:** `99.0`

*(Note: In evaluation summaries where one observation carries multiple injected labels, scenario-specific counts may exceed unique anomalous observations.)*

## 5. Incident Deduplication & Lifecycle Walkthrough (`TWR-007`, `cooldown_ticks = 2`)

| Tick | Incident ID | Status | Occurrences | Normal Streak | Probable Cause | Net Health |
|---|---|---|---:|---:|---|---:|
| `1` | `INC-0001` | `active` | `1` | `0` | `tower_outage` | `97.9` |
| `2` | `INC-0001` | `active` | `2` | `0` | `tower_outage` | `98.1` |
| `3` | `INC-0001` | `recovered` | `2` | `1` | `tower_outage` | `100.0` |
| `4` | `INC-0001` | `active` | `3` | `0` | `tower_outage` | `98.3` |
| `5` | `INC-0001` | `recovered` | `3` | `1` | `tower_outage` | `100.0` |
| `6` | — | `resolved (archived)` | — | — | — | `100.0` |
| `7` | — | `resolved (archived)` | — | — | — | `100.0` |

## 6. Limitations

- Root-cause rules are hand-crafted heuristic signatures tuned to observable KPI patterns; physical site verification is always required in real telecom NOCs.
- Combining ML detection with the deterministic high-impact threshold safety net is designed for operational safety, not to claim improved benchmark F1 (no unmeasured accuracy claim is made; Phase 3 benchmark results remain untouched).
- Network-wide health is a composite synthetic index and should not be compared directly to real carrier SLA figures.
