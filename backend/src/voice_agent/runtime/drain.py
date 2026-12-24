"""Graceful container drain coordinator for active WebSocket calls."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable


class DrainController:
    """Flips readiness to 503 during deploy drain while letting active calls finish or hand off."""

    def __init__(self) -> None:
        self._draining = False
        self._active_handlers: dict[str, Callable[[], Awaitable[None]]] = {}
        self._idle_event = asyncio.Event()
        self._idle_event.set()

    @property
    def is_draining(self) -> bool:
        return self._draining

    @property
    def active_count(self) -> int:
        return len(self._active_handlers)

    @property
    def active_call_sids(self) -> list[str]:
        return sorted(self._active_handlers.keys())

    def register(self, call_sid: str, force_handoff: Callable[[], Awaitable[None]]) -> None:
        self._active_handlers[call_sid] = force_handoff
        self._idle_event.clear()

    def unregister(self, call_sid: str) -> None:
        self._active_handlers.pop(call_sid, None)
        if not self._active_handlers:
            self._idle_event.set()

    def start_drain(self) -> None:
        self._draining = True

    def cancel_drain(self) -> None:
        self._draining = False

    async def trigger_handoff(self, call_sid: str) -> bool:
        handler = self._active_handlers.get(call_sid)
        if handler is None:
            return False
        await handler()
        return True

    async def wait_or_handoff(self, timeout_seconds: float) -> int:
        """Wait for active calls to finish naturally; warm-handoff any survivors at deadline."""
        self.start_drain()
        if not self._active_handlers:
            return 0
        try:
            await asyncio.wait_for(self._idle_event.wait(), timeout=timeout_seconds)
            return 0
        except TimeoutError:
            handlers = list(self._active_handlers.values())
            for handler in handlers:
                await handler()
            return len(handlers)
