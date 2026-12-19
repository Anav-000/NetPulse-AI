# Phase 2 Validation Report — Synthetic Telecom Digital Twin

> Generated automatically by `backend/scripts/run_phase2_demo.py`. All figures are actual simulated outputs (no hardcoded or fabricated metrics). Latency, throughput, packet loss, RSRP, and customer impact values are synthetic model estimates.

## 1. Topology Summary (seed = 42)

- **Towers:** 30 across 5 metro zones
- **Undirected Edges:** 56 (symmetric, loop-free, single connected component)
- **Zone Distribution:** `core_cbd=6`, `tech_corridor=6`, `dense_residential=7`, `transit_ring=6`, `suburban_edge=5`
- **Node Degree:** min `2`, max `6`, avg `3.73`
- **Link Distance (Haversine):** min `0.675 km`, max `5.825 km`, avg `2.643 km`
- **Total Network Capacity:** `32,085` users

## 2. Normal Baseline Telemetry Envelope (20 ticks × 30 towers)

- **Utilization:** mean `46.1%`, min `21.0%`, max `73.3%`
- **Latency:** mean `21.78 ms`, min `14.55 ms`, max `30.67 ms`
- **Packet Loss:** mean `0.062%`, min `0.000%`, max `0.156%`
- **RSRP Signal Strength:** mean `-79.94 dBm`, min `-86.84 dBm`, max `-71.43 dBm`

## 3. All Six Failure Scenarios (Before / During / After, severity = 0.85, duration = 5 ticks)

| Scenario | Target(s) | Lead Tower Status (B → D → A) | Offered Load (B → D) | Lead Served / Unserved (B → D) | During Latency | During Loss | During RSRP | Net Unserved (D → A) |
|---|---|---|---|---|---|---|---|---|
| `congestion` | `TWR-001, TWR-002` | `operational` → `congested` → `operational` | 44.2% → 97.0% | 653 / 0 → 1431 / 0 | 104.12 ms | 3.83% | -79.54 dBm | 0 → 0 |
| `tower_outage` | `TWR-007` | `operational` → `outage` → `operational` | 36.0% → 38.7% | 411 / 0 → 0 / 442 | N/A (outage) | N/A (outage) | N/A (outage) | 442 → 0 |
| `traffic_spike` | `TWR-013` | `operational` → `congested` → `operational` | 40.2% → 94.6% | 420 / 0 → 989 / 0 | 94.57 ms | 3.64% | -83.59 dBm | 0 → 0 |
| `backhaul_degradation` | `TWR-020, TWR-021` | `operational` → `degraded` → `operational` | 52.9% → 53.7% | 432 / 0 → 438 / 0 | 207.64 ms | 8.93% | -83.27 dBm | 0 → 0 |
| `signal_interference` | `TWR-003` | `operational` → `degraded` → `operational` | 56.5% → 58.2% | 735 / 0 → 757 / 0 | 33.53 ms | 10.70% | -112.21 dBm | 0 → 0 |
| `multi_tower_failure` | `TWR-001, TWR-002` | `operational` → `outage` → `operational` | 44.2% → 49.0% | 653 / 0 → 0 / 724 | N/A (outage) | N/A (outage) | N/A (outage) | 1366 → 0 |

## 4. Persistent Recovery Allocation Interface Check

- Outage on `TWR-007` with manual 200-user offload allocation to adjacent `TWR-008` (no optimizer yet):
  - Before allocation: network unserved = `484` (`TWR-007` served = `0`)
  - Immediately after allocation (same tick `0`): network unserved = `284`, redistributed = `200`
  - Next tick (`tick 1`): allocation persisted (`1` active), redistributed = `200`, conservation holds (`14679 + 333 = 15012`)

## 5. 1,000-Tick Stress & Correlation Verification (seed = 2026)

- **Total Runtime:** `516.49 ms` (`0.516 ms/tick`)
- **Tower-Tick Samples Evaluated:** `30,000`
- **Capacity Violations (`served > max_capacity` or outage serving > 0):** `0`
- **Customer Conservation Violations (`served + unserved != native_offered`):** `0`
- **Correlation (normal + congestion, seed = 77):** `utilization` vs `latency_ms` `r = 0.754`, `utilization` vs `packet_loss_pct` `r = 0.717`
- **Correlation (1,000-tick mixed incl. orthogonal backhaul/RF faults):** `utilization` vs `latency_ms` `r = 0.300`, `utilization` vs `packet_loss_pct` `r = 0.189` (lower because backhaul/RF faults intentionally raise latency/loss at normal utilization)
