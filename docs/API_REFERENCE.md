# NetPulse AI — REST API & WebSocket Reference

> Interactive OpenAPI docs are served live by FastAPI at `/docs` (Swagger UI) and `/openapi.json`.
> All telemetry, latencies, packet losses, throughput, and customer impact values are **synthetic model estimates**. This MVP operates as a **single-process runtime**; restarting starts a new simulation run while preserving historical SQLite records.

---

## 1. REST Endpoints

| Group | Method | Path | Description |
|---|---|---|---|
| System | `GET` | `/api/health` | Service status (`ok`/`degraded`), DB connectivity, ML artifact state, regeneration hint |
| Network | `GET` | `/api/network/summary` | Network KPIs, availability (tower vs customer), health score components, active incident counts |
| Network | `GET` | `/api/network/topology` | All 30 towers, adjacency edges (`distance_km`), active persistent allocations |
| Towers | `GET` | `/api/towers` | List towers (optional `?zone=`, `?status=`) |
| Towers | `GET` | `/api/towers/{tower_id}` | Full tower detail, neighbor states, probable diagnosis, customer impact, recent history |
| Telemetry | `GET` | `/api/telemetry/history` | Paginated per-tower (`?tower_id=`) or network-aggregate history (`?run_id=&limit=&offset=`) |
| Incidents | `GET` | `/api/incidents` | Filterable deduplicated incidents (`?status=all\|active\|recovered\|resolved&severity=&all_runs=`) |
| Incidents | `GET` | `/api/incidents/{incident_id}` | Full incident evidence, probable cause (`probable_unconfirmed`), severity factors |
| Simulation | `GET` | `/api/scenarios` | Catalog of the 6 reproducible failure scenarios & default target towers |
| Simulation | `GET` | `/api/simulation/status` | Run ID, seed, tick, `state_version`, running state, speed, active scenarios, WS clients |
| Simulation | `POST` | `/api/simulation/control` | Actions: `start`, `pause`, `resume`, `step`, `reset` (optional `seed`), `configure` (`tick_interval_ms`) |
| Simulation | `POST` | `/api/simulation/scenario` | Inject scenario (`scenario_type`, `target_tower_ids?`, `severity`, `duration_ticks`, `start_tick?`) |
| Simulation | `POST` | `/api/simulation/scenario/clear` | Clear one (`scenario_id`) or all active scenarios |
| ML | `GET` | `/api/ml/evaluation` | Read-only persisted ML vs baseline evaluation report (`503` if artifact missing) |
| Recovery | `POST` | `/api/recovery/preview` | Non-mutating HiGHS MILP + greedy preview stamped with `plan_id`, `run_id`, `state_version` |
| Recovery | `POST` | `/api/recovery/apply` | Atomic idempotent apply (`{ plan_id, strategy, idempotency_key? }`); rejects stale/conflicting requests (`409`) |
| Recovery | `GET` | `/api/recovery/history` | Paginated applied recovery event audit trail (`?all_runs=true&limit=&offset=`) |
| Recovery | `GET` | `/api/recovery/benchmark` | Read-only 12-scenario MILP vs greedy benchmark on cloned snapshots |
| Recovery | `GET` | `/api/recovery/benchmark/report` | Read-only generated 12-scenario × 3-seed benchmark JSON & 4-node exhaustive check |

## 2. Error Response Envelope

Every handled error returns a consistent JSON object with no stack traces:

```json
{
  "error_code": "stale_plan",
  "message": "Recovery plan is stale because simulation state has advanced or reset.",
  "details": {
    "plan_run_id": "run-42-1",
    "plan_state_version": 8,
    "current_run_id": "run-42-1",
    "current_state_version": 10,
    "hint": "Pause simulation, request a fresh preview, review allocations, then apply."
  }
}
```

Key codes: `tower_not_found` (`404`), `incident_not_found` (`404`), `plan_not_found` (`404`), `invalid_scenario` (`400`), `strategy_mismatch` (`400`), `stale_plan` (`409`), `duplicate_apply` (`409`), `idempotency_conflict` (`409`), `validation_error` (`422`), `persistence_failed` (`500`), `ml_evaluation_unavailable` (`503`).

## 3. Recovery Consistency & Idempotency Workflow

1. Pause simulation (`POST /api/simulation/control` with `{ "action": "pause" }`).
2. Generate preview (`POST /api/recovery/preview`) — returns both `optimized` and `greedy` plans with `plan_id`, `run_id`, `state_version`, `transfers`, `infeasible_sources`, and before/after KPIs. Never mutates state.
3. Operator reviews exact proposed transfers.
4. Apply (`POST /api/recovery/apply` with `{ "plan_id", "strategy", "idempotency_key?" }`). Arbitrary raw transfer arrays are **never** accepted.
   - Identical `(idempotency_key, plan_id, strategy)` replay → `200 OK` with `idempotent_replay: true`.
   - Same `idempotency_key` with different `(plan_id, strategy)` → `409 idempotency_conflict`.
   - Mismatched `run_id` or `state_version` → `409 stale_plan`.
   - DB write failure rolls back live engine allocations cleanly → `500 persistence_failed`.
5. Resume simulation (`POST /api/simulation/control` with `{ "action": "resume" }`).

## 4. WebSocket Contract (`WS /ws/telemetry`)

- On connect: sends full `type: "snapshot"` frame (`schema_version: "1.0"`).
- Subsequent ticks/changes: sends `type: "telemetry_update"` or `type: "simulation_status"`.
- Client can send plain text `"resync"` to request a fresh `"snapshot"` immediately.
- Missing outage telemetry fields (`latency_ms`, `packet_loss_pct`, `signal_strength_dbm`, `throughput_mbps`, `backhaul_utilization`) serialize as `null`.
- Backpressure: per-client bounded queue (`maxsize=8`); oldest queued frame is dropped for slow clients so the tick loop is never blocked.
