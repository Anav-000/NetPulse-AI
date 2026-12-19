# Recovery Benchmarking Report (Phase 5 — Self-Healing Engine)

> Generated automatically by `backend/scripts/run_phase5_benchmark.py`. All KPIs are computed via the digital twin's own synthetic telemetry equations under identical snapshots, constraints, and noise conditions. Results are reported honestly, including ties and cases without improvement.

## 1. Optimization Formulation & Policy

- **Solver:** `scipy.optimize.milp` (**HiGHS** direct integer MILP, `integrality=1`, no rounding drift).
- **Decision variables:** integer single-hop transfers `x_u[i,j,b]` (unserved restoration) and `x_p[i,j,b]` (proactive load balancing) across 3 utilization cost bands (`<65%`: `1.0`, `65–78%`: `5.0`, `78–85%`: `18.0`; `>85%` forbidden for incoming recovery).
- **Two-stage lexicographic objective:**
  1. **Stage 1:** Minimize total residual unserved demand `sum(s_u[i])` → `U*`.
  2. **Stage 2:** Enforce `sum(s_u[i]) <= U*`, minimize `sum(P_pro[i]*s_p[i]) + sum(c[i,j,b]*(x_u+x_p))` where `c[i,j,b] = w_b + 0.6*dist_km + health_penalty_j`.
- **Existing allocation policy:** `atomic_full_plan_replacement_on_native_demand` (zero double-counting; failed former receivers are safely rebalanced).
- **Greedy baseline:** Shares identical `RecoveryProblem`, constraints, adjacency edges, and safe headroom (`<=85%`).

## 2. Aggregate Summary (`12` Scenarios × `3` Seeds = `36` Evaluations)

- **Recovery-induced violations:** `0` (across both strategies)
- **Non-optimal / timed-out MILP runs:** `0` / `36`
- **Served-customer comparison:** Optimized ahead `0`, Greedy ahead `0`, Ties `36` (among ties: Optimized lower cost `30`, Greedy lower cost `0`, Exact ties `6`)
- **Solver runtime:** MILP avg `19.468 ms` (max `298.113 ms`) vs Greedy avg `0.32 ms`

## 3. Seed 42 Side-by-Side Scenario Results (Before → After)

| Scenario | Before Unserved | Before Health | Opt After Unserved | Greedy After Unserved | Opt Health | Greedy Health | Opt Cost | Greedy Cost | Opt ms | Outcome |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Single-tower outage | 385 | 98.27 | 0 | 0 | 99.33 | 99.33 | 815.9 | 1619.5 | 298.11 | Tie on served; optimized lower cost (-803.59) |
| Severe network congestion | 144 | 98.33 | 0 | 0 | 99.42 | 99.42 | 1043.9 | 1261.1 | 17.29 | Tie on served; optimized lower cost (-217.21) |
| Sudden traffic spike | 0 | 99.30 | 0 | 0 | 99.69 | 99.69 | 372.3 | 372.3 | 2.88 | Exact tie on served demand and transfer cost |
| Backhaul degradation | 0 | 97.33 | 0 | 0 | 97.33 | 97.33 | 1102.3 | 1168.5 | 3.58 | Tie on served; optimized lower cost (-66.14) |
| Signal interference | 0 | 99.31 | 0 | 0 | 99.31 | 99.31 | 399.2 | 518.3 | 9.46 | Tie on served; optimized lower cost (-119.12) |
| Multi-tower failure | 1385 | 94.86 | 0 | 0 | 98.67 | 98.62 | 4553.4 | 7638.3 | 17.16 | Tie on served; optimized lower cost (-3084.90) |
| Insufficient neighboring capacity | 205 | 97.75 | 198 | 198 | 98.20 | 98.20 | 677.4 | 677.4 | 26.37 | Exact tie on served demand and transfer cost |
| No eligible operational receivers (isolated source tower) | 618 | 96.30 | 198 | 198 | 97.42 | 97.42 | 1404.9 | 1404.9 | 3.00 | Exact tie on served demand and transfer cost |
| Healthy network (no recovery needed) | 0 | 100.00 | 0 | 0 | 100.00 | 100.00 | 0.0 | 0.0 | 0.81 | Exact tie on served demand and transfer cost |
| Shared receiver competition | 2559 | 89.27 | 1419 | 1419 | 92.38 | 92.23 | 9852.2 | 9883.5 | 13.53 | Tie on served; optimized lower cost (-31.32) |
| Previously applied recovery allocation | 235 | 98.69 | 0 | 0 | 99.33 | 99.33 | 815.9 | 1619.5 | 11.15 | Tie on served; optimized lower cost (-803.59) |
| Receiver failure following recovery | 773 | 96.54 | 0 | 0 | 98.67 | 98.65 | 3119.5 | 6478.6 | 20.10 | Tie on served; optimized lower cost (-3359.14) |

## 4. Shared-Capacity Contention Toy Example (Exhaustive Verification)

- **Setup:** `S1` (outage, demand `80`, neighbor `R_BIG` only), `S2` (outage, demand `120`, neighbors `R_BIG` & `R_ALT`), `R_BIG` (headroom `120`), `R_ALT` (headroom `80`).
- **Exhaustive optimum:** `200` restored (`0` unserved).
- **HiGHS MILP:** `200` restored (`0` unserved; status `optimal`).
- **Greedy baseline:** `120` restored (`80` unserved — sends `S2` to `R_BIG` first, stranding `S1`).

## 5. Honest Limitations

- Single-hop direct offload only; multi-hop cascading flow networks are intentionally excluded to bound latency and real-world handover complexity.
- A failed tower stays offline even when 100% of its users are restored; `tower_availability_pct` remains below 100% while `customer_service_availability_pct` rises.
- On easy single-tower outages or healthy networks, greedy and MILP frequently tie on served users (MILP differentiates mainly under shared-neighbor contention or multi-band load balancing cost).
