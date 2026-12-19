"""Self-healing recovery preview, atomic apply, history, and benchmark routes."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Query, Request

from app.schemas.api import RecoveryApplyRequest, RecoveryPreviewRequest
from app.services import repository as repo
from app.services.runtime import RuntimeApiError, SimulationRuntime

router = APIRouter(prefix="/api/recovery", tags=["recovery"])

BENCHMARK_REPORT_PATH = Path(__file__).resolve().parents[2] / "artifacts" / "recovery_benchmark.json"


@router.post("/preview")
async def preview_recovery(
    payload: RecoveryPreviewRequest,
    request: Request,
) -> dict[str, Any]:
    runtime: SimulationRuntime = request.app.state.runtime
    return await runtime.preview_recovery(
        allow_degraded_offload=payload.allow_degraded_offload
    )


@router.post("/apply")
async def apply_recovery(
    payload: RecoveryApplyRequest,
    request: Request,
) -> dict[str, Any]:
    runtime: SimulationRuntime = request.app.state.runtime
    return await runtime.apply_recovery(
        plan_id=payload.plan_id,
        strategy=payload.strategy,
        idempotency_key=payload.idempotency_key,
    )


@router.get("/history")
async def recovery_history(
    request: Request,
    run_id: str | None = Query(default=None),
    all_runs: bool = Query(default=True),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0, le=10_000),
) -> dict[str, Any]:
    runtime: SimulationRuntime = request.app.state.runtime
    effective_run = None if all_runs else (run_id or runtime.engine.run_id)
    items = await asyncio.to_thread(
        repo.list_recovery_events,
        runtime.db,
        run_id=effective_run,
        limit=limit,
        offset=offset,
    )
    return {
        "run_id": effective_run,
        "all_runs": all_runs,
        "limit": limit,
        "offset": offset,
        "count": len(items),
        "items": items,
    }


@router.get("/benchmark")
async def recovery_benchmark(request: Request) -> dict[str, Any]:
    runtime: SimulationRuntime = request.app.state.runtime
    return await runtime.run_benchmark_preview()


@router.get("/benchmark/report")
async def recovery_benchmark_report() -> dict[str, Any]:
    """Read-only endpoint serving the generated multi-seed recovery benchmark JSON."""
    if not BENCHMARK_REPORT_PATH.exists():
        raise RuntimeApiError(
            503,
            "benchmark_report_unavailable",
            "Recovery benchmark artifact not found. Run scripts/run_phase5_benchmark.py to generate it.",
        )
    return json.loads(BENCHMARK_REPORT_PATH.read_text(encoding="utf-8"))
