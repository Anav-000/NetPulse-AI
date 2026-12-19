"""Bounded, non-blocking WebSocket connection manager for live telemetry fan-out."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import logging
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger("netpulse.ws")


@dataclass
class _ClientChannel:
    websocket: WebSocket
    queue: asyncio.Queue[dict[str, Any] | None]
    sender_task: asyncio.Task[None] | None = None


class WebSocketManager:
    """Broadcasts JSON frames to multiple clients with bounded queues.

    Slow clients never block the simulation tick loop: when a client's outbound
    queue is full, the oldest queued update is dropped to keep the latest state.
    """

    def __init__(self, *, max_queue_size: int = 8, send_timeout_s: float = 1.0) -> None:
        self._max_queue_size = max(1, max_queue_size)
        self._send_timeout_s = max(0.1, send_timeout_s)
        self._clients: dict[int, _ClientChannel] = {}
        self._closed = False

    @property
    def client_count(self) -> int:
        return len(self._clients)

    async def connect(
        self,
        websocket: WebSocket,
        initial_message: dict[str, Any],
    ) -> int:
        """Accept client, send initial snapshot, and start dedicated sender task."""
        await websocket.accept()
        client_id = id(websocket)
        queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue(
            maxsize=self._max_queue_size
        )
        channel = _ClientChannel(websocket=websocket, queue=queue)
        self._clients[client_id] = channel

        # Deliver initial full snapshot immediately.
        await asyncio.wait_for(
            websocket.send_json(initial_message),
            timeout=self._send_timeout_s,
        )
        channel.sender_task = asyncio.create_task(
            self._sender_loop(client_id, channel),
            name=f"ws-sender-{client_id}",
        )
        logger.info("WebSocket client connected (total=%d)", len(self._clients))
        return client_id

    async def _sender_loop(self, client_id: int, channel: _ClientChannel) -> None:
        try:
            while True:
                msg = await channel.queue.get()
                if msg is None:
                    break
                await asyncio.wait_for(
                    channel.websocket.send_json(msg),
                    timeout=self._send_timeout_s,
                )
        except (asyncio.CancelledError, Exception) as exc:
            if not isinstance(exc, asyncio.CancelledError):
                logger.info("WebSocket client %s disconnected (%s)", client_id, type(exc).__name__)
        finally:
            await self.disconnect(client_id)

    async def disconnect(self, client_id: int) -> None:
        channel = self._clients.pop(client_id, None)
        if channel is None:
            return
        task = channel.sender_task
        if task is not None and task is not asyncio.current_task() and not task.done():
            task.cancel()
        try:
            await channel.websocket.close()
        except Exception:
            pass
        logger.info("WebSocket client cleaned up (remaining=%d)", len(self._clients))

    def broadcast(self, message: dict[str, Any]) -> None:
        """Non-blocking fan-out into each client's bounded queue."""
        if self._closed or not self._clients:
            return
        for client_id, channel in list(self._clients.items()):
            if channel.queue.full():
                try:
                    # Drop oldest frame so client stays caught up with latest state.
                    channel.queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                channel.queue.put_nowait(message)
            except asyncio.QueueFull:
                logger.warning("Dropping WebSocket frame for saturated client %s", client_id)

    async def shutdown(self) -> None:
        """Gracefully close all active WebSocket connections."""
        self._closed = True
        for client_id, channel in list(self._clients.items()):
            try:
                channel.queue.put_nowait(None)
            except asyncio.QueueFull:
                pass
            if channel.sender_task is not None and not channel.sender_task.done():
                channel.sender_task.cancel()
            try:
                await channel.websocket.close(code=1001, reason="Server shutting down")
            except Exception:
                pass
            self._clients.pop(client_id, None)
