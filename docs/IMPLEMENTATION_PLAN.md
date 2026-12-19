# NetPulse AI — One-Day Implementation Plan

Total estimated build budget: **~8–9 focused hours** (MVP-first; optional stretch items deferred until Phase 8 passes).

Every phase has **measurable acceptance criteria**. No phase is marked complete until its verification commands actually pass.

---

## Phase Timeline Overview

| Phase | Focus | Est. Time | Primary Output |
|---|---|---:|---|
| **Phase 0** | Workspace audit, architecture & planning *(current)* | 0.5 h | `PROJECT_SPEC.md`, `ARCHITECTURE.md`, `IMPLEMENTATION_PLAN.md`, `AGENTS.md` |
| **Phase 1** | Foundation, `.gitignore`, venv, deps & config | 0.5 h | Clean `backend/.venv`, frontend packages installed, Vite/Tailwind v4 working |
| **Phase 2** | Digital twin (30 towers), telemetry & 6 scenarios | 1.0 h | Deterministic simulator + unit tests passing |
| **Phase 3** | ML anomaly detection (`IsolationForest`) & evaluation | 1.0 h | Leakage-free train/val/test pipeline, baseline compare, eval JSON + tests |
| **Phase 4** | Root cause intelligence & customer impact engine | 0.75 h | Explainable rules, impact metrics, health score + tests |
| **Phase 5** | Self-healing optimizer (HiGHS MILP) & greedy benchmark | 1.25 h | Non-mutating versioned preview, persistent apply, benchmark runner + tests |
| **Phase 6** | FastAPI REST APIs, WebSocket hub & SQLite/WAL | 1.0 h | All endpoints live, WS fan-out, persistence + API/WS tests |
| **Phase 7** | Enterprise NOC frontend dashboard & integration | 2.0 h | 4 pages, React Flow, Recharts, WS reconnect, Vitest tests |
| **Phase 8** | E2E verification, Docker Compose, reports & screenshots | 1.0 h | Verified builds/tests, `docs/API.md`, `ML_EVALUATION.md`, `RECOVERY_BENCHMARK.md`, `INTERVIEW_DEMO_GUIDE.md`, `README.md`, screenshots |

---

## Phase-by-Phase Deliverables & Measurable Acceptance Criteria

### Phase 0 — Workspace Audit & Planning *(Current — Awaiting Approval)*
- [x] Workspace inspected; Node `v22.17.1`, npm `10.9.2`, Python `3.13.5`/`3.12.6`, Docker `29.9.3`, Docker Compose `v5.7.0` recorded.
- [x] Existing frontend scaffold preserved; baseline `npm run build` and `npm run lint` verified passing.
- [x] Compatibility risks documented.
- [x] Created `docs/PROJECT_SPEC.md`, `docs/ARCHITECTURE.md`, `docs/IMPLEMENTATION_PLAN.md`, `AGENTS.md`.
- **Gate**: Explicit user approval before starting Phase 1.

### Phase 1 — Project Foundation & Dependency Setup
- **Tasks**:
  - Create root `.gitignore` (covering `.venv`, `node_modules`, `dist`, `*.db`, `*.db-wal`, `*.db-shm`, `__pycache__`, `.env`, `.pytest_cache`).
  - Create `backend/.venv` using `python -m venv` (fallback `py -3.12`), write pinned `backend/requirements.txt` (`fastapi`, `uvicorn[standard]`, `pydantic`, `pydantic-settings`, `sqlalchemy`, `numpy`, `pandas`, `scikit-learn`, `scipy`, `pytest`, `httpx`, `websockets`), and install dependencies.
  - Scaffold `backend/app/` package tree, `backend/app/config.py`, `backend/.env.example`.
  - Install frontend dependencies in `frontend/`: `tailwindcss`, `@tailwindcss/vite`, `lucide-react`, `recharts`, `@xyflow/react`, `zustand`, `@tanstack/react-query`, `vitest`, `@vitest/jsdom`/`jsdom`, `@testing-library/react`, `@testing-library/jest-dom`.
  - Configure `frontend/vite.config.ts` (Tailwind v4 plugin, `/api` & `/ws` dev proxy to `127.0.0.1:8000`, Vitest config) and dark NOC theme tokens in `frontend/src/index.css`.
  - Check peer dependency compatibility honestly; report any warnings.
- **Acceptance Criteria**:
  1. `backend\.venv\Scripts\python.exe -c "import fastapi, pydantic, sqlalchemy, numpy, pandas, sklearn, scipy, pytest"` exits `0`.
  2. `cd frontend; npm run build` and `npm run lint` exit `0` with zero errors.
  3. Zero untracked cache/venv clutter shown in `git status` after `.gitignore`.

### Phase 2 — Telecom Digital Twin & Scenario Simulation
- **Tasks**:
  - Implement `backend/app/simulation/topology.py`: deterministic 30-tower metro graph across 5 zones with synthetic coordinates, capacities, Haversine distances, and verified graph connectivity.
  - Implement `backend/app/simulation/telemetry.py`: correlated synthetic KPI formulas (utilization, latency, packet loss, signal strength, throughput) with AR(1) temporal smoothness, diurnal curve, and explicit `offered_demand_users` / `served_users` / `unserved_users` separation.
  - Implement `backend/app/simulation/scenarios.py`: all 6 reproducible scenarios (`congestion`, `tower_outage`, `traffic_spike`, `backhaul_degradation`, `signal_interference`, `multi_tower_failure`).
  - Implement `backend/app/simulation/engine.py`: stateful `SimulationEngine` with monotonic `state_version`, persistent active recovery allocations across ticks, `step()`, `reset(seed)`, `clone_snapshot()` (immutable deep copy), clear separation between observable telemetry and latent fault state.
  - Write `backend/tests/test_simulation.py` and `backend/tests/test_scenarios.py`.
- **Acceptance Criteria**:
  1. Exactly 30 towers generated, 100% connected graph, deterministic across repeated runs with identical seed.
  2. Telemetry exhibits realistic positive correlation between utilization and latency/packet loss (`r > 0.6` under stress).
  3. All 6 scenarios produce measurable, distinct KPI signatures and reset cleanly.
  4. `clone_snapshot()` mutations never affect live engine state.
  5. `pytest tests/test_simulation.py tests/test_scenarios.py` passes 100%.

### Phase 3 — ML Anomaly Detection & Evaluation
- **Tasks**:
  - Implement `backend/app/ml/dataset.py`: independent-seed episode generator (`train`: `[101..106]` normal only; `val`: `[201..203]` mixed; `test`: `[301..305]` mixed across all 6 scenarios).
  - Implement `backend/app/ml/detector.py`: `StandardScaler` + `IsolationForest` wrapper (fit strictly on train), outage heartbeat check, and rule-based threshold baseline.
  - Implement `backend/app/ml/evaluate.py`: computes Precision, Recall, F1, Accuracy, Confusion Matrix, FPR, and per-scenario recall — reporting **both** End-to-End Pipeline metrics and ML-Only Active-Tower metrics (no outage-inflation!). Persists model + JSON report to `backend/artifacts/`.
  - Write `backend/tests/test_ml.py` asserting zero seed overlap between splits, zero latent-label columns in feature matrix, deterministic eval output, and non-trivial F1.
- **Acceptance Criteria**:
  1. Feature matrix contains strictly observable KPI columns (verified by test).
  2. Train/val/test seed sets are pairwise disjoint (verified by test).
  3. Measured Isolation Forest evaluation completes in `< 10 s` and persists real JSON report + joblib model.
  4. Both ML-only (active towers) and end-to-end metrics + confusion matrices reported honestly against threshold baseline.
  5. `pytest tests/test_ml.py` passes 100%.

### Phase 4 — Root Cause Intelligence & Customer Impact
- **Tasks**:
  - Implement `backend/app/intelligence/root_cause.py`: explainable rule-based classifier covering all 5 classes (`tower_outage`, `congestion`, `backhaul_degradation`, `signal_interference`, `unknown_anomaly`) with evidence items, neighbor topology summary, and explicit `confirmation_status="probable_unconfirmed"`.
  - Implement `backend/app/intelligence/impact.py`: affected/disconnected/degraded users, service degradation %, severity (`low`–`critical`), priority (`P4`–`P1`), tower & user availability %, and composite Network Health Score (0–100).
  - Write `backend/tests/test_intelligence.py`.
- **Acceptance Criteria**:
  1. Every injected scenario type classifies correctly on representative anomaly snapshots with >=1 concrete evidence item.
  2. Ambiguous/unclassified anomaly returns `unknown_anomaly`.
  3. Every diagnosis carries `confirmation_status == "probable_unconfirmed"`.
  4. `affected_customers == disconnected_customers + degraded_customers` and bounds hold (`0 <= affected <= total_demand`).
  5. `pytest tests/test_intelligence.py` passes 100%.

### Phase 5 — Self-Healing Optimization & Recovery Benchmarking
- **Tasks**:
  - Implement `backend/app/optimization/models.py`: typed dataclasses for transfers, tower before/after deltas, state-versioned plans, and benchmark comparisons.
  - Evaluate `scipy.optimize.milp` (HiGHS direct integer MILP) vs continuous `linprog` + rounding in `backend/app/optimization/solver.py`; prefer direct integer MILP if runtime and stability are acceptable, and document rationale.
  - Implement `backend/app/optimization/greedy.py`: deterministic greedy baseline sharing identical initial states, operational constraints, adjacency rules, and safe capacity limits.
  - Implement `backend/app/optimization/benchmark.py`: before-vs-after KPI recomputation via synthetic telemetry formulas + multi-scenario suite runner reporting actual outcomes honestly (including ties and cases without improvement).
  - Write `backend/tests/test_optimization.py` thoroughly testing:
    - Operational-only receiver constraint
    - Adjacency constraint
    - Strict capacity ceiling & no cascading overload
    - Exact integer customer conservation (`reallocated + unserved == demand`)
    - Insufficient neighbor capacity → explicit unserved demand & infeasible source reporting
    - Multiple simultaneous tower failures
    - Preview immutability (original snapshot unchanged) & `state_version` tracking
    - Identical initial state & constraints shared by greedy and optimized
    - Honest reporting of ties / cases with zero improvement over greedy
- **Acceptance Criteria**:
  1. Every single constraint invariant holds across **all 6 scenarios** and randomized multi-failure stress tests.
  2. Preview never mutates input snapshot (deep equality check).
  3. Solver completes in `< 100 ms` per scenario.
  4. `pytest tests/test_optimization.py` passes 100%.

### Phase 6 — REST APIs, WebSockets & SQLite Persistence
- **Tasks**:
  - Implement `backend/app/db/database.py` (SQLite WAL + `busy_timeout`) & `models.py` (6 tables including incident deduplication keys, `state_version`, and idempotent `recovery_events`).
  - Implement Pydantic v2 DTOs in `backend/app/schemas/`.
  - Implement `backend/app/services/runtime.py` (async tick loop with `asyncio.Lock`, incident deduplication/lifecycle transitions, stale-plan rejection/recompute, atomic idempotent apply, persistent recovery allocations, rolling DB history retention) & `ws_manager.py` (connection lifecycle, dead socket cleanup).
  - Implement all REST routes + `WS /ws/telemetry` + startup ML load/train bootstrap.
  - Write `backend/tests/test_api_ws.py` using FastAPI `TestClient` (REST CRUD, validation 422s, non-mutating preview, atomic apply, WS live frame receipt & clean disconnect).
- **Acceptance Criteria**:
  1. All endpoints defined in `docs/ARCHITECTURE.md` return valid typed JSON and proper HTTP status codes.
  2. WebSocket delivers valid `telemetry_update` frames and cleans up disconnected clients cleanly.
  3. Preview call leaves live `/api/network/summary` unchanged; apply call updates live state and writes a `recovery_events` DB row.
  4. Full backend test suite (`pytest`) passes 100%.

### Phase 7 — Frontend NOC Dashboard & Integration
- **Tasks**:
  - Build typed API client, React Query hooks, Zustand store, and `useTelemetrySocket` with exponential reconnect backoff.
  - Build dark NOC shell (top bar with simulation disclaimer, WS status pill, Play/Pause/Step/Reset, tab nav).
  - **Overview Page**: KPI strip, interactive 30-tower `@xyflow/react` topology with status coloring + preview transfer edges, tower detail drawer, scenario trigger bar (all 6 scenarios + clear), live Recharts telemetry charts.
  - **Incidents Page**: filterable incident list, explainable root-cause evidence panel (`Probable – Unconfirmed` badge), customer impact breakdown.
  - **Self-Healing Page**: one-click Preview (non-mutating), Optimized vs Greedy KPI comparison cards & Recharts bar charts, transfer edge table, infeasible capacity warning banner, Apply Optimized / Apply Greedy buttons, recovery history table.
  - **ML & Benchmarks Page**: Isolation Forest vs Threshold metrics, visual confusion matrices, per-scenario recall chart, split-seed transparency note, multi-scenario recovery benchmark table.
  - Include polished loading, empty, and error states across every page; responsive layout tested on desktop & narrow viewports.
  - Write Vitest + React Testing Library tests for KPI formatting, scenario trigger/control interactions, WS status handling, and recovery preview/compare rendering.
- **Acceptance Criteria**:
  1. Zero console errors or React key/hydration warnings during live updates.
  2. Scenario injection reflects in topology, KPIs, incidents, and live charts within 1 tick.
  3. Recovery preview shows transfer edges and side-by-side comparison without changing live state; apply updates live towers & logs event.
  4. `npm run build`, `npm run lint`, and `npx vitest run` all exit `0`.

### Phase 8 — End-to-End Verification, Docker & Documentation
- **Tasks**:
  - Create `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`, and `docker-compose.yml`.
  - Generate real reports from live scripts: `docs/ML_EVALUATION.md`, `docs/RECOVERY_BENCHMARK.md`.
  - Write `docs/API.md`, `docs/INTERVIEW_DEMO_GUIDE.md`, `docs/LIMITATIONS_AND_ROADMAP.md`, and polished root `README.md`.
  - Run full backend (`pytest`), frontend (`lint`, `build`, `vitest run`), and Docker validation (honestly report if daemon is unavailable/blocked).
  - Run live backend + frontend, verify full E2E demo flow visually, and capture dashboard screenshots into `docs/screenshots/`.
- **Acceptance Criteria**:
  1. All mandatory deliverables present and internally consistent.
  2. No hardcoded/fabricated metrics anywhere in UI or docs.
  3. Verified tests, lint, and production build logs summarized honestly (including any Docker environment note).
  4. Clean `git status` with zero secrets, zero `.db` artifacts, zero build junk.
