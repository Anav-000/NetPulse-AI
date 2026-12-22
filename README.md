# NetPulse AI — Self-Healing Telecom Network Digital Twin

> **Disclaimer:** NetPulse AI is an **independent, 100% synthetic portfolio project** built for technical interview demonstration (targeted at **Bharti Airtel's Young Technical Leader – Digital** program). It is **not** an official Airtel product, uses **no** Airtel logos or trademarks, and does **not** connect to any real carrier infrastructure. All tower coordinates, telemetry streams, latencies, packet losses, throughput, customer counts, and impact indices are **synthetic model estimates**.

---

## Overview

Modern telecom networks serve millions of concurrent users across densely interconnected cell sites. Hardware outages, traffic surges, backhaul degradation, and RF interference cause immediate SLA degradation if operators rely solely on manual alerting and reactive ticketing.

**NetPulse AI** implements a closed-loop **network assurance digital twin**:

```text
Digital Twin (30 Towers) → Live Telemetry (WS) → ML Anomaly Detection (Isolation Forest + Heartbeat)
    → Incident Intelligence (Probable Root Cause + Customer Impact)
        → Self-Healing Optimizer (HiGHS Integer MILP vs Greedy) → Enterprise NOC Dashboard
```

---

## Key Features

- **30-Tower Synthetic Digital Twin:** Deterministic seeded topology across 5 metro zones (`Core CBD`, `Tech Corridor`, `Dense Residential`, `Transit Ring`, `Suburban Edge`), Haversine distances (`56` symmetric edges), diurnal traffic curves, and AR(1) temporally correlated KPIs.
- **Real-Time WebSocket Streaming:** Asynchronous FastAPI loop with bounded per-client queues, slow-client frame coalescing, auto-reconnect backoff, and explicit `null` → `N/A` rendering for unavailable outage metrics.
- **6 Reproducible Failure Scenarios:** `congestion`, `tower_outage`, `traffic_spike`, `backhaul_degradation`, `signal_interference`, and `multi_tower_failure` with overlap precedence and RNG stream isolation.
- **Leakage-Free Hybrid Anomaly Detection:** `StandardScaler` + `IsolationForest` trained strictly on normal episodes (`seeds 101–106`), calibrated on validation (`201–203`), and evaluated once on held-out test episodes (`301–305`) alongside a transparent threshold baseline. Separate deterministic heartbeat checks handle dead towers without inflating ML F1.
- **Explainable Incident Intelligence:** Rule-based probable root cause classification (`tower_outage`, `congestion`, `backhaul_degradation`, `signal_interference`, `unknown_anomaly`) always labeled `probable_unconfirmed`, bounded synthetic customer impact, explainable `0–100` severity/priority (`P1`–`P4`), and deduplicated `active` → `recovered` → `resolved` lifecycle management.
- **Capacity-Constrained Self-Healing Engine:** Two-stage lexicographic integer MILP via `scipy.optimize.milp` (HiGHS) maximizing customer restoration first, then minimizing 3-band piecewise-linear congestion/distance/health cost — compared fairly against a greedy baseline on identical snapshots, constraints, and `85%` safe headroom caps.
- **Operator-Safe Recovery & SQLite Persistence:** Pause → Preview → Review → Atomic Idempotent Apply → Resume workflow with full UUID4 boot run IDs, `state_version` stale-plan `409` rejection, `UNIQUE` DB idempotency keys, rollback on DB failure, and WAL-mode SQLite persistence across restarts.
- **Enterprise Dark NOC Dashboard (Phase 9 Redesigned):** 4 lazy-loaded code-split pages (`Overview`, `Incidents`, `Self-Healing`, `ML & Benchmarks`) built with React 19, TypeScript 6, Tailwind CSS v4, `@xyflow/react`, Recharts, Zustand, and TanStack Query — featuring dark-navy surfaces (`#080D16` / `#101827`), restrained crimson accents (`#E52632`), custom SVG lattice-mast tower nodes, 5 synthetic metro zone hulls, toggleable illustrative coverage rings, live KPI sparklines, honest milestone incident timelines, a 4-step recovery stepper, percentage-annotated confusion matrices, an inline 4-node contention SVG diagram, and reduced-motion/keyboard accessibility.

---

## Architecture

```mermaid
flowchart LR
    subgraph Client["Frontend (React 19 + TS + Vite 8 / Nginx)"]
        UI["4 Lazy NOC Views\n(Overview / Incidents / Self-Healing / ML)"]
        RF["Interactive Topology\n(@xyflow/react)"]
        CH["Live & Eval Charts\n(Recharts)"]
        ZS["Zustand Live Store\n+ TanStack Query"]
    end

    subgraph Backend["Backend (FastAPI Single-Process Runtime)"]
        API["REST API (/api/*)"]
        WS["WebSocket Hub (/ws/telemetry)"]
        SIM["Digital Twin Engine\n(30 Towers + 6 Scenarios)"]
        ML["Hybrid Detector\n(Heartbeat + Isolation Forest)"]
        INT["Root Cause, Impact\n& Incident Lifecycle"]
        OPT["HiGHS MILP vs Greedy\n(RecoveryService)"]
        DB[("SQLite + WAL\n(Named Docker Volume)")]
    end

    UI --> RF & CH & ZS
    ZS <-->|"HTTP JSON (/api)"| API
    ZS <-->|"WS Push (/ws)"| WS
    SIM --> WS
    SIM --> ML --> INT
    SIM --> OPT
    API --> SIM & OPT & DB
    SIM --> DB
```

---

## Technology Stack

- **Backend:** Python `3.13`, FastAPI, Pydantic v2, SQLAlchemy 2.x, SQLite (WAL), WebSockets, NumPy, Pandas, scikit-learn (`IsolationForest`), SciPy (`scipy.optimize.milp` / HiGHS), Uvicorn, Pytest, httpx.
- **Frontend:** React `19.3`, TypeScript `6.0`, Vite `8.4`, Tailwind CSS v4 (`@tailwindcss/vite`), Lucide React, Recharts `3`, React Flow (`@xyflow/react` `13`), Zustand `5`, TanStack Query `5`, Vitest `5`, Testing Library.
- **Deployment:** Docker multi-stage builds (`python:3.13-slim`, `node:22-alpine`, `nginx:1.27-alpine`), Docker Compose with named SQLite volume and Nginx `/api` + `/ws` reverse proxying.

---

## Verified Measured Results *(Synthetic Digital Twin — Not Real Carrier Data)*

### ML Anomaly Detection (`27,000` Held-Out Test Rows, Seeds `301–305`)

| Evaluation Scope / Model | Precision | Recall | F1-Score | FPR | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|---:|---:|
| **Hybrid IF (incl. Heartbeat)** | `0.8542` | `0.9737` | **`0.9100`** | `0.0046` | — | — |
| **Hybrid Threshold Baseline** | `0.8463` | `0.9765` | `0.9068` | `0.0049` | — | — |
| **Active-Only Isolation Forest** | `0.7931` | `0.9603` | **`0.8687`** | `0.0046` | `0.9983` | `0.8778` |
| **Active-Only Threshold Baseline** | `0.7831` | `0.9645` | `0.8644` | `0.0049` | `0.9959` | **`0.9764`** |

*Honest note:* Isolation Forest leads on F1, Precision, FPR, and ROC-AUC, while the static threshold baseline achieves higher PR-AUC (`0.9764` vs `0.8778`), higher `signal_interference` recall (`1.0000` vs `0.8919`), and faster inference (`0.831` vs `14.103 ms / 1k rows`).

### Self-Healing Optimization Benchmarks (HiGHS MILP vs Greedy)

- **36 multi-seed evaluations (`12` scenarios × seeds `42, 77, 123`):** `0` recovery-induced capacity violations, `0` non-optimal/timed-out solves, `36/36` ties on served count (`30` with strictly lower MILP modeled allocation cost, `6` exact ties, `0` greedy-lower-cost).
- **100 randomized multi-fault stress problems:** `0` capacity violations, `0` conservation violations, `100/100` optimal MILP restored `≥` greedy restored.
- **4-node exhaustive-verified shared-capacity experiment:** Exhaustive optimum = `200/200`; **HiGHS MILP = `200/200`** (`0` unserved); **Greedy = `120/200`** (`80` stranded).
- **Live 30-tower contention test (`Tick 187`, `TWR-001` & `TWR-002` outage):** **HiGHS MILP restored `1,496` users** (`1,852 → 356` unserved) vs **Greedy `1,441` users** (`1,852 → 411` unserved) — `+55` additional restored customers.

### Automated Verification Counts

- **Backend `pytest`:** **`48 passed, 1 warning`** across the 7 test suites (`test_health`, `test_simulation`, `test_scenarios`, `test_ml`, `test_intelligence`, `test_optimization`, `test_api_ws`; `pip check`: zero broken requirements). *(Note: during one full run under concurrent Docker background load, `test_randomized_100_recovery_problems_preserve_all_invariants` logged `2` transient `1.0s` HiGHS timeouts while preserving `0` violations; immediate re-run passed `6/6` in `4.75s`.)*
- **Frontend `vitest`:** **`6 test files, 15 passed`** (`nocStore.test.ts`, `topologyLayout.test.ts`, `Sparkline.test.tsx`, `NetworkTopologyGraph.test.tsx`, `phase9d.test.tsx`, `App.test.tsx`).
- **Frontend `eslint`, `tsc -b && vite build`, `npm audit`:** Exit `0`; **`0` vulnerabilities**; initial entry chunk **`297.78 kB`** (`91.98 kB` gzip) after lazy page splitting, zero `>500 kB` chunk warnings.

---

## Screenshots *(Captured from Docker Deployment at `http://127.0.0.1:8088/`)*

| Normal Live Overview | Tower Detail Drawer (`TWR-001`) |
| :---: | :---: |
| ![Overview — healthy live 30-tower digital twin](docs/screenshots/overview.png) | ![Tower detail drawer showing exact accounting & synthetic RF KPIs](docs/screenshots/tower-detail.png) |

| Multi-Tower Failure (`TWR-001`, `TWR-002`) | Incident Intelligence (`Probable — Unconfirmed`) |
| :---: | :---: |
| ![Overview during active multi-tower outage](docs/screenshots/multi-tower-failure.png) | ![Incidents table and root-cause evidence drawer](docs/screenshots/incidents.png) |

| Self-Healing Preview (HiGHS MILP vs Greedy) | Verified Applied Recovery & Audit Trail |
| :---: | :---: |
| ![Side-by-side MILP vs Greedy recovery comparison](docs/screenshots/recovery-comparison.png) | ![Verified live recovery apply and persisted SQLite audit row](docs/screenshots/recovery-applied.png) |

| ML Evaluation & Confusion Matrices | 4-Node Contention Diagram & Benchmarks |
| :---: | :---: |
| ![Isolation Forest vs baseline metrics and percentage-annotated confusion matrices](docs/screenshots/ml-benchmarks.png) | ![4-node shared-capacity contention SVG diagram and seed-filterable benchmark table](docs/screenshots/ml-contention.png) |

| Mobile Responsive Overview (`390 × 844`) |
| :---: |
| ![Responsive mobile NOC overview layout](docs/screenshots/mobile-overview.png) |

---

## Quick Start

### Option A: Docker Compose (Recommended — Fresh Checkout Ready)

The backend image deterministically generates the ML model artifact (`isolation_forest_bundle.joblib`) and evaluation/benchmark JSONs during `docker build`, so fresh checkouts run immediately without untracked local artifacts.

```powershell
# Start stack (local-only 127.0.0.1 binding; default frontend port 8080)
docker compose up --build -d

# If port 8080 is already occupied on your machine:
$env:FRONTEND_PORT="8088"; docker compose up --build -d

# Check health & logs
docker compose ps
docker compose logs --tail=50 backend
```

*(Windows fallback if the plugin subcommand is unavailable: use `docker-compose up --build -d`.)*

**URLs:**
- Frontend NOC Dashboard (Nginx): `http://127.0.0.1:8080/` *(or `$env:FRONTEND_PORT`)*
- Backend Direct API: `http://127.0.0.1:8000/api/health`
- Interactive Swagger / OpenAPI Docs: `http://127.0.0.1:8000/docs`

### Option B: Local Windows PowerShell Development

```powershell
# 1. Backend setup & ML artifact generation
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
backend\.venv\Scripts\python.exe backend\scripts\run_phase3_ml.py
backend\.venv\Scripts\python.exe backend\scripts\run_phase5_benchmark.py

# 2. Start backend
Set-Location backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 3. In a second PowerShell window, start frontend
Set-Location D:\NetPulse-AI\frontend
npm ci
npm run dev
```

Frontend dev server opens at `http://localhost:5173/` (proxies `/api` and `/ws` to `127.0.0.1:8000`).

### Running Tests

```powershell
# Backend
Set-Location D:\NetPulse-AI\backend; .\.venv\Scripts\python.exe -m pytest

# Frontend
Set-Location D:\NetPulse-AI\frontend; npm run lint; npm run build; npx vitest run --pool=threads
```

---

## Documentation Index

- [Project Specification](docs/PROJECT_SPEC.md)
- [System Architecture](docs/ARCHITECTURE.md)
- [Implementation Plan](docs/IMPLEMENTATION_PLAN.md)
- [REST API & WebSocket Reference](docs/API_REFERENCE.md)
- [ML Evaluation Report](docs/ML_EVALUATION.md)
- [Incident Intelligence Report](docs/INCIDENT_INTELLIGENCE.md)
- [Recovery Benchmark Report](docs/RECOVERY_BENCHMARK.md)
- [Interview Demonstration Guide (20+ Q&As)](docs/INTERVIEW_DEMO_GUIDE.md)
- [Limitations & Production Roadmap](docs/LIMITATIONS_AND_ROADMAP.md)
- Validation Logs: [Phase 2](docs/PHASE2_VALIDATION.md) · [Phase 6](docs/PHASE6_VALIDATION.md) · [Phase 7](docs/FRONTEND_VALIDATION.md) · [Phase 8 Final](docs/FINAL_VALIDATION.md) · [Phase 9 UI Redesign Plan](docs/UI_REDESIGN_PLAN.md) · [Phase 9 Final](docs/PHASE9_FINAL_VALIDATION.md)

---

## Honest Limitations

- All telemetry, latencies, packet losses, throughput, and customer degradation values are **synthetic estimates**.
- Root cause classifications are **heuristic** and explicitly labeled `probable_unconfirmed`.
- Self-healing transfers are **single-hop** only; offloading from backhaul/interference sites does not repair the underlying link/RF fault.
- **Single-process MVP runtime** (`--workers 1`) with no multi-user authentication; bound to `127.0.0.1` by default.
- See [docs/LIMITATIONS_AND_ROADMAP.md](docs/LIMITATIONS_AND_ROADMAP.md) for the full list and production scaling roadmap.
