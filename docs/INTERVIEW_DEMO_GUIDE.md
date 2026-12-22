# NetPulse AI — Technical Interview Demonstration Guide

> Prepared for technical recruitment interviews (including **Bharti Airtel — Young Technical Leader, Digital**). NetPulse AI is an **independent, synthetic portfolio project** — never claim it is an official Airtel product or connects to live carrier networks.

---

## 1. 30-Second Elevator Pitch

> "I built **NetPulse AI**, a self-healing telecom network digital twin using Python, FastAPI, scikit-learn, SciPy HiGHS MILP, SQLite WAL, React, TypeScript, React Flow, and WebSockets. It simulates 30 interconnected cell towers with correlated diurnal telemetry and 6 failure scenarios. An Isolation Forest + heartbeat hybrid detects anomalies without data leakage, an explainable rule engine infers *probable* unconfirmed root causes with customer impact, and a two-stage integer optimizer computes capacity-constrained traffic offload plans—benchmarked honestly against a greedy baseline—before applying recovery atomically across live ticks."

---

## 2. Five-Minute Live Demo Script

1. **0:00–0:45 — Overview & Architecture (Healthy State):**
   - Point out the **`Simulated Digital Twin`** badge, **`Live`** WebSocket indicator, sticky sidebar, and **`Tick`** counter.
   - Show the 6 live KPI sparkline cards and the 30-tower topology directly below with custom SVG tower icons and 5 synthetic metro zone hulls. Optionally toggle **`Rings`** to show illustrative coverage rings (explicitly noting they are *not* RF propagation predictions) and filter by search/zone/status.
   - Mention the explicit separation of **Tower Availability** vs **Customer Service Availability**.
   - Click any tower (e.g. `TWR-001`) to show the `85%` safe-capacity utilization bar, exact customer accounting, recent-history sparklines, clickable neighbors, and synthetic RF/transport KPIs.

2. **0:45–1:45 — Inject Multi-Tower Failure:**
   - Select **Multi-Tower Failure** (`TWR-001, TWR-002`, severity `0.95–1.0`, duration `20` ticks) and click **Inject Scenario**.
   - Watch both towers flip red/offline, Network Health & Customer Availability drop, and Critical incidents rise live over WebSocket.
   - Click offline `TWR-001` to show unavailable KPIs rendered strictly as **`N/A`**, not misleading zeros.

3. **1:45–2:30 — Incident Intelligence (Root Cause & Impact):**
   - Open **Incidents**, point out the proportional **Active Severity Distribution** bar (`P1`–`P4`) and distinct `Active` / `Recovered` / `Resolved` badges, then click a Critical (`P1`) row.
   - Highlight the **`Probable — Unconfirmed`** badge, heuristic rule-match score bar, recorded milestone lifecycle timeline, structured KPI evidence (`obs`/`thr`), neighbor topology summary, customer impact split (`disconnected` vs `est. degraded`), and transparent severity score factor bars (`0–100`, where ML anomaly flags alone contribute `0` points).

4. **2:30–4:00 — Self-Healing Recovery (Primary Differentiator):**
   - Open **Self-Healing**. Follow the visual 4-step operator-safe stepper:
     1. Click **1. Pause Simulation** (explain *why*: prevents state drift between preview and apply!).
     2. Click **2. Generate Preview** (non-mutating, stamped with `run_id`, `state_version`, `plan_id`).
     3. Compare **Optimized (HiGHS MILP)** vs **Greedy Baseline** side by side — show **Unserved & Degraded** + **Modeled Cost & Peak Utilization** charts, emerald dotted **projected** transfer overlay vs cyan long-dash **applied** offload paths, transfer table with `85%` utilization bars, and modeled allocation cost (not financial savings!).
     4. Point out residual unserved demand if neighbors lack safe `<85%` headroom, and note offline towers stay offline (`tower_availability < 100%`) even when customers are restored (`customer_availability` rises!).
     5. Click **3. Apply Optimized** → show the emerald **`Applied — live state updated`** badge (no stale contradiction), visible 30-tower post-apply cyan overlay, and persisted SQLite audit row → **4. Resume Simulation**.

5. **4:00–5:00 — ML & Honest Benchmarking:**
   - Open **ML & Benchmarks**.
   - Show **Active-Tower-Only** vs **Hybrid (incl. Heartbeat)** metrics so interviewers see you deliberately refused to inflate ML F1 with trivial dead towers.
   - Point out **where the threshold baseline beats Isolation Forest** (higher PR-AUC `0.9764` vs `0.8778`, higher `signal_interference` recall, faster inference).
   - Walk through the inline **4-node shared-capacity contention SVG diagram** (`200/200` MILP vs `120/200` Greedy with `80` stranded) and toggle benchmark seeds (`Seed 42`, `Seed 77`, `Seed 123`, `All (36)`).
   - Note that ROC-AUC / PR-AUC are shown strictly as verified **scalar metrics only** (no fabricated curves).

---

## 3. Core Technical Talking Points

- **Business problem:** Telecom outages & congestion events directly threaten SLA compliance and customer churn. Reactive manual ticketing wastes MTTR; automated assurance needs **detection → diagnosis → impact → safe remediation**.
- **Isolation Forest:** Unsupervised ensemble of random isolation trees trained *strictly* on normal episodes (`seeds 101–106`). Anomalies isolate in shorter path lengths (`anomaly_score = -decision_function(X)`, higher = more anomalous).
- **Why two-stage lexicographic MILP beats single weighted sum:** Stage 1 mathematically guarantees **maximum feasible customer restoration** (`U*`). Stage 2 locks `sum(s_u) <= U*` and minimizes piecewise-linear congestion band cost + distance + receiver health penalty. Zero rounding drift because `integrality=1` (HiGHS integer MILP).
- **Customer conservation & capacity invariants:** `offered = native - outgoing + incoming`; `served <= max_capacity` (`0` on outage); `sum(served) + sum(unserved) == sum(native)`. Receivers capped at `floor(0.85 * max_capacity)` (preventing cascading overload). Pre-existing overloaded towers receive `0` incoming transfers without making the model infeasible.
- **WebSockets + backpressure:** Bounded `asyncio.Queue(maxsize=8)` per client drops oldest queued frame for slow consumers so the simulation loop never stalls.
- **Database persistence & idempotency:** SQLite WAL + `busy_timeout=5000` + `UNIQUE(idempotency_key)` & `UNIQUE(plan_id)` on `recovery_events`. Failed DB writes roll back live engine allocations cleanly.
- **Scalability path:** MVP is single-process (`--workers 1`, in-memory `SimulationEngine` + SQLite). Production telecom scale would decouple ingestion (Kafka/MQTT), time-series storage (ClickHouse/TimescaleDB), distributed state (Redis/Postgres), and regional optimization partitions.

---

## 4. Twenty Likely Technical Interview Questions & Concise Answers

1. **Why did you separate `offered_demand_users`, `served_users`, and `unserved_users`?**
   So demand surges can exceed physical tower capacity without ever violating the hard physical invariant `served_users <= max_capacity` (and `0` on outages).
2. **Why not represent outage latency as `0 ms`?**
   `0 ms` looks like perfect ultra-low latency to both humans and ML models. Outages represent missing active measurements, so they serialize as JSON `null`, render as `N/A`, and route to deterministic heartbeat detection.
3. **How did you prevent ML data leakage?**
   Three guards: (1) strict feature allowlist rejecting IDs/seeds/status/scenario metadata, (2) pairwise-disjoint episode seeds (`101–106` train, `201–203` val, `301–305` test — never row-splitting one episode), and (3) `StandardScaler` fit solely on normal training rows.
4. **Why report BOTH Hybrid and Active-Tower-Only ML metrics?**
   Outage rows are trivially caught by ICMP/heartbeat checks. Reporting only hybrid F1 (`0.9100`) would inflate apparent ML quality; active-only F1 (`0.8687`) measures the Isolation Forest strictly where ML adds value.
5. **Where did your static threshold baseline beat Isolation Forest?**
   On active-tower PR-AUC (`0.9764` vs `0.8778`), `signal_interference` recall (`1.0000` vs `0.8919`), slight overall recall (`0.9645` vs `0.9603`), and speed (`0.831 ms` vs `14.103 ms` per 1k rows).
6. **Why did you choose `raw_throughput_mbps` over normalized `throughput_ratio`?**
   I ran a validation-only ablation before touching the test set: raw throughput scored higher validation F1 (`0.8975` vs `0.8853`) and lower FPR (`0.0030` vs `0.0041`).
7. **How is your anomaly threshold selected?**
   Strictly on validation active-tower rows, maximizing F1 subject to `FPR <= 3.0%` (`0.054352`). The held-out test set stayed untouched until evaluation.
8. **Why do you label root causes `"probable_unconfirmed"`?**
   Telemetry alone shows symptoms (e.g., lost heartbeat could be power loss, fiber cut, or BBU crash). Labeling heuristic inference as "confirmed" would mislead NOC operators.
9. **Is `evidence_strength` a calibrated probability?**
   No — it is a bounded `0.0–1.0` heuristic rule-match score. It must not be read as a Bayesian posterior or statistical confidence.
10. **Why shouldn't an ML flag alone trigger Critical (`P1`) severity?**
    Low-impact statistical outliers on small towers shouldn't page on-call teams like multi-tower outages. Severity scores operational impact (unserved demand, affected share, degradation, persistence, blast radius, cascading risk); ML flags contribute `0` points.
11. **Why use `scipy.optimize.milp` (HiGHS) instead of continuous LP + rounding?**
    Customer counts must be exact non-negative integers. Direct MILP (`integrality=1`) eliminates rounding drift, feasibility-repair edge cases, and optimality ambiguity while averaging `< 20 ms` for 30 towers.
12. **What prevents cascading overload during self-healing?**
    Every eligible receiver has a hard safe incoming cap of `floor(0.85 * max_capacity)`. Pre-existing overloaded towers (`>85%`) get `0` incoming headroom.
13. **Why did greedy tie MILP on served users across many 30-tower benchmarks?**
    On single-tower outages with generous neighbor headroom, greedy also achieves 100% restoration. MILP differentiates by slashing allocation/congestion cost (`30/36` ties had strictly lower MILP cost) and restoring strictly more customers under tight shared-neighbor contention (e.g., `200` vs `120` in the 4-node fixture and `1,496` vs `1,441` in the live peak multi-tower test).
14. **Why pause before applying a recovery plan?**
    Continuous ticks advance `state_version`. Requiring an exact `run_id` + `state_version` match guarantees the operator applies the exact transfers they reviewed, rejecting stale plans with HTTP `409`.
15. **How do you prevent duplicate recovery execution?**
    Clients pass an `idempotency_key` backed by `UNIQUE(idempotency_key)` and `UNIQUE(plan_id)` constraints in SQLite. Identical replays return `200 OK` (`idempotent_replay: true`); conflicting reuse returns `409`.
16. **What happens if SQLite fails mid-apply?**
    `SimulationRuntime` snapshots previous allocations before mutation, catches persistence failures, rolls back live engine allocations, removes the in-memory key, and returns `500 persistence_failed`.
17. **What happens to previously applied transfers on the next simulation tick?**
    They persist as active allocations against native demand. If a receiving tower later fails, `revalidate_or_rebalance()` detects it and atomically computes a fresh valid replacement plan.
18. **Why use only one Uvicorn worker?**
    The MVP keeps an authoritative in-memory `SimulationEngine` protected by an `asyncio.Lock`. Multiple workers would split simulation state unless moved to an external coordinator (Redis/Kafka/Postgres).
19. **How would you handle 100,000 real towers instead of 30?**
    Partition optimization geographically into overlapping clusters/subgraphs (regional decomposition), swap SQLite for TimescaleDB/ClickHouse + Postgres, stream KPIs via Kafka/Flink, and warm-start distributed HiGHS/OR-Tools solvers.
20. **What are the biggest honest limitations of this project?**
    Synthetic telemetry (no real carrier RF noise/drift), heuristic RCA, single-hop offload only, single-process state, and no authentication/RBAC for multi-user deployment.
