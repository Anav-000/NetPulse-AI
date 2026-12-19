"""System health route."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import time

from fastapi import APIRouter, Request

from app.schemas.api import HealthResponseDto
from app.services import repository as repo
from app.services.runtime import ML_REGENERATE_COMMAND, SimulationRuntime

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health", response_model=HealthResponseDto)
async def health_check(request: Request) -> HealthResponseDto:
    runtime: SimulationRuntime = request.app.state.runtime
    started_at: float | None = getattr(request.app.state, "started_at", None)
    uptime = round(time.monotonic() - started_at, 3) if started_at is not None else 0.0
    db_ok = await asyncio.to_thread(repo.check_db_connectivity, runtime.db)
    status = "ok" if (db_ok and runtime.detector is not None) else "degraded"
    if db_ok and runtime.detector is None:
        regen_cmd: str | None = ML_REGENERATE_COMMAND
    else:
        regen_cmd = None
    return HealthResponseDto(
        status=status,
        app_name=runtime.settings.app_name,
        version=runtime.settings.app_version,
        environment=runtime.settings.app_env,
        simulation_mode="synthetic",
        default_seed=runtime.settings.simulation_seed,
        run_id=runtime.engine.run_id,
        tick=runtime.engine.tick,
        state_version=runtime.engine.state_version,
        simulation_running=runtime.get_simulation_status()["is_running"],
        database_connected=db_ok,
        ml_model_loaded=runtime.detector is not None,
        ml_status=runtime.ml_status,
        ml_regenerate_command=regen_cmd,
        uptime_seconds=uptime,
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
