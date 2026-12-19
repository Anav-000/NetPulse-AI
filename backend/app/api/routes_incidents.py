"""Incident management and probable root-cause evidence REST routes."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Query, Request

from app.services import repository as repo
from app.services.runtime import RuntimeApiError, SimulationRuntime

router = APIRouter(prefix="/api/incidents", tags=["incidents"])


@router.get("")
async def list_incidents(
    request: Request,
    status: str = Query(default="all", pattern="^(all|active|recovered|resolved)$"),
    severity: str | None = Query(default=None, pattern="^(low|medium|high|critical)$"),
    run_id: str | None = Query(default=None),
    all_runs: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0, le=10_000),
) -> dict[str, Any]:
    runtime: SimulationRuntime = request.app.state.runtime
    effective_run = None if all_runs else (run_id or runtime.engine.run_id)
    items = await asyncio.to_thread(
        repo.list_incidents_from_db,
        runtime.db,
        run_id=effective_run,
        status=status,
        severity=severity,
        limit=limit,
        offset=offset,
    )
    return {
        "run_id": effective_run,
        "all_runs": all_runs,
        "status_filter": status,
        "severity_filter": severity,
        "limit": limit,
        "offset": offset,
        "count": len(items),
        "items": items,
    }


@router.get("/{incident_id}")
async def get_incident(
    incident_id: str,
    request: Request,
    run_id: str | None = Query(default=None),
) -> dict[str, Any]:
    runtime: SimulationRuntime = request.app.state.runtime
    item = await asyncio.to_thread(
        repo.get_incident_from_db,
        runtime.db,
        incident_id,
        run_id=run_id,
    )
    if item is None:
        raise RuntimeApiError(404, "incident_not_found", f"Unknown incident_id: {incident_id}")
    return item
