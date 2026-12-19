"""Simulation controls and failure scenario injection REST routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from app.schemas.api import (
    ScenarioClearRequest,
    ScenarioInjectRequest,
    SimulationControlRequest,
    SimulationStatusDto,
)
from app.services.runtime import SimulationRuntime
from app.simulation import ALL_SCENARIO_TYPES, default_targets_for_scenario

router = APIRouter(prefix="/api", tags=["simulation"])

SCENARIO_DESCRIPTIONS: dict[str, str] = {
    "congestion": "Gradual sustained demand surge pushing target tower(s) into queueing congestion.",
    "tower_outage": "Complete tower hardware/power outage serving zero customers (unavailable KPIs).",
    "traffic_spike": "Sudden burst traffic surge simulating a transient high-demand event.",
    "backhaul_degradation": "Transport link delay/loss spike at moderate radio load and healthy RSRP.",
    "signal_interference": "RF interference causing sharp RSRP drop, elevated packet loss, and lower throughput.",
    "multi_tower_failure": "Simultaneous outage across 2 or more towers creating shared-neighbor contention.",
}


@router.get("/scenarios")
async def list_scenarios(request: Request) -> dict[str, Any]:
    runtime: SimulationRuntime = request.app.state.runtime
    topo = runtime.engine.topology
    catalog = [
        {
            "scenario_type": stype,
            "description": SCENARIO_DESCRIPTIONS[stype],
            "default_targets": list(default_targets_for_scenario(topo, stype)),
            "default_severity": 1.0 if stype in ("tower_outage", "multi_tower_failure") else 0.85,
            "default_duration_ticks": 12,
        }
        for stype in ALL_SCENARIO_TYPES
    ]
    return {"scenarios": catalog}


@router.get("/simulation/status", response_model=SimulationStatusDto)
async def simulation_status(request: Request) -> dict[str, Any]:
    runtime: SimulationRuntime = request.app.state.runtime
    return runtime.get_simulation_status()


@router.post("/simulation/control", response_model=SimulationStatusDto)
async def simulation_control(
    payload: SimulationControlRequest,
    request: Request,
) -> dict[str, Any]:
    runtime: SimulationRuntime = request.app.state.runtime
    return await runtime.control(
        action=payload.action,
        seed=payload.seed,
        tick_interval_ms=payload.tick_interval_ms,
    )


@router.post("/simulation/scenario")
async def inject_scenario(
    payload: ScenarioInjectRequest,
    request: Request,
) -> dict[str, Any]:
    runtime: SimulationRuntime = request.app.state.runtime
    return await runtime.inject_scenario(
        scenario_type=payload.scenario_type,
        target_tower_ids=payload.target_tower_ids,
        severity=payload.severity,
        duration_ticks=payload.duration_ticks,
        start_tick=payload.start_tick,
    )


@router.post("/simulation/scenario/clear")
async def clear_scenario(
    payload: ScenarioClearRequest,
    request: Request,
) -> dict[str, Any]:
    runtime: SimulationRuntime = request.app.state.runtime
    return await runtime.clear_scenarios(scenario_id=payload.scenario_id)
