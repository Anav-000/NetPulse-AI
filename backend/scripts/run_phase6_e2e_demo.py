"""Reproducible Phase 6 live E2E backend demonstration script.

Starts a REAL uvicorn server on an ephemeral local port with a temporary SQLite
WAL database, runs all 14 required E2E workflow steps (including live WebSocket
reception, multi-tower failure, pause/preview/compare/apply, resume, and server
restart persistence verification), and writes `docs/PHASE6_VALIDATION.md`.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

import httpx
import websockets

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent
PYTHON = str(BACKEND_ROOT / ".venv" / "Scripts" / "python.exe")
REPORT_OUT = REPO_ROOT / "docs" / "PHASE6_VALIDATION.md"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_health(base_url: str, timeout_s: float = 15.0) -> dict:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            r = httpx.get(f"{base_url}/api/health", timeout=1.5)
            if r.status_code == 200:
                return r.json()
        except Exception:
            pass
        time.sleep(0.25)
    raise RuntimeError(f"Server at {base_url} did not become healthy in {timeout_s}s")


def _start_server(port: int, db_path: Path) -> subprocess.Popen:
    env = {
        **dict(__import__("os").environ),
        "DATABASE_URL": f"sqlite:///{db_path.as_posix()}",
        "SIMULATION_AUTO_START": "false",
        "SIMULATION_TICK_INTERVAL_MS": "400",
        "ML_MODEL_PATH": str(BACKEND_ROOT / "artifacts" / "isolation_forest_bundle.joblib"),
        "ML_EVAL_JSON_PATH": str(BACKEND_ROOT / "artifacts" / "ml_evaluation.json"),
    }
    return subprocess.Popen(
        [PYTHON, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(BACKEND_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )


async def _run_demo(port: int, db_path: Path) -> dict:
    base_http = f"http://127.0.0.1:{port}"
    base_ws = f"ws://127.0.0.1:{port}/ws/telemetry"
    log: dict = {}

    proc1 = _start_server(port, db_path)
    try:
        health1 = _wait_health(base_http)
        log["health_initial"] = health1

        async with httpx.AsyncClient(base_url=base_http, timeout=10.0) as client:
            # 1. Start simulation
            r_start = await client.post("/api/simulation/control", json={"action": "start"})
            log["step1_start_status"] = r_start.json()["is_running"]

            # 2. Retrieve all 30 towers
            r_towers = await client.get("/api/towers")
            log["step2_tower_count"] = len(r_towers.json())

            # 3-4. Connect WS client & receive initial snapshot + live telemetry frame
            async with websockets.connect(base_ws) as ws:
                ws_init = json.loads(await asyncio.wait_for(ws.recv(), timeout=5.0))
                ws_live = json.loads(await asyncio.wait_for(ws.recv(), timeout=5.0))
                log["step3_ws_init_type"] = ws_init["type"]
                log["step4_ws_live_type"] = ws_live["type"]
                log["step4_ws_live_tick"] = ws_live["tick"]

                # 5. Inject multi-tower failure
                r_inj = await client.post(
                    "/api/simulation/scenario",
                    json={
                        "scenario_type": "multi_tower_failure",
                        "target_tower_ids": ["TWR-001", "TWR-002"],
                        "severity": 1.0,
                        "duration_ticks": 15,
                    },
                )
                log["step5_before_apply_unserved"] = r_inj.json()["summary"]["total_unserved_customers"]
                log["step5_before_apply_health"] = r_inj.json()["summary"]["network_health_score"]
                log["step5_before_apply_tower_avail"] = r_inj.json()["summary"]["tower_availability_pct"]

                # 6. Observe generated incidents
                r_incs = await client.get("/api/incidents?status=active")
                log["step6_active_incidents"] = r_incs.json()["count"]
                log["step6_sample_cause"] = r_incs.json()["items"][0]["probable_cause"]
                log["step6_sample_confirm"] = r_incs.json()["items"][0]["confirmation_status"]

                # 7. Pause simulation
                r_pause = await client.post("/api/simulation/control", json={"action": "pause"})
                log["step7_paused"] = not r_pause.json()["is_running"]

                # 8-9. Preview recovery & compare Optimized vs Greedy
                r_prev = await client.post("/api/recovery/preview", json={})
                prev = r_prev.json()
                opt = prev["optimized"]
                grd = prev["greedy"]
                log["step8_plan_id"] = opt["plan_id"]
                log["step8_opt_status"] = opt["solver_status"]
                log["step9_opt_after_unserved"] = opt["after_metrics"]["total_unserved_customers"]
                log["step9_grd_after_unserved"] = grd["after_metrics"]["total_unserved_customers"]
                log["step9_opt_cost"] = opt["total_transfer_cost"]
                log["step9_grd_cost"] = grd["total_transfer_cost"]
                log["step9_outcome"] = prev["comparison"]["outcome_summary"]

                # 10. Apply valid plan
                r_apply = await client.post(
                    "/api/recovery/apply",
                    json={
                        "plan_id": opt["plan_id"],
                        "strategy": "optimized",
                        "idempotency_key": "e2e-demo-apply-001",
                    },
                )
                ap = r_apply.json()
                log["step10_applied"] = r_apply.status_code == 200
                log["step11_after_apply_unserved"] = ap["summary"]["total_unserved_customers"]
                log["step11_after_apply_health"] = ap["summary"]["network_health_score"]
                log["step11_after_apply_cust_avail"] = ap["summary"]["customer_service_availability_pct"]
                log["step11_after_apply_tower_avail"] = ap["summary"]["tower_availability_pct"]
                log["step11_redistributed"] = ap["summary"]["total_redistributed_users"]

                # 12. Resume simulation
                r_res = await client.post("/api/simulation/control", json={"action": "resume"})
                log["step12_resumed"] = r_res.json()["is_running"]

                # 13. Confirm recovery history persisted
                r_hist = await client.get("/api/recovery/history?all_runs=true")
                log["step13_history_count"] = r_hist.json()["count"]
                log["step13_first_plan_id"] = r_hist.json()["items"][0]["plan_id"]
    finally:
        proc1.terminate()
        try:
            proc1.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc1.kill()

    # 14. Restart server against SAME SQLite DB & verify historical data persists
    proc2 = _start_server(port, db_path)
    try:
        health2 = _wait_health(base_http)
        async with httpx.AsyncClient(base_url=base_http, timeout=10.0) as client:
            r_hist2 = await client.get("/api/recovery/history?all_runs=true")
            r_incs2 = await client.get("/api/incidents?all_runs=true")
            log["step14_new_run_id"] = health2["run_id"]
            log["step14_old_run_id"] = health1["run_id"]
            log["step14_persisted_recoveries"] = r_hist2.json()["count"]
            log["step14_persisted_incidents"] = r_incs2.json()["count"]
    finally:
        proc2.terminate()
        try:
            proc2.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc2.kill()

    return log


def main() -> None:
    port = _free_port()
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "e2e_demo.db"
        log = asyncio.run(_run_demo(port, db_path))

    print(json.dumps(log, indent=2))
    lines = [
        "# Phase 6 Validation Report — End-to-End Backend Demonstration",
        "",
        "> Generated automatically by `backend/scripts/run_phase6_e2e_demo.py` against a live uvicorn FastAPI server using a temporary SQLite WAL database. All responses are actual runtime outputs.",
        "",
        "## Live 14-Step Workflow Results",
        "",
        f"1. **Server Startup & Health:** `status={log['health_initial']['status']}`, `ml_model_loaded={log['health_initial']['ml_model_loaded']}`, `database_connected={log['health_initial']['database_connected']}`, initial `run_id={log['health_initial']['run_id']}`.",
        f"2. **Start Simulation:** `is_running={log['step1_start_status']}`.",
        f"3. **Retrieve All Towers:** `{log['step2_tower_count']}` towers returned by `GET /api/towers`.",
        f"4. **WebSocket Initial Snapshot:** received `type={log['step3_ws_init_type']}`.",
        f"5. **WebSocket Live Frame:** received `type={log['step4_ws_live_type']}` at `tick={log['step4_ws_live_tick']}`.",
        f"6. **Inject `multi_tower_failure` (`TWR-001, TWR-002`):** unserved `{log['step5_before_apply_unserved']}`, health `{log['step5_before_apply_health']}`, tower availability `{log['step5_before_apply_tower_avail']}%`.",
        f"7. **Observe Active Incidents:** `{log['step6_active_incidents']}` active; sample cause `{log['step6_sample_cause']}` (`confirmation_status={log['step6_sample_confirm']}`).",
        f"8. **Pause Simulation:** `paused={log['step7_paused']}`.",
        f"9. **Recovery Preview & Comparison:** `plan_id={log['step8_plan_id']}`, status `{log['step8_opt_status']}` | Opt unserved `{log['step9_opt_after_unserved']}` (cost `{log['step9_opt_cost']}`) vs Greedy unserved `{log['step9_grd_after_unserved']}` (cost `{log['step9_grd_cost']}`) — *{log['step9_outcome']}*.",
        f"10. **Apply Recovery Plan:** `applied={log['step10_applied']}`.",
        f"11. **Updated Customer Metrics:** unserved `{log['step11_after_apply_unserved']}`, redistributed `{log['step11_redistributed']}`, health `{log['step11_after_apply_health']}`, customer availability `{log['step11_after_apply_cust_avail']}%`, tower availability `{log['step11_after_apply_tower_avail']}%`.",
        f"12. **Resume Simulation:** `is_running={log['step12_resumed']}`.",
        f"13. **Recovery History Persisted:** `{log['step13_history_count']}` row(s) (`plan_id={log['step13_first_plan_id']}`).",
        f"14. **Restart Persistence Check:** restarted server started new run `{log['step14_new_run_id']}` (distinct from `{log['step14_old_run_id']}`) while retaining **`{log['step14_persisted_recoveries']}`** recovery event(s) and **`{log['step14_persisted_incidents']}`** incident record(s) in SQLite.",
        "",
    ]
    REPORT_OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {REPORT_OUT}")


if __name__ == "__main__":
    main()
