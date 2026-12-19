"""Network summary, topology, towers, and historical telemetry REST routes."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Query, Request

from app.schemas.api import (
    NetworkSummaryDto,
    TopologyResponseDto,
    TowerDetailResponseDto,
    TowerTelemetryDto,
)
from app.services import repository as repo
from app.services.runtime import SimulationRuntime

router = APIRouter(prefix="/api", tags=["network"])


@router.get("/network/summary", response_model=NetworkSummaryDto)
async def network_summary(request: Request) -> dict[str, Any]:
    runtime: SimulationRuntime = request.app.state.runtime
    return runtime.get_summary()


@router.get("/network/topology", response_model=TopologyResponseDto)
async def network_topology(request: Request) -> dict[str, Any]:
    runtime: SimulationRuntime = request.app.state.runtime
    return runtime.get_topology()


@router.get("/towers", response_model=list[TowerTelemetryDto])
async def list_towers(
    request: Request,
    zone: str | None = Query(default=None),
    status: str | None = Query(default=None),
) -> list[dict[str, Any]]:
    runtime: SimulationRuntime = request.app.state.runtime
    return runtime.list_towers(zone=zone, status=status)


@router.get("/towers/{tower_id}", response_model=TowerDetailResponseDto)
async def get_tower(
    tower_id: str,
    request: Request,
    history_limit: int = Query(default=40, ge=1, le=200),
) -> dict[str, Any]:
    runtime: SimulationRuntime = request.app.state.runtime
    return await runtime.get_tower_detail(tower_id, history_limit=history_limit)


@router.get("/telemetry/history")
async def get_telemetry_history(
    request: Request,
    tower_id: str | None = Query(default=None),
    run_id: str | None = Query(default=None),
    limit: int = Query(default=60, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=5000),
) -> dict[str, Any]:
    runtime: SimulationRuntime = request.app.state.runtime
    effective_run = run_id if run_id is not None else runtime.engine.run_id
    items = await asyncio.to_thread(
        repo.query_telemetry_history,
        runtime.db,
        run_id=effective_run,
        tower_id=tower_id,
        limit=limit,
        offset=offset,
    )
    return {
        "run_id": effective_run,
        "tower_id": tower_id,
        "limit": limit,
        "offset": offset,
        "count": len(items),
        "items": items,
    }
