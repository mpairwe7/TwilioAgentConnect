import asyncio
from datetime import UTC, datetime
from typing import Any

from fastapi import WebSocket


class OpsEventBus:
    def __init__(self, send_timeout_seconds: float = 0.5) -> None:
        self._subscribers: set[WebSocket] = set()
        self._lock = asyncio.Lock()
        self._send_timeout = send_timeout_seconds

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._subscribers.add(websocket)

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self._subscribers.discard(websocket)

    async def _send_bounded(self, ws: WebSocket, message: dict[str, Any]) -> bool:
        try:
            await asyncio.wait_for(ws.send_json(message), timeout=self._send_timeout)
            return True
        except Exception:
            return False

    async def publish(self, event_type: str, payload: dict[str, Any]) -> None:
        message = {
            "type": event_type,
            "timestamp": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "payload": payload,
        }
        async with self._lock:
            targets = list(self._subscribers)
        if not targets:
            return
        results = await asyncio.gather(
            *(self._send_bounded(ws, message) for ws in targets),
            return_exceptions=False,
        )
        stale = [ws for ws, ok in zip(targets, results, strict=True) if not ok]
        if stale:
            async with self._lock:
                for ws in stale:
                    self._subscribers.discard(ws)

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)
