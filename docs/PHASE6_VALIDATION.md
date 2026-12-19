# Phase 6 Validation Report — End-to-End Backend Demonstration

> Generated automatically by `backend/scripts/run_phase6_e2e_demo.py` against a live uvicorn FastAPI server using a temporary SQLite WAL database. All responses are actual runtime outputs.

## Live 14-Step Workflow Results

1. **Server Startup & Health:** `status=ok`, `ml_model_loaded=True`, `database_connected=True`, initial `run_id=run-42-1-2c0995`.
2. **Start Simulation:** `is_running=True`.
3. **Retrieve All Towers:** `30` towers returned by `GET /api/towers`.
4. **WebSocket Initial Snapshot:** received `type=snapshot`.
5. **WebSocket Live Frame:** received `type=telemetry_update` at `tick=1`.
6. **Inject `multi_tower_failure` (`TWR-001, TWR-002`):** unserved `1461`, health `94.77`, tower availability `93.33%`.
7. **Observe Active Incidents:** `2` active; sample cause `tower_outage` (`confirmation_status=probable_unconfirmed`).
8. **Pause Simulation:** `paused=True`.
9. **Recovery Preview & Comparison:** `plan_id=PLN-OPT-4-c0f63ef6`, status `optimal` | Opt unserved `0` (cost `5657.125`) vs Greedy unserved `0` (cost `9397.432`) — *Tie on served; optimized lower cost (-3740.31)*.
10. **Apply Recovery Plan:** `applied=True`.
11. **Updated Customer Metrics:** unserved `0`, redistributed `1485`, health `98.67`, customer availability `100.0%`, tower availability `93.33%`.
12. **Resume Simulation:** `is_running=True`.
13. **Recovery History Persisted:** `1` row(s) (`plan_id=PLN-OPT-4-c0f63ef6`).
14. **Restart Persistence Check:** restarted server started new run `run-42-1-f8beb5` (distinct from `run-42-1-2c0995`) while retaining **`1`** recovery event(s) and **`2`** incident record(s) in SQLite.
