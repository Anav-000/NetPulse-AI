"""Integration tests for Phase 6 REST APIs, SQLite WAL persistence, and WebSockets."""

from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def _make_settings(tmp_path: Path, **overrides: object) -> Settings:
    db_file = tmp_path / "test_netpulse.db"
    defaults: dict[str, object] = {
        "app_env": "test",
        "simulation_seed": 42,
        "simulation_auto_start": False,
        "simulation_tick_interval_ms": 200,
        "database_url": f"sqlite:///{db_file.as_posix()}",
        "telemetry_retention_ticks": 10,
    }
    defaults.update(overrides)
    return Settings(**defaults)  # type: ignore[arg-type]


def test_network_topology_towers_and_404_contracts(tmp_path: Path) -> None:
    with TestClient(create_app(_make_settings(tmp_path))) as client:
        summary = client.get("/api/network/summary")
        assert summary.status_code == 200
        s = summary.json()
        assert s["total_towers"] == 30
        assert s["total_served_customers"] + s["total_unserved_customers"] == s["total_native_demand"]

        topo = client.get("/api/network/topology")
        assert topo.status_code == 200
        assert len(topo.json()["towers"]) == 30
        assert len(topo.json()["edges"]) > 30

        towers = client.get("/api/towers")
        assert towers.status_code == 200
        assert len(towers.json()) == 30

        detail = client.get("/api/towers/TWR-001")
        assert detail.status_code == 200
        assert detail.json()["tower"]["tower_id"] == "TWR-001"
        assert detail.json()["probable_diagnosis"]["confirmation_status"] == "probable_unconfirmed"

        missing = client.get("/api/towers/TWR-999")
        assert missing.status_code == 404
        assert missing.json()["error_code"] == "tower_not_found"


def test_simulation_controls_scenarios_incidents_and_pagination(tmp_path: Path) -> None:
    with TestClient(create_app(_make_settings(tmp_path))) as client:
        cat = client.get("/api/scenarios")
        assert cat.status_code == 200
        assert len(cat.json()["scenarios"]) == 6

        st = client.get("/api/simulation/status")
        assert st.status_code == 200
        assert st.json()["is_running"] is False

        # Invalid scenario rejected cleanly.
        bad = client.post(
            "/api/simulation/scenario",
            json={"scenario_type": "tower_outage", "target_tower_ids": ["TWR-999"]},
        )
        assert bad.status_code == 400
        assert bad.json()["error_code"] == "invalid_scenario"

        bad_val = client.post(
            "/api/simulation/scenario",
            json={"scenario_type": "tower_outage", "severity": 2.5},
        )
        assert bad_val.status_code == 422
        assert bad_val.json()["error_code"] == "validation_error"

        # Inject valid multi-tower failure and verify outage null metrics + incidents.
        inj = client.post(
            "/api/simulation/scenario",
            json={
                "scenario_type": "multi_tower_failure",
                "target_tower_ids": ["TWR-001", "TWR-002"],
                "severity": 1.0,
                "duration_ticks": 8,
            },
        )
        assert inj.status_code == 200
        assert inj.json()["summary"]["offline_towers"] == 2

        t1 = client.get("/api/towers/TWR-001").json()["tower"]
        assert t1["latency_ms"] is None
        assert t1["packet_loss_pct"] is None
        assert t1["served_users"] == 0

        incs = client.get("/api/incidents?status=active")
        assert incs.status_code == 200
        assert incs.json()["count"] >= 2
        inc_id = incs.json()["items"][0]["incident_id"]
        inc_detail = client.get(f"/api/incidents/{inc_id}")
        assert inc_detail.status_code == 200
        assert inc_detail.json()["confirmation_status"] == "probable_unconfirmed"

        # Step + clear + telemetry history pagination + retention check.
        for _ in range(15):
            r = client.post("/api/simulation/control", json={"action": "step"})
            assert r.status_code == 200
        hist = client.get("/api/telemetry/history?tower_id=TWR-001&limit=50")
        assert hist.status_code == 200
        # Retention ticks = 10 -> bounded count (<= 11 ticks retained for this run).
        assert hist.json()["count"] <= 12

        # Reset starts new run_id.
        old_run = client.get("/api/simulation/status").json()["run_id"]
        rst = client.post("/api/simulation/control", json={"action": "reset", "seed": 77})
        assert rst.status_code == 200
        assert rst.json()["run_id"] != old_run
        assert rst.json()["seed"] == 77
        assert rst.json()["tick"] == 0


def test_recovery_preview_apply_stale_idempotency_and_rollback(tmp_path: Path) -> None:
    with TestClient(create_app(_make_settings(tmp_path))) as client:
        # Pause & inject outage.
        client.post("/api/simulation/control", json={"action": "pause"})
        client.post(
            "/api/simulation/scenario",
            json={
                "scenario_type": "tower_outage",
                "target_tower_ids": ["TWR-007"],
                "severity": 1.0,
                "duration_ticks": 10,
            },
        )
        before_sum = client.get("/api/network/summary").json()
        assert before_sum["total_unserved_customers"] > 0

        # Non-mutating preview.
        prev = client.post("/api/recovery/preview", json={"allow_degraded_offload": True})
        assert prev.status_code == 200
        p = prev.json()
        assert p["is_simulation_paused"] is True
        after_prev_sum = client.get("/api/network/summary").json()
        assert after_prev_sum["state_version"] == before_sum["state_version"]
        assert after_prev_sum["total_unserved_customers"] == before_sum["total_unserved_customers"]

        opt_plan_id = p["optimized"]["plan_id"]
        grd_plan_id = p["greedy"]["plan_id"]

        # Exact valid apply succeeds.
        app_resp = client.post(
            "/api/recovery/apply",
            json={
                "plan_id": opt_plan_id,
                "strategy": "optimized",
                "idempotency_key": "idem-abc-123",
            },
        )
        assert app_resp.status_code == 200
        assert app_resp.json()["idempotent_replay"] is False
        assert app_resp.json()["summary"]["total_unserved_customers"] == 0

        # Identical idempotency key replay returns stored receipt cleanly.
        replay = client.post(
            "/api/recovery/apply",
            json={
                "plan_id": opt_plan_id,
                "strategy": "optimized",
                "idempotency_key": "idem-abc-123",
            },
        )
        assert replay.status_code == 200
        assert replay.json()["idempotent_replay"] is True

        # Reusing same idempotency key with DIFFERENT request -> 409 Conflict.
        conflict = client.post(
            "/api/recovery/apply",
            json={
                "plan_id": grd_plan_id,
                "strategy": "greedy",
                "idempotency_key": "idem-abc-123",
            },
        )
        assert conflict.status_code == 409
        assert conflict.json()["error_code"] == "idempotency_conflict"

        # Applying greedy plan from BEFORE apply -> 409 stale_plan!
        stale = client.post(
            "/api/recovery/apply",
            json={"plan_id": grd_plan_id, "strategy": "greedy"},
        )
        assert stale.status_code == 409
        assert stale.json()["error_code"] == "stale_plan"

        # Missing plan -> 404!
        missing = client.post(
            "/api/recovery/apply",
            json={"plan_id": "PLN-DOES-NOT-EXIST", "strategy": "optimized"},
        )
        assert missing.status_code == 404

        # Verify rollback when DB write fails during apply.
        client.post("/api/simulation/control", json={"action": "reset", "seed": 42})
        client.post(
            "/api/simulation/scenario",
            json={
                "scenario_type": "tower_outage",
                "target_tower_ids": ["TWR-007"],
                "severity": 1.0,
                "duration_ticks": 10,
            },
        )
        pre_fail_sum = client.get("/api/network/summary").json()
        prev2 = client.post("/api/recovery/preview", json={}).json()
        with patch(
            "app.services.runtime.repo.persist_recovery_event",
            side_effect=RuntimeError("simulated disk error"),
        ):
            fail_resp = client.post(
                "/api/recovery/apply",
                json={
                    "plan_id": prev2["optimized"]["plan_id"],
                    "strategy": "optimized",
                    "idempotency_key": "idem-fail-1",
                },
            )
            assert fail_resp.status_code == 500
            assert fail_resp.json()["error_code"] == "persistence_failed"

        post_fail_sum = client.get("/api/network/summary").json()
        assert post_fail_sum["total_unserved_customers"] == pre_fail_sum["total_unserved_customers"]
        assert post_fail_sum["total_redistributed_users"] == 0


def test_sqlite_persistence_survives_restart(tmp_path: Path) -> None:
    cfg = _make_settings(tmp_path)
    with TestClient(create_app(cfg)) as client1:
        client1.post(
            "/api/simulation/scenario",
            json={
                "scenario_type": "tower_outage",
                "target_tower_ids": ["TWR-007"],
                "severity": 1.0,
                "duration_ticks": 8,
            },
        )
        prev = client1.post("/api/recovery/preview", json={}).json()
        ap = client1.post(
            "/api/recovery/apply",
            json={
                "plan_id": prev["optimized"]["plan_id"],
                "strategy": "optimized",
                "idempotency_key": "persist-across-restart-1",
            },
        )
        assert ap.status_code == 200
        old_run_id = ap.json()["receipt"]["based_on_run_id"]

    # Restart brand-new app instance against the SAME SQLite file.
    with TestClient(create_app(cfg)) as client2:
        new_run_id = client2.get("/api/health").json()["run_id"]
        assert new_run_id != old_run_id

        hist = client2.get("/api/recovery/history?all_runs=true")
        assert hist.status_code == 200
        assert hist.json()["count"] == 1
        assert hist.json()["items"][0]["run_id"] == old_run_id

        incs = client2.get("/api/incidents?all_runs=true")
        assert incs.status_code == 200
        assert incs.json()["count"] >= 1


def test_missing_ml_artifact_reports_degraded_without_fake_scores(tmp_path: Path) -> None:
    cfg = _make_settings(
        tmp_path,
        ml_model_path=str(tmp_path / "missing_model.joblib"),
        ml_eval_json_path=str(tmp_path / "missing_eval.json"),
    )
    with TestClient(create_app(cfg)) as client:
        h = client.get("/api/health").json()
        assert h["status"] == "degraded"
        assert h["ml_model_loaded"] is False
        assert h["ml_status"] == "degraded_missing_artifact"
        assert h["ml_regenerate_command"] is not None

        ev = client.get("/api/ml/evaluation")
        assert ev.status_code == 503
        assert ev.json()["error_code"] == "ml_evaluation_unavailable"


def test_websocket_snapshot_live_updates_multiple_clients_and_disconnect(tmp_path: Path) -> None:
    with TestClient(create_app(_make_settings(tmp_path))) as client:
        with client.websocket_connect("/ws/telemetry") as ws1, client.websocket_connect(
            "/ws/telemetry"
        ) as ws2:
            snap1 = ws1.receive_json()
            snap2 = ws2.receive_json()
            assert snap1["type"] == "snapshot"
            assert snap1["schema_version"] == "1.0"
            assert len(snap1["towers"]) == 30
            assert snap2["type"] == "snapshot"

            # Trigger manual step -> BOTH clients receive live telemetry_update.
            r = client.post("/api/simulation/control", json={"action": "step"})
            assert r.status_code == 200

            u1 = ws1.receive_json()
            u2 = ws2.receive_json()
            assert u1["type"] == "telemetry_update"
            assert u1["tick"] == 1
            assert u2["tick"] == 1

            # Explicit resync message returns full snapshot.
            ws1.send_text("resync")
            rs = ws1.receive_json()
            assert rs["type"] == "snapshot"
            assert rs["tick"] == 1

        # After both disconnect, client count returns to zero cleanly.
        st = client.get("/api/simulation/status").json()
        assert st["connected_ws_clients"] == 0
