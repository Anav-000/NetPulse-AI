# NetPulse AI — System Architecture

## 1. High-Level Architecture

```mermaid
flowchart LR
    subgraph Frontend["Frontend (React 19 + TS + Vite 8)"]
        UI["NOC Dashboard UI\n(Tailwind v4, Lucide)"]
        RF["Interactive Topology\n(@xyflow/react)"]
        CH["Live & Eval Charts\n(Recharts)"]
        ZS["Zustand Store\n(Live Telemetry & WS State)"]
        TQ["TanStack Query\n(REST Fetch & Mutations)"]
    end

    subgraph Backend["Backend (FastAPI + Python)"]
        API["REST API Layer\n(/api/*)"]
        WS["WebSocket Hub\n(/ws/telemetry)"]
        SIM["Simulation Engine\n(Digital Twin + Scenarios)"]
        ML["ML Anomaly Detector\n(IsolationForest + Baseline)"]
        RCA["Root Cause Engine\n(Rule-Based Evidence)"]
        IMP["Customer Impact Analyzer"]
        OPT["Self-Healing Optimizer\n(HiGHS LP vs Greedy)"]
        DB[("SQLite + WAL\n(SQLAlchemy ORM)")]
    end

    TQ <-->|"HTTP JSON"| API
    ZS <-->|"WS Push"| WS
    SIM -->|"Tick Snapshot"| WS
    SIM --> ML --> RCA --> IMP
    SIM --> OPT
    API --> SIM
    API --> ML
    API --> OPT
    API <--> DB
    SIM -->|"Sampled Persistence"| DB
    UI --> RF
    UI --> CH
    UI --> ZS
    UI --> TQ
```

### Architectural Principles

- **Single Source of Truth & State Versioning**: `SimulationRuntime` owns the authoritative in-memory twin state (protected by an `asyncio.Lock`) and increments a monotonic `state_version` on every tick, scenario change, reset, or applied recovery.
- **Full UUID4 Run Isolation**: Every server boot assigns a unique `run-{seed}-{counter}-{uuid4}` run ID so restarts never collide in SQLite.
- **Configurable Historical Retention**: `TELEMETRY_RETENTION_TICKS` (default `200`) bounds per-run telemetry growth; `MAX_RETAINED_RUNS` (default `0` = retain all history safely) optionally prunes oldest non-current runs.
- **Pure Read-Only Preview & Atomic Idempotent Apply**: Optimization and recovery preview operate exclusively on deep-copied snapshots (`NetworkSnapshot`), tagging every preview with `based_on_state_version` and a `plan_id`. Applying a plan checks `state_version` inside the lock, rejects or safely recomputes stale plans, executes atomically, and guards against duplicate execution.
- **Persistent Recovery Allocations**: Applied traffic reallocations are stored as active offset/allocation state in the digital twin and persist across subsequent simulation ticks until explicitly modified or reset.
- **Incident Deduplication & Lifecycle**: Repeated anomalous telemetry for the same tower/condition updates the existing active incident (refreshing severity, peak metrics, `last_seen_at`, and `occurrence_count`) instead of creating duplicate incident records. Incidents transition cleanly through `active` → `recovered` → `resolved`.
- **No Label Leakage**: Latent scenario injection fields (`injected_fault`, `backhaul_fault_factor`, `interference_factor`) are strictly internal to the simulator and are **never** passed to `IsolationForest`, the threshold baseline, or the root-cause classifier.
- **Honest Synthetic Framing**: All latency, throughput, packet loss, and customer impact values are synthetic model estimates, and recovery comparisons report actual measured outcomes including ties or cases where optimization offers no gain over greedy.

---

## 2. Repository Structure

```text
NetPulse-AI/
├── AGENTS.md
├── .gitignore
├── docker-compose.yml
├── README.md
├── docs/
│   ├── PROJECT_SPEC.md
│   ├── ARCHITECTURE.md
│   ├── IMPLEMENTATION_PLAN.md
│   ├── API.md
│   ├── ML_EVALUATION.md
│   ├── RECOVERY_BENCHMARK.md
│   ├── INTERVIEW_DEMO_GUIDE.md
│   └── LIMITATIONS_AND_ROADMAP.md
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── .env.example
│   ├── artifacts/                   # Trained ML model + JSON eval report (gitignored or reproducible)
│   ├── app/
│   │   ├── main.py                  # FastAPI lifespan, CORS, router registration
│   │   ├── config.py                # Pydantic BaseSettings / env config
│   │   ├── schemas/                 # Pydantic v2 request/response DTOs
│   │   ├── db/
│   │   │   ├── database.py          # SQLite engine (WAL), SessionLocal, init_db
│   │   │   └── models.py            # SQLAlchemy ORM tables
│   │   ├── simulation/
│   │   │   ├── topology.py          # Deterministic 30-tower graph builder
│   │   │   ├── telemetry.py         # Correlated synthetic KPI equations
│   │   │   ├── scenarios.py         # 6 failure scenario injectors
│   │   │   └── engine.py            # Stateful digital twin + snapshot cloning
│   │   ├── ml/
│   │   │   ├── dataset.py           # Independent-seed train/val/test generator
│   │   │   ├── detector.py          # IsolationForest wrapper + threshold baseline
│   │   │   └── evaluate.py          # Metrics, confusion matrix, per-scenario recall
│   │   ├── intelligence/
│   │   │   ├── root_cause.py        # Explainable rule-based probable cause engine
│   │   │   └── impact.py            # Customer impact, severity, priority, health
│   │   ├── optimization/
│   │   │   ├── models.py            # Transfer, RecoveryPlan, BenchmarkResult dataclasses
│   │   │   ├── solver.py            # SciPy HiGHS LP piecewise-linear optimizer + repair
│   │   │   ├── greedy.py            # Simple greedy capacity baseline
│   │   │   └── benchmark.py         # Side-by-side before/after + multi-scenario runner
│   │   ├── services/
│   │   │   ├── runtime.py           # Async tick loop, lock, DB persistence throttling
│   │   │   └── ws_manager.py        # WebSocket connection lifecycle & fan-out
│   │   └── api/
│   │       ├── routes_network.py    # /api/network/*, /api/towers/*
│   │       ├── routes_simulation.py # /api/simulation/*, /api/scenarios/*
│   │       ├── routes_incidents.py  # /api/incidents/*
│   │       ├── routes_ml.py         # /api/ml/*
│   │       ├── routes_recovery.py   # /api/recovery/*
│   │       └── routes_ws.py         # /ws/telemetry
│   └── tests/
│       ├── test_simulation.py
│       ├── test_scenarios.py
│       ├── test_ml.py
│       ├── test_intelligence.py
│       ├── test_optimization.py
│       └── test_api_ws.py
└── frontend/
    ├── Dockerfile
    ├── nginx.conf                   # Production SPA + /api & /ws reverse proxy
    ├── package.json
    ├── vite.config.ts               # Dev proxy (/api, /ws) + Vitest config
    ├── index.html
    └── src/
        ├── main.tsx
        ├── index.css                # Tailwind v4 + dark NOC design tokens
        ├── types/                   # TypeScript interfaces matching Pydantic DTOs
        ├── api/                     # Typed REST client + React Query hooks
        ├── store/                   # Zustand store (live snapshot, WS status, selected tower, UI tab)
        ├── hooks/                   # useTelemetrySocket (auto-reconnect backoff)
        ├── components/
        │   ├── layout/              # AppShell, TopBar, Sidebar/TabNav, StatusBanner
        │   ├── topology/            # NetworkTopologyGraph (@xyflow/react), TowerNode, Edge legends
        │   ├── towers/              # TowerDetailPanel, MiniSparkline
        │   ├── charts/              # LiveTelemetryCharts, HealthGauge, ComparisonBarChart
        │   ├── incidents/           # IncidentTable, RootCauseEvidenceCard, CustomerImpactCard
        │   ├── recovery/            # RecoveryPreviewModal/Panel, TransferTable, StrategyCompare
        │   ├── ml/                  # MlMetricsCard, ConfusionMatrix, ScenarioRecallTable
        │   └── common/              # KpiCard, Badge, LoadingState, EmptyState, ErrorState
        ├── pages/
        │   ├── OverviewPage.tsx
        │   ├── IncidentsPage.tsx
        │   ├── SelfHealingPage.tsx
        │   └── MlBenchmarksPage.tsx
        └── test/                    # Vitest + React Testing Library tests
```

---

## 3. Core Algorithms & Technical Design

### 3.1 ML Anomaly Detection (`backend/app/ml/`)

- **Observable Feature Vector (per tower, zero latent labels)**:
  1. `utilization` (`connected_users / max_capacity`)
  2. `latency_ms`
  3. `packet_loss_pct`
  4. `signal_strength_dbm`
  5. `throughput_mbps`
  6. `throughput_per_user_mbps` (`throughput_mbps / max(1, connected_users)`)
  7. `neighbor_avg_latency_delta` (`latency_ms - mean(active_neighbor_latency_ms)`)
- **Outage Handling (Anti-Inflation Design)**:
  - Complete tower outages have zero active radio traffic and missing latency. In production NOCs, outages are immediately caught by heartbeat/ICMP checks (deterministic `status == outage` check), whereas ML shines on subtle/multivariate degradations (congestion buildup, backhaul jitter, RF interference, sudden spikes).
  - Therefore, evaluation reports **both**:
    1. **End-to-End Pipeline Metrics** (heartbeat outage detector + Isolation Forest vs threshold baseline across all 6 scenarios).
    2. **ML-Only Active-Tower Metrics** (Isolation Forest vs threshold baseline strictly on non-outage anomalies so F1 is never artificially inflated by trivial dead-tower rows).
- **Leakage-Free Episode Split**:
  - **Train**: Seeds `101..106`, pure normal operation (`~10,000` tower-tick rows). `StandardScaler` and `IsolationForest(n_estimators=200, contamination=0.02, random_state=42)` fit **only** on train.
  - **Validation**: Seeds `201..203`, normal + all 6 scenarios (`~3,600` rows). Used solely to select anomaly decision threshold (maximizing F1 on validation active-tower rows).
  - **Test (Reported)**: Seeds `301..305`, normal + all 6 scenarios (`~6,000` rows). Never touched during fitting or threshold selection.
- **Threshold Baseline**:
  - Flags tower anomalous if `status == "outage"` OR `utilization >= 0.85` OR `latency_ms >= 80` OR `packet_loss_pct >= 2.5` OR `signal_strength_dbm <= -96`.

### 3.2 Explainable Root Cause Classifier (`backend/app/intelligence/root_cause.py`)

Evaluates observable KPIs + neighbor topology statistics in priority order and computes weighted evidence scores:

| Probable Cause | Primary Evidence Signatures | Topology Signal |
|---|---|---|
| `tower_outage` | `status == outage`, `connected_users_demand > 0`, `throughput_mbps == 0`, heartbeat absent | Adjacent operational towers may show rising utilization |
| `congestion` | High `utilization` (`>= 0.85`), elevated `latency_ms` tracking queueing curve, rising `packet_loss_pct`, normal/good `rsrp` (`> -92 dBm`) | Neighbors also moderately loaded (regional demand) or stable |
| `backhaul_degradation` | Normal/moderate `utilization` (`< 0.82`), disproportionate `latency_ms` (`>= 85 ms`) + `packet_loss_pct` (`>= 2.0%`), normal `rsrp` | Multiple neighbors sharing high latency strengthens regional-link evidence |
| `signal_interference` | Normal/moderate `utilization`, sharply degraded `rsrp` (`<= -95 dBm`), elevated `packet_loss_pct`, degraded `throughput_per_user_mbps` | Usually localized to affected sector(s) |
| `unknown_anomaly` | Flagged by ML detector, no single rule meets minimum evidence score | Reported honestly with raw KPI deviations |

Every diagnosis payload includes:
- `confirmation_status: "probable_unconfirmed"`
- `evidence: [{ metric, observed, threshold, contribution, message }]`
- `topology_summary: string`
- `caveat: "Synthetically inferred from observable KPIs; physical field verification required to confirm root cause."`

### 3.3 Self-Healing Optimization Engine (`backend/app/optimization/`)

#### Demand & Capacity Model Separation

Every tower tracks three distinct customer counts:
- `offered_demand_users`: total demand arriving at tower $i$ (may exceed `max_capacity` during surges or spikes).
- `served_users`: actual active users carried (`0 <= served_users <= max_capacity`; `0` on `outage` towers).
- `unserved_users`: `max(0, offered_demand_users - served_users)`.

Applied recovery transfers persist as explicit active reallocation entries on the digital twin across subsequent ticks until explicitly modified or reset.

#### Problem Statement

Given immutable snapshot $S$ (stamped with `state_version`) containing towers $V$ and permitted directed handover edges $E = \{(i, j) : j \in \text{neighbors}(i)\}$:

- **Source set $I \subseteq V$**:
  - Outage tower $i$: offload demand $d_i = \text{offered\_demand\_users}_i$ (100% evacuation).
  - Overloaded tower $i$ (`offered_demand_users > floor(u_target * C_i)`, default `u_target = 0.80`): offload demand $d_i = \max(0, \text{offered\_demand\_users}_i - \lfloor u_{\text{target}} \cdot C_i \rfloor)$.
- **Receiver set $J \subseteq V$**:
  - Operational towers only (`status != "outage"`), **excluding** overloaded/critical towers (`served_users < floor(u_safe_max * C_j)`, default `u_safe_max = 0.85`).
  - Hard safe headroom per receiver: $H_j = \max(0, \lfloor u_{\text{safe\_max}} \cdot C_j \rfloor - \text{served\_users}_j)$.
  - Split $H_j$ into 3 piecewise-linear utilization bands for load balancing:
    - Band 1 (`0% → 65%`): low cost $w_1 = 1.0$
    - Band 2 (`65% → 78%`): medium cost $w_2 = 4.0$
    - Band 3 (`78% → 85%`): high cost $w_3 = 12.0$

#### Solver Selection: Direct Integer MILP (`scipy.optimize.milp` + HiGHS)

Phase 5 will evaluate **`scipy.optimize.milp` (HiGHS)** with direct integer decision variables ($x_{ij,b} \in \mathbb{Z}_{\ge 0}$, $s_i \in \mathbb{Z}_{\ge 0}$) against continuous `linprog` + rounding fallback:
- **Preferred approach**: Direct integer MILP using `scipy.optimize.milp` (`integrality=1`), eliminating rounding drift and feasibility-repair edge cases while guaranteeing exact integer optimality within a tight time limit (e.g., `time_limit=1.0 s`, expected `< 30 ms` for a 30-tower graph).
- **Fallback criterion**: Only fall back to continuous `linprog` + largest-remainder feasible repair if measured MILP solve latency or numerical behavior is unacceptable in Phase 5 benchmarks. The final measured choice and rationale will be documented in `docs/RECOVERY_BENCHMARK.md`.

Variables:
- $x_{ij,b} \in \mathbb{Z}_{\ge 0}$: integer users moved from source $i$ to adjacent receiver $j$ landing in band $b \in \{1, 2, 3\}$.
- $s_i \in \mathbb{Z}_{\ge 0}$: integer unserved (shed) demand at source $i$.

Objective (minimize):
$$\sum_{i \in I} M \cdot s_i + \sum_{(i,j) \in E} \sum_{b=1}^{3} \left(w_b + \alpha \cdot \text{dist}_{ij} + \beta \cdot \text{health\_penalty}_j\right) x_{ij,b}$$
with unserved penalty $M = 10{,}000 \gg$ any routing cost, ensuring maximum customer preservation before balancing cost.

Constraints:
1. **Flow conservation**: $\sum_{j:(i,j)\in E} \sum_b x_{ij,b} + s_i = d_i \quad \forall i \in I$
2. **Band capacity**: $\sum_{i:(i,j)\in E} x_{ij,b} \le H_{j,b} \quad \forall j \in J, b \in \{1,2,3\}$
3. **Hard non-negativity & integrality**: $x_{ij,b}, s_i \in \mathbb{Z}_{\ge 0}$
4. **Topological & operational legality**: Variables only created for permitted edges $(i, j) \in E$ where $j \in J$.

Post-solve invariants asserted on every plan:
1. No receiver exceeds `floor(u_safe_max * C_j)` (never exceeds `C_j`).
2. No transfer targets an `outage` tower or non-adjacent tower.
3. $\sum_{i,j} x_{ij} + \sum_i s_i = \sum_i d_i$ (exact integer conservation).
4. Original `NetworkSnapshot` untouched (deep equality / hash check).

#### Greedy Baseline (`greedy.py`)

Uses the **exact same** initial snapshot, operational constraints, adjacency rules, and safe capacity limits $H_j$ as the MILP optimizer. For each source $i$ (sorted by outage first, then highest demand), iterate adjacent eligible receivers $j$ sorted by descending residual capacity $H_j$, assigning $\min(\text{remaining}, H_j)$ greedily without global balancing or distance/health weighting.

*Honest benchmarking note*: We do **not** assume the optimizer always outperforms greedy. In single-tower failures with ample spare capacity, both strategies may serve 100% of users (tie on served count) while differing on load balance/latency — or tying across metrics. All comparisons report actual measured results including ties and non-improvements.

#### State-Versioned Preview & Atomic Idempotent Apply

- `POST /api/recovery/preview` returns `plan_id`, `based_on_state_version`, `optimized_plan`, `greedy_plan`, and before/after deltas without mutating state.
- `POST /api/recovery/apply` accepts `{ plan_id, strategy, based_on_state_version, idempotency_key, recompute_if_stale }`:
  - Acquires `asyncio.Lock` for atomic state transition.
  - Rejects duplicate `idempotency_key` / already-applied `plan_id` (`409 Conflict` or returns stored receipt).
  - If `current_state_version != based_on_state_version`: returns `409 Conflict` (stale plan) unless `recompute_if_stale: true`, in which case it safely recomputes against current state before applying.

---

## 4. Database Schema (SQLite + WAL)

| Table | Purpose | Key Columns |
|---|---|---|
| `towers` | Static & latest snapshot metadata | `tower_id` (PK), `name`, `zone`, `lat`, `lon`, `x`, `y`, `max_capacity`, `neighbors_json`, `status`, `updated_at` |
| `telemetry_samples` | Historical time-series metrics (sampled every tick, pruned rolling window) | `id` (PK), `run_id`, `tick`, `state_version`, `timestamp`, `tower_id` (FK), `offered_demand_users`, `served_users`, `unserved_users`, `utilization`, `latency_ms`, `packet_loss_pct`, `signal_strength_dbm`, `throughput_mbps`, `status`, `is_anomaly`, `anomaly_score` |
| `incidents` | Deduplicated active & resolved incidents with lifecycle & RCA | `id` (PK), `incident_key` (unique per active tower+cause), `tower_id`, `scenario_type`, `status` (`active`/`recovered`/`resolved`), `probable_cause`, `confirmation_status`, `confidence`, `evidence_json`, `affected_customers`, `disconnected_customers`, `severity`, `priority`, `occurrence_count`, `first_seen_at`, `last_seen_at`, `resolved_at` |
| `recovery_events` | Audit trail of applied recoveries & benchmark deltas (idempotent) | `id` (PK), `plan_id`, `idempotency_key` (UNIQUE), `based_on_state_version`, `applied_state_version`, `timestamp`, `tick`, `strategy` (`optimized`/`greedy`), `reallocated_users`, `unserved_users`, `before_metrics_json`, `after_metrics_json`, `transfers_json`, `infeasible_sources_json` |
| `ml_evaluations` | Persisted reproducible ML evaluation runs | `id` (PK), `created_at`, `train_seeds`, `val_seeds`, `test_seeds`, `model_params_json`, `report_json` |
| `simulation_runs` | Simulation session metadata | `id` (PK), `seed`, `started_at`, `tick_count`, `active_scenarios_json` |

Retention policy: keep latest `200` ticks per tower in SQLite (~6,000 rows max) to keep the database compact and queries instantaneous during live demos.

---

## 5. REST API & WebSocket Contracts

### 5.1 REST Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | Service status, DB connectivity, simulation state, ML model loaded flag |
| `GET` | `/api/network/summary` | KPIs (availability, health score, served/unserved/affected users, tower status counts, active incidents) |
| `GET` | `/api/network/topology` | Nodes (30 towers + latest telemetry + anomaly flag) & edges (adjacency + distance) |
| `GET` | `/api/towers` | List all towers with latest metrics & optional `?zone=` / `?status=` filters |
| `GET` | `/api/towers/{tower_id}` | Full tower detail, neighbor status, anomaly score, probable cause, latest history |
| `GET` | `/api/towers/{tower_id}/history` | Time-series telemetry (`?limit=60`) |
| `GET` | `/api/telemetry/history` | Network-wide aggregate time series (`?limit=60`) |
| `GET` | `/api/incidents` | List incidents (`?status=active|all`, `?severity=`) |
| `GET` | `/api/incidents/{incident_id}` | Detailed incident, root cause evidence, topology context, customer impact |
| `GET` | `/api/scenarios` | Catalog of the 6 reproducible failure scenarios + default targets |
| `POST` | `/api/simulation/control` | Action: `start`, `pause`, `step`, `reset`, or update `seed` / `tick_interval_ms` |
| `POST` | `/api/simulation/scenario` | Inject scenario (`scenario_type`, optional `target_tower_ids`, optional `intensity`) |
| `POST` | `/api/simulation/scenario/clear` | Clear active scenarios without full seed reset |
| `GET` | `/api/ml/evaluation` | Latest persisted Isolation Forest vs threshold baseline report (metrics, confusion matrices, per-scenario recall, feature list, split seeds) |
| `POST` | `/api/ml/evaluate` | Re-run reproducible training & evaluation pipeline with configurable seeds |
| `POST` | `/api/recovery/preview` | **Non-mutating** preview returning `optimized` + `greedy` plans, transfers, unserved demand, infeasible sources, before/after comparison |
| `POST` | `/api/recovery/apply` | Atomically apply `optimized` or `greedy` plan to live simulation state; returns applied delta & logs `recovery_events` |
| `GET` | `/api/recovery/history` | Past recovery events |
| `GET` | `/api/recovery/benchmark` | Run deterministic multi-scenario benchmark (all 6 scenarios × optimized vs greedy) on cloned snapshots — zero live mutation |
| `GET` | `/api/recovery/benchmark/report` | Read-only generated 12-scenario × 3-seed recovery benchmark JSON & 4-node exhaustive check |

### 5.2 WebSocket Endpoint: `WS /ws/telemetry`

Server pushes JSON frames on each tick and immediately after scenario injection, recovery apply, or reset:

```json
{
  "type": "telemetry_update",
  "tick": 42,
  "timestamp": "2026-12-19T15:10:00Z",
  "is_running": true,
  "seed": 42,
  "active_scenarios": [],
  "summary": {
    "total_towers": 30,
    "operational_towers": 28,
    "degraded_towers": 1,
    "congested_towers": 0,
    "outage_towers": 1,
    "total_demand_users": 21450,
    "served_users": 20610,
    "disconnected_users": 840,
    "degraded_users": 1120,
    "affected_users": 1960,
    "network_availability_pct": 96.08,
    "tower_availability_pct": 96.67,
    "avg_latency_ms": 34.8,
    "p95_latency_ms": 91.2,
    "avg_packet_loss_pct": 0.41,
    "network_health_score": 84.3,
    "active_incidents": 2
  },
  "towers": [ /* 30 compact tower telemetry snapshots */ ],
  "incidents": [ /* active incident summaries */ ]
}
```

Client reconnect policy: exponential backoff (`1s → 2s → 4s → 8s`, capped at `15s`), explicit connection pill (`Live` / `Reconnecting` / `Offline`), graceful REST fallback if WS drops.

---

## 6. Frontend Visual Design System

- **Theme**: Enterprise dark Network Operations Centre (NOC) — high contrast, crisp hairlines, restrained decorative chrome, **no Airtel logo/wordmark/impersonation**.
- **Color Palette**:
  - Background canvas: `#090D14`
  - Panel surface: `#0F1623`
  - Elevated surface: `#151E2E`
  - Subtle border: `#223047`
  - Primary text: `#F1F5F9` / Secondary: `#94A3B8` / Muted: `#64748B`
  - Primary brand accent (restrained telecom crimson): `#DC2626` (hover `#B91C1C`, soft tint `rgba(220,38,38,0.12)`)
  - Status semantics: Healthy `#10B981`, Degraded `#F59E0B`, Congested `#F97316`, Outage/Critical `#EF4444`, Info/Transfer `#38BDF8`
- **Typography**: Inter/system sans for UI labels; monospace (`tabular-nums`) for KPIs, latencies, IDs, utilization percentages, and matrix values.
- **Navigation Structure**: Persistent top bar (app wordmark `NetPulse AI`, simulation badge `SIMULATED DIGITAL TWIN`, WS status pill, Play/Pause/Step/Reset controls) + clean left rail / responsive tabs:
  1. **Overview** — KPI strip, interactive 30-tower React Flow topology (colored by status, animated dashed transfer edges during preview), click-to-inspect tower drawer, scenario trigger bar, live time-series Recharts panel.
  2. **Incidents** — Active/resolved filterable table, explainable root-cause evidence panel with explicit `"Probable (Unconfirmed)"` badge, customer impact breakdown.
  3. **Self-Healing** — Trigger preview (non-mutating), compare **Optimized (HiGHS LP)** vs **Greedy Baseline** metrics & bar charts, transfer allocation table, infeasible source alerts, one-click `Apply Optimized` / `Apply Greedy`, recovery audit log.
  4. **ML & Benchmarks** — Isolation Forest vs Threshold metrics table, side-by-side confusion matrices, per-scenario recall chart, split-seed provenance, and multi-scenario recovery benchmark table.
