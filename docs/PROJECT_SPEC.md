# NetPulse AI — Project Specification

> **Disclaimer:** NetPulse AI is a fully synthetic, simulated telecommunications network digital twin and assurance platform. It does not connect to, monitor, or control any real telecom infrastructure, nor does it represent, impersonate, or use trademarks/logos of Bharti Airtel or any other operator. All tower coordinates, traffic profiles, anomalies, customer counts, and recovery actions are algorithmically generated for educational and technical interview demonstration purposes.

---

## 1. Purpose & Target Context

NetPulse AI is an interview-ready, end-to-end **Self-Healing Telecom Network Digital Twin** engineered to demonstrate systems thinking, applied machine learning, constrained optimization, real-time full-stack engineering, and telecom domain literacy aligned with Bharti Airtel's **Young Technical Leader – Digital** program.

The platform executes a closed-loop assurance workflow:
1. **Simulate** — Generate reproducible, correlated telemetry across 30 interconnected cell towers.
2. **Detect** — Identify abnormal behavior in real time using a scikit-learn `IsolationForest` model benchmarked against a threshold baseline.
3. **Diagnose** — Classify probable root causes with explainable evidence and topology context (explicitly labeled as *probable*, never *confirmed*).
4. **Quantify** — Estimate affected/disconnected customers, service degradation, severity, priority, and availability.
5. **Optimize & Heal** — Compute feasible, capacity-aware traffic redistribution plans (comparing a `scipy.optimize.linprog` HiGHS optimizer against a greedy baseline), preview without mutating state, and apply simulated self-healing.
6. **Verify & Benchmark** — Measure before-vs-after recovery KPIs and network health directly from simulation state.

---

## 2. Scope Classification: Mandatory (MVP) vs Optional (Stretch)

To guarantee a complete, high-quality working system within one day, features are strictly prioritized.

### 2.1 Mandatory (MVP)

| Area | Requirement |
|---|---|
| **Digital Twin** | 30 interconnected synthetic cell towers across metro zones; deterministic seeded PRNG; correlated telemetry (utilization, latency, packet loss, signal strength, throughput); documented formulas and assumptions. |
| **Real-Time Telemetry** | Asynchronous backend simulation loop, WebSocket broadcast to frontend, auto-reconnect & live connection status indicator, REST APIs for towers, history, incidents, and simulation controls. |
| **Failure Simulation** | 6 reproducible scenarios: `congestion`, `tower_outage`, `traffic_spike`, `backhaul_degradation`, `signal_interference`, `multi_tower_failure`; trigger & reset from dashboard. |
| **ML Anomaly Detection** | Genuine `scikit-learn` `IsolationForest` trained strictly on normal synthetic episodes; evaluated on held-out independent-seed normal + anomalous episodes (zero leakage); measured Precision, Recall, F1, Confusion Matrix; compared against threshold baseline. |
| **Root Cause Intelligence** | Explainable rule-based classifier returning probable cause (`congestion`, `tower_outage`, `backhaul_degradation`, `signal_interference`, `unknown_anomaly`), structured evidence, topology context, and explicit `"probable_unconfirmed"` status. |
| **Customer Impact** | Transparent synthetic calculation of affected customers, disconnected customers, degraded customers, service degradation %, severity (`low`/`medium`/`high`/`critical`), priority (`P4`–`P1`), and availability %. |
| **Self-Healing Engine** | Capacity-aware traffic redistribution using `scipy.optimize.milp` (HiGHS direct integer MILP, benchmarked against continuous LP + rounding only if needed for latency) with piecewise-linear load balancing; non-mutating state-versioned preview; atomic, idempotent apply; persistent allocations across subsequent ticks; strict enforcement of operational-only receivers, adjacency edges, capacity caps, customer conservation, and infeasible unserved demand reporting. |
| **Recovery Benchmarking** | Side-by-side comparison of **Before vs After** and **Optimized vs Greedy baseline** on identical initial network states, operational constraints, adjacency rules, and safe capacity limits — reporting actual measured results including ties and cases without improvement. |
| **Frontend Dashboard** | Dark enterprise NOC UI with restrained crimson accents (no Airtel branding/logo): Network Overview, interactive React Flow topology, live Recharts telemetry charts, tower detail drawer, incident list & root cause evidence, customer impact panel, scenario controls, recovery preview & comparison, ML evaluation view, loading/empty/error states. |
| **Testing & Quality** | Pytest suite (unit, invariants, ML eval, API, WebSocket), Vitest + Testing Library frontend tests, ESLint, TypeScript build, Docker Compose files, complete docs. |

### 2.2 Optional (Stretch — Only After MVP Is Verified)

- Interactive map overlay (canvas/SVG geo projection of synthetic coordinates) in addition to the React Flow topology.
- Editable per-scenario severity sliders and custom multi-tower selection UI beyond preset + tower dropdown.
- Exportable incident & recovery benchmark reports (JSON/CSV download).
- Historical playback scrubber for previously recorded simulation runs.
- WebSocket heartbeat latency pill and packet counter.
- Full multi-stage Playwright screenshot automation script (manual/browser capture satisfies MVP).

---

## 3. Existing Environment Audit Summary

Audited on `2026-12-19` in `d:\NetPulse-AI`:

| Component | Detected Value | Notes / Action |
|---|---|---|
| OS & Shell | Windows, PowerShell 5.1 | Use PowerShell syntax (`;`, cmdlets); avoid bash-only operators (`&&`, `rm -rf`). |
| Git | `2.55.0.windows.5` | Branch `master`, **no commits yet**, untracked `frontend/`; empty `backend/` and `docs/`. No root `.gitignore` yet (add in Phase 1). |
| Node.js / npm | `v22.17.1` / `10.9.2` | Ready. |
| Python | `python` → `3.13.5` (64-bit, pip `25.3`, SQLite `3.49.1`) | **Approved:** Use Python `3.13.5` for `backend/.venv`. Fall back to `py -3.12` (`3.12.6`) only if a demonstrated dependency compatibility issue requires it. **Avoid `python3`** (Windows Store alias, inaccessible). |
| Preinstalled Python libs (3.13 global) | `numpy`, `pandas`, `scikit-learn`, `scipy` | `fastapi`, `uvicorn`, `pydantic`, `sqlalchemy`, `pytest`, `httpx`, `websockets` not installed. Create dedicated `backend/.venv` in Phase 1. |
| Docker | `29.9.3` (build `5457199`) | Standalone `docker-compose.exe` `v5.7.0` available. `docker compose` subcommand masked inside restricted sandbox due to config file permissions; verify outside sandbox in Phase 8. |
| Frontend Scaffold | React `^19.3.1`, React DOM `^19.3.1`, Vite `^8.4.3` (`8.4.4`), TS `~6.0.3`, ESLint `^10.17.0` | Baseline `npm run build` (`3.04s`) and `npm run lint` both **pass**. Preserve scaffold intact. |

### Compatibility Risks & Mitigations

1. **Bleeding-edge frontend stack (React 19.3, Vite 8, TypeScript 6, ESLint 10):**
   - Risk: Peer-dependency warnings/conflicts for React Flow, Recharts, or Tailwind tooling.
   - Mitigation: Use `@xyflow/react` (v12+, React 19 compatible — not legacy `reactflow`), `@tailwindcss/vite` + `tailwindcss` v4, `recharts` latest stable (v2.15+/v3.x), `lucide-react`, `zustand`, `@tanstack/react-query`, `vitest`. Verify clean install and document any peer override transparently.
2. **TypeScript 6 compiler flags (`tsconfig.app.json`):**
   - `erasableSyntaxOnly: true` forbids TypeScript `enum` and constructor parameter properties → use `as const` objects and union types.
   - `verbatimModuleSyntax: true` requires explicit `import type { ... }` for type-only imports.
   - `noUnusedLocals` / `noUnusedParameters` enforced.
3. **Python 3.13.5 backend environment (approved):**
   - Risk: Newer patch dependencies occasionally lag on 3.13.
   - Mitigation: Use `python -m venv backend\.venv` (3.13.5, already proven to have `numpy 2.3.2`, `pandas 2.3.1`, `scikit-learn 1.7.1`, `scipy 1.16.0` wheels). Fall back to `py -3.12` (3.12.6) only if a demonstrated compatibility issue occurs. Never depend on global site-packages.
4. **SQLite concurrency under async FastAPI:**
   - Risk: Concurrent WebSocket ticks and REST reads causing `database is locked`.
   - Mitigation: Enable WAL mode, `busy_timeout=5000`, single writer loop for simulation ticks, short-lived SQLAlchemy sessions.
5. **No root `.gitignore`:**
   - Risk: Accidentally committing `backend/.venv`, `*.db`, `.env`, or `__pycache__`.
   - Mitigation: Create comprehensive root `.gitignore` at the start of Phase 1.

---

## 4. Domain Modeling & Documented Assumptions

### 4.1 Synthetic 30-Tower Topology

30 synthetic cell towers (`TWR-001` through `TWR-030`) spanning a stylized metropolitan footprint (generic synthetic coordinates in `28.50–28.70° N, 77.08–77.32° E` purely for plausible inter-tower Haversine distances of `1.2–4.5 km`, with no reference to real carrier sites):

| Zone | Tower Count | Role & Baseline Profile | Max Capacity (Users) |
|---|---:|---|---|
| **Core CBD** | 6 | High-density business hub, high daytime load, tight mesh | 1,200 – 1,500 |
| **Tech Corridor** | 6 | High throughput demand, strong redundancy | 1,100 – 1,400 |
| **Dense Residential** | 7 | Evening-biased traffic, moderate capacity | 900 – 1,200 |
| **Transit Ring** | 6 | Arterial connectors bridging clusters | 800 – 1,100 |
| **Suburban Edge** | 5 | Lower density, sparser neighbor degree (tests infeasible recovery!) | 500 – 750 |

Graph properties:
- Undirected weighted adjacency graph (`neighbors`: average degree ~3.5–4.5 in core, ~2 in suburban edge).
- Fully connected baseline graph; edge attributes include `distance_km` and `handover_permitted: true`.
- Guaranteed reproducible via `seed` (default `42`).

### 4.2 Correlated Telemetry Equations (Synthetic Model Estimates)

> **Important:** All latency, throughput, packet loss, signal strength, and customer impact values are **synthetic model estimates**, not real-world telecom measurements.

Each tower explicitly separates **offered demand**, **served customers**, and **unserved customers**:
- `offered_demand_users`: total customer demand presenting at the tower (may exceed `max_capacity` during congestion or spikes).
- `served_users`: actual customers carried by the tower (`0 <= served_users <= max_capacity`, and `0` when tower status is `outage`).
- `unserved_users`: `max(0, offered_demand_users - served_users)` (overflow demand not yet absorbed by tower or neighbor offload).

For tower $i$ at simulation tick $t$, with utilization ratio $u_i = \frac{\text{served\_users}_i}{\text{max\_capacity}_i}$ (and offered load ratio $\rho_i = \frac{\text{offered\_demand\_users}_i}{\text{max\_capacity}_i}$):

- **Diurnal demand factor** $d(t)$: smooth sinusoidal cycle `0.45`–`0.72` baseline (zone-shifted phase) plus AR(1) temporal smoothing and Gaussian noise ($\epsilon \sim \mathcal{N}(0, \sigma^2)$).
- **Latency (ms)**:
  $$\text{latency}_i = L_{\text{base},i} + 28 \cdot \left(\frac{\min(u_i, 0.96)}{1 - \min(u_i, 0.96)}\right)^{1.15} \cdot 0.12 + \text{backhaul\_penalty}_i + \epsilon_L$$
  *(Clamped to `[8, 1200]` ms for operational towers; `null` or `0` with explicit offline indicator on outage towers — see ML handling note in `ARCHITECTURE.md`.)*
- **Packet Loss (%)**:
  $$\text{loss}_i = 0.08 + 9.5 \cdot \max(0, u_i - 0.78)^{1.65} + \text{backhaul\_loss}_i + 0.08 \cdot \text{interference\_loss}_i + \epsilon_P$$
  *(Clamped to `[0, 100]`%.)*
- **Signal Strength (RSRP-like dBm)**:
  $$\text{rsrp}_i = \text{rsrp}_{\text{base},i} - 2.5 \cdot u_i - \text{interference\_drop}_i + \epsilon_S$$
  *(Clamped to `[-125, -55]` dBm; healthy range roughly `-68` to `-88` dBm.)*
- **Throughput (Mbps aggregate)**:
  $$\text{throughput}_i = C_{\text{radio},i} \cdot \min(u_i, 1.0) \cdot \left(1 - \frac{\text{loss}_i}{100}\right) \cdot \eta(\text{rsrp}_i, u_i)$$
  where $\eta$ reduces spectral efficiency under poor RSRP or heavy contention (`u > 0.85`).
- **Operational Status**:
  - `outage`: Tower offline (hardware/power fault injected).
  - `congested`: Active, `utilization >= 0.88` or severe overload.
  - `degraded`: Active, anomalous latency (`> 80 ms`), packet loss (`> 2.5%`), or RSRP (`< -96 dBm`).
  - `operational`: Healthy within normal operating envelope.

### 4.3 Customer Impact & Network Health Assumptions

- **Disconnected customers**: All users assigned to `outage` towers before recovery, plus any unserved excess demand when a tower exceeds hard service cap during extreme spikes or after partial recovery.
- **Degraded customers**: Served users on active towers experiencing abnormal latency, packet loss, congestion, or signal interference.
- **Affected customers**: `disconnected_customers + degraded_customers` (computed per tower with zero double-counting).
- **Service degradation index (0–100%)**: Weighted normalized shortfall across latency, packet loss, throughput ratio, and signal quality.
- **Severity & Priority mapping**:
  - `critical` / `P1`: Complete outage of >=2 towers, OR `>= 10%` of total users affected, OR `>= 5%` disconnected.
  - `high` / `P2`: Single outage OR `5–10%` users affected OR severe congestion/backhaul impairment (`loss >= 5%` or `latency >= 180 ms`).
  - `medium` / `P3`: `2–5%` users affected OR moderate degradation.
  - `low` / `P4`: Localized minor anomaly (`< 2%` users affected).
- **Availability metrics (both reported explicitly)**:
  - **Tower availability (%)**: `operational_and_active_towers / total_towers * 100`
  - **User service availability (%)**: `(total_demand_users - disconnected_customers) / max(1, total_demand_users) * 100`
- **Network Health Score (0–100)**: Composite metric combining availability (40%), utilization headroom/balance (20%), latency health (20%), and packet loss health (20%). Exact weights exposed in API metadata and documentation.

---

## 5. Non-Functional & Engineering Requirements

- **Reproducibility**: Identical `seed` + scenario sequence produces bit-identical initial topology, telemetry snapshots, ML metrics, and recovery plans.
- **No fabricated metrics**: Every displayed number (KPI, F1, confusion matrix, before/after delta, unserved demand) is computed live from real simulation state or real model evaluation.
- **Strict honesty**: Probable root causes are labeled `probable_unconfirmed`. Limitations of synthetic modeling are documented plainly.
- **Security & hygiene**: No hardcoded secrets, no `.env` committed, no real network calls, Pydantic validation on all API inputs, CORS explicitly configured for local frontend dev/Docker origins.
- **Accessibility & UX**: WCAG AA contrast on dark theme, tabular numerals for jitter-free KPI updates, keyboard-accessible buttons/tabs, loading skeletons, empty states, and clear error banners.

---

## 6. Final Deliverables Checklist

- Fully functional backend (`backend/`) & frontend (`frontend/`)
- `Dockerfile`s & `docker-compose.yml`
- `README.md`
- `docs/PROJECT_SPEC.md`, `docs/ARCHITECTURE.md`, `docs/IMPLEMENTATION_PLAN.md`, `AGENTS.md`
- `docs/API.md` (API & WebSocket contract)
- `docs/ML_EVALUATION.md` (generated from actual training/eval run)
- `docs/RECOVERY_BENCHMARK.md` (generated from actual benchmark run)
- `docs/INTERVIEW_DEMO_GUIDE.md` (walkthrough script + talking points)
- `docs/LIMITATIONS_AND_ROADMAP.md`
- Automated test suites (Pytest + Vitest) with verified test logs
- Dashboard screenshots captured from the running app
