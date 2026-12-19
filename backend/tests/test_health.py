"""Smoke tests for the FastAPI health endpoint (updated for Phase 6 runtime)."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_health_endpoint_returns_ok(tmp_path: Path) -> None:
    db_path = tmp_path / "health.db"
    app = create_app(
        Settings(
            app_env="test",
            simulation_seed=99,
            simulation_auto_start=False,
            database_url=f"sqlite:///{db_path.as_posix()}",
        )
    )
    with TestClient(app) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] in ("ok", "degraded")
    assert payload["app_name"] == "NetPulse AI"
    assert payload["environment"] == "test"
    assert payload["simulation_mode"] == "synthetic"
    assert payload["default_seed"] == 99
    assert payload["database_connected"] is True
    assert isinstance(payload["uptime_seconds"], (int, float))
    assert payload["uptime_seconds"] >= 0
    assert "timestamp" in payload
