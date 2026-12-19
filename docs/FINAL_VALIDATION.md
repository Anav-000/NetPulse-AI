# Final Validation Report — NetPulse AI (Phase 8)

> Summary of final engineering refinements, Docker Compose build/runtime verification, persistence check, automated tests, and honest remaining notes.

---

## 1. Final Engineering Refinements Completed

- **Full UUID4 boot token (`runtime.py`):** Replaced the 6-char hex boot suffix with full `uuid.uuid4()` (verified live in Docker: `run-42-1-a3c12525-ba5f-41d8-9355-d7f6e3776438` → `run-42-1-db2c02dd-0446-42df-b71a-4b0c36b6af13` after restart).
- **Configurable historical retention (`config.py`, `repository.py`, `.env.example`):** Added `MAX_RETAINED_RUNS` (default `0` = retain all history safely without unexpected deletion; set `> 0` to prune oldest non-current runs). Per-run telemetry remains bounded by `TELEMETRY_RETENTION_TICKS=200`.
- **Lazy route code-splitting (`App.tsx`):** Wrapped all 4 pages in `React.lazy()` + `Suspense`. Initial entry JS dropped from **`1,050.26 kB`** to **`289.14 kB` (`89.51 kB` gzip)** with **zero >500 kB Vite chunk warnings**.
- **Isolated-tower benchmark wording (`benchmark.py`, `RECOVERY_BENCHMARK.md`):** Clarified that `"No eligible operational receivers (isolated source tower)"` refers to an isolated suburban tower whose direct neighbors are offline, not the entire network.
- **Docker artifact self-containment (`backend/Dockerfile`):** Deterministically builds `isolation_forest_bundle.joblib`, `ml_evaluation.json`, and `recovery_benchmark.json` during image build (`run_phase3_ml.py` + `run_phase5_benchmark.py`), ensuring fresh checkouts work offline without untracked `.joblib` files and without retraining on container startup.

## 2. Docker Compose Deployment & Restart Verification

- **`docker-compose config`:** Validated cleanly.
- **`docker compose up --build -d`:** Both images built cleanly (`python:3.13-slim`, `node:22-alpine` with **zero `EBADENGINE` warnings**, `nginx:1.27-alpine`).
- **Port conflict note:** Host port `8080` was already allocated locally; started frontend with supported override `$env:FRONTEND_PORT="8088"` (`http://127.0.0.1:8088`).
- **Container Health:** Both `netpulse-backend` (`127.0.0.1:8000`) and `netpulse-frontend` (`127.0.0.1:8088`) reported **`healthy`**.
- **Live E2E Workflow via Nginx Proxy (`http://127.0.0.1:8088` & `ws://127.0.0.1:8088/ws/telemetry`):**
  - `GET /api/health`: `status="ok"`, `ml_status="ready"`, `database_connected=true`.
  - `GET /api/ml/evaluation`: `ready`.
  - `GET /api/recovery/benchmark/report`: `36` evaluations served.
  - `WS /ws/telemetry`: received `type="snapshot"`, `30` towers, `tick=3465`.
  - Multi-tower failure (`TWR-001, TWR-002`): `1,567` unserved, `2` offline.
  - Preview: HiGHS MILP `PLN-OPT-3467-7bec620c` (`optimal`, `0` unserved, cost `5,227.792`) vs Greedy (`0` unserved, cost `8,546.601`, **`-3,318.81` lower cost**).
  - Apply: `0` unserved, Health `98.66`, Customer Availability `100.0%`, Tower Availability `93.33%`.
- **Container Restart Persistence (`docker compose restart backend`):**
  - New distinct UUID4 run ID: `run-42-1-db2c02dd-0446-42df-b71a-4b0c36b6af13` (`ml_status="ready"`, `database_connected=true`).
  - Named volume `netpulse_sqlite_data` retained **`PLN-OPT-3467-7bec620c`** from `run-42-1-a3c12525-ba5f-41d8-9355-d7f6e3776438` and persisted historical incidents (`100` returned by default query limit).

## 3. Final Automated Verification Results

| Check | Result |
|---|---|
| `backend\.venv\Scripts\python.exe -m pip check` | `No broken requirements found.` |
| `backend\.venv\Scripts\python.exe -m pytest` | **`48 passed, 1 warning`** |
| `frontend` `npm run lint` (`eslint .`) | Exit `0` |
| `frontend` `npm run build` (`tsc -b && vite build`) | Exit `0` (initial chunk `289.14 kB`, zero >500 kB warnings) |
| `frontend` `npx vitest run --pool=threads` | **`2` files, `6/6` passed** |
| `frontend` `npm audit --audit-level=low` | `0 vulnerabilities` |
| Docker `npm ci` (`node:22-alpine`) | `0` vulnerabilities, **zero `EBADENGINE` warnings** |
| Repository hygiene (`git check-ignore -v` + `git status`) | `.venv`, `node_modules`, `dist`, `.env`, `*.db*`, `*.joblib` all properly ignored |

## 4. Docker Browser QA Verification (`http://127.0.0.1:8088/`)

Executed cleanly after retrying the browser QA agent with an authorized model (`inherit`) against the live Docker-deployed Nginx + FastAPI stack (`0` console errors, `0` failed HTTP requests `>= 400`):

- **Overview (`1440×900`):** WebSocket `Live`, `30` React Flow nodes (`TWR-001`–`TWR-030`), Backend `OK`, ML `READY`, live KPIs (`Health 100.0`, `Tower Avail 100.0%`, `Customer Avail 100.0%`, `Served 14,725/14,725`), Recharts live curves rendering cleanly after lazy code splitting.
- **Tower Detail (`TWR-001`):** Direct center-click opened drawer with zero occlusion (Capacity `1,476`, Served `823`, Util `55.8%`, Latency `23.0 ms`, Loss `0.08%`, RSRP `-76.1 dBm`, Throughput `718.6 Mbps`, Backhaul `41.7%`, `5` neighbors).
- **Multi-Tower Failure (`TWR-001, TWR-002`, 30 ticks):** Health `94.7`, Tower Avail `93.3%` (`28/30` online, `2` offline), Customer Avail `90.0%`, Unserved `1,582`, Critical Incidents `2`.
- **Incidents (`Probable — Unconfirmed`):** Lazy chunk loaded cleanly; `INC-0022` (`TWR-002`) drawer showed `Tower Outage`, heuristic evidence strength `0.95`, `854` disconnected, neighbor context (`4/5 operational; 1 offline`), and severity `75.7/100 → P1`.
- **Self-Healing (`run-42-2-db2c02dd-0446-42df-b71a-4b0c36b6af13`, `v192 → v193`):**
  - Optimized HiGHS MILP (`PLN-OPT-192-71c57e35`, `optimal`, `406.71 ms`): Unserved `1,459 → 0`, Health `94.8 → 98.7`, Cost `5,976.6`, Peak Recv Util `78.0%`, Violations `0`.
  - Greedy Baseline (`PLN-GRD-192-7d9aafc0`, `0.56 ms`): Unserved `1,459 → 0`, Health `94.8 → 98.6`, Cost `9,082.8`, Peak Recv Util `85.0%`, Violations `0` (`Tie on served; optimized lower cost (-3106.22)`).
  - Applied live → green confirmation banner + persisted row visible **after full browser reload** alongside prior run `PLN-OPT-3467-7bec620c`.
- **ML & Benchmarks:** Lazy chunk loaded cleanly; Active IF F1 `0.8687`, ROC-AUC `0.9983`, PR-AUC `0.8778` (honestly noting Baseline PR-AUC `0.9764`), confusion matrices, unclipped recall chart, 4-node experiment (`200/200` vs `120/200`), and 12-scenario table (`36` evals, `0` violations).
- **Mobile (`390×844`):** `horizontalOverflow: false`, unclipped 2×3 KPI cards, hamburger menu, readable charts.

### Captured Screenshots (`docs/screenshots/`)

| File | Description |
|---|---|
| `docs/screenshots/overview.png` | Healthy live 30-tower digital twin (`1440×900`) |
| `docs/screenshots/tower-detail.png` | `TWR-001` Tower Detail Drawer |
| `docs/screenshots/multi-tower-failure.png` | Active `TWR-001, TWR-002` outage |
| `docs/screenshots/incidents.png` | Incidents workspace with `Probable — Unconfirmed` drawer |
| `docs/screenshots/recovery-comparison.png` | HiGHS MILP vs Greedy recovery comparison |
| `docs/screenshots/recovery-applied.png` | Verified live apply banner & persisted audit row |
| `docs/screenshots/ml-benchmarks.png` | ML evaluation metrics & confusion matrices |
| `docs/screenshots/mobile-overview.png` | Responsive mobile overview (`390×844`) |

## 5. Honest Remaining Warnings & Minor UX Notes

- **Host Node.js `EBADENGINE` warnings:** Pre-existing `eslint@10.17.0` cache chain requires Node `>=22.18.0` vs local Windows host `v22.17.1`. Resolved inside Docker (`node:22-alpine`); host Node was not modified globally.
- **Starlette deprecation warning:** `StarletteDeprecationWarning` (`httpx` vs `httpx2` in `starlette.testclient`) — non-blocking, all 48 tests pass.
- **Vitest default `forks` pool on Windows:** Timed out spawning workers after heavy parallel I/O; `--pool=threads` passes cleanly (`6/6`).
- **Minor non-blocking UI polish notes from Docker QA:**
  - Right after applying a recovery plan (`v192 → v193`), the logically accurate `"Stale preview"` badge appears above the green `"Verified live apply"` banner (cosmetic contradiction; could be suppressed while card reads `Applied (Live)`).
  - When both Greedy and Optimized achieve `0` unserved users, the bar chart only shows the visible `Before` bar (a secondary cost bar chart could highlight the `-3,106.22` cost gap visually).
  - Left sidebar scrolls vertically with long pages instead of staying `sticky`.
- **GitHub Actions CI:** Deferred as documented in `docs/LIMITATIONS_AND_ROADMAP.md`.
