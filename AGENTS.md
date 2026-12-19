# AGENTS.md — NetPulse AI Engineering Guidelines

Instructions for AI coding agents and contributors working in `d:\NetPulse-AI`.

## 1. Project Identity & Ethics

- **NetPulse AI** is a 100% **synthetic, simulated** telecom network digital twin built for portfolio / technical interview demonstration.
- Never access real telecom infrastructure, external paid APIs, or live carrier networks.
- Do **not** impersonate Bharti Airtel or include Airtel's official logo, wordmark, or trademarked visual assets. Use generic telecom NOC branding with restrained crimson accents (`#DC2626`).
- Never fabricate ML scores, recovery benchmarks, KPI numbers, or test results. Every metric shown in the UI or docs must come from actual code execution.

## 2. Environment & Shell Rules (Windows)

- OS: Windows; Shell: **Windows PowerShell 5.1**.
  - Do **not** use bash-only chaining (`&&`, `||`) or POSIX commands (`rm -rf`, `export`, `grep`, `head`). Use `;` and PowerShell cmdlets.
- Python:
  - Always use `backend\.venv\Scripts\python.exe` (created in Phase 1 using Python `3.13.5`; fall back to `py -3.12` only if a demonstrated dependency compatibility issue requires it).
  - Never invoke `python3` (broken Windows Store alias on this machine). Base interpreter is `python` (`3.13.5`) or `py -3.12` (`3.12.6`).
- Node.js / npm: `v22.17.1` / `10.9.2`. Run frontend commands inside `d:\NetPulse-AI\frontend`.
- Docker: `docker-compose.exe` (`v5.7.0`) is installed alongside Docker `29.9.3`. Verify daemon connectivity honestly before claiming container tests passed.

## 3. Codebase Conventions

### Frontend (`frontend/`)
- Preserve the existing React 19.3 + Vite 8 + TypeScript 6 + ESLint 10 scaffold.
- Respect `tsconfig.app.json`:
  - `erasableSyntaxOnly: true`: **no** TypeScript `enum`s or parameter properties — use `as const` objects and string union types.
  - `verbatimModuleSyntax: true`: use `import type { ... }` for type-only imports.
  - Zero unused locals or parameters.
- Use `@xyflow/react` (never legacy `reactflow`).
- Keep UI calm, high-contrast, dark enterprise NOC style; use `tabular-nums` on live numeric readouts; avoid excessive animations and decorative gradients.
- Always implement loading, empty, and error states for async views.

### Backend (`backend/`)
- FastAPI + Pydantic v2 + SQLAlchemy 2.x + SQLite (WAL mode).
- Keep pure domain modules (`app/simulation`, `app/ml`, `app/intelligence`, `app/optimization`) completely decoupled from FastAPI routes and SQLAlchemy sessions.
- **No data leakage**: latent fault-injection fields MUST NEVER enter ML feature vectors, baseline thresholds, or root-cause classification rules.
- **Demand vs served separation**: always separate `offered_demand_users`, `served_users`, and `unserved_users`. Offered demand may exceed capacity, but `served_users <= max_capacity` (and `0` on `outage` towers) must always hold.
- **Read-only preview & versioned atomic apply**: recovery preview functions MUST accept/clone a snapshot, tag it with `state_version`, and never mutate live engine state. Apply must validate `state_version`, reject or safely recompute stale plans, execute atomically, and prevent duplicate execution.
- **Persistent recovery state**: applied traffic reallocations persist across subsequent simulation ticks until explicitly modified or reset.
- **Incident deduplication**: repeated anomalous telemetry updates existing active incidents rather than creating duplicates; manage lifecycle transitions (`active` → `recovered` → `resolved`).
- **Strict optimization invariants**: prefer `scipy.optimize.milp` (HiGHS) for direct integer allocation (benchmark against LP + rounding if needed). Enforce operational-only receivers, permitted adjacency only, hard safe capacity ceiling (no cascading overload), exact integer customer conservation (`reallocated + unserved == demand`), and explicit unserved demand when infeasible. Both greedy and optimized must share identical initial states, constraints, adjacency, and safe capacity limits. Never claim optimized always beats greedy — report actual measured results including ties and non-improvements.
- Explicitly label all root causes as `"probable_unconfirmed"` (probable, never confirmed) and frame all latency, throughput, packet loss, and customer impact values as synthetic model estimates.

## 4. Verification & Git Hygiene

- Before finishing any phase, run the relevant verification commands and report exact output (including any failures honestly):
  - Backend: `backend\.venv\Scripts\python.exe -m pytest`
  - Frontend: `npm run lint`, `npm run build`, `npx vitest run`
- Never commit secrets, `.env` files, `backend/.venv`, `node_modules`, `dist`, `*.db*`, or `__pycache__`.
- Prefer clean, modular edits over massive monolithic files.
