"""Live telemetry WebSocket endpoint (`WS /ws/telemetry`)."""

from __future__ import annotations

import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.services.runtime import SimulationRuntime

router = APIRouter(tags=["websocket"])
logger = logging.getLogger("netpulse.ws")


@router.websocket("/ws/telemetry")
async def telemetry_ws(websocket: WebSocket) -> None:
    runtime: SimulationRuntime = websocket.app.state.runtime
    initial = runtime.build_ws_message("snapshot")
    client_id = await runtime.ws.connect(websocket, initial)
    try:
        while True:
            # Clients can send simple ping/resync messages.
            data = await websocket.receive_text()
            if data.strip().lower() == "resync":
                await websocket.send_json(runtime.build_ws_message("snapshot"))
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.debug("WebSocket receive loop closed (%s)", type(exc).__name__)
    finally:
        await runtime.ws.disconnect(client_id)
