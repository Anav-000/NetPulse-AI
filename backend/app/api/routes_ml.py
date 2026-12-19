"""ML evaluation metadata route (read-only; never retrains on request)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from app.services.runtime import ML_REGENERATE_COMMAND, RuntimeApiError, SimulationRuntime

router = APIRouter(prefix="/api/ml", tags=["ml"])


@router.get("/evaluation")
async def get_ml_evaluation(request: Request) -> dict[str, Any]:
    runtime: SimulationRuntime = request.app.state.runtime
    if runtime.ml_eval_report is None:
        raise RuntimeApiError(
            503,
            "ml_evaluation_unavailable",
            "ML evaluation report is missing. Regenerate offline with the documented command.",
            details={"regenerate_command": ML_REGENERATE_COMMAND, "ml_status": runtime.ml_status},
        )
    return {
        "ml_status": runtime.ml_status,
        "ml_model_loaded": runtime.detector is not None,
        "regenerate_command": ML_REGENERATE_COMMAND,
        "report": runtime.ml_eval_report,
    }
