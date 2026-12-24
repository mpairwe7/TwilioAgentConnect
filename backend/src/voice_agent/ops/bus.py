import asyncio
import json
from contextlib import suppress
from datetime import UTC, datetime
from typing import Any, Protocol

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError

logger = structlog.get_logger(__name__)
OPS_EVENTS_CHANNEL = "aegis:ops:events"


class SubscriberSocket(Protocol):
    async def accept(self) -> None: ...

    async def send_json(self, data: Any) -> None: ...

    async def close(self, code: int = 1000) -> None: ...


class OpsEventBus:
    def __init__(self, send_timeout_seconds: float = 0.5, redis_url: str = "") -> None:
        self._subscribers: dict[SubscriberSocket, asyncio.Event] = {}
        self._cleanup_tasks: set[asyncio.Task[None]] = set()
        self._lock = asyncio.Lock()
        self._send_timeout = send_timeout_seconds
        self._redis_url = redis_url.strip()
        self._redis: Redis | None = None
        self._pubsub: Any = None
        self._listener_task: asyncio.Task[None] | None = None
        self._closing = False

    async def start(self) -> None:
        if not self._redis_url or self._redis is not None:
            return
        self._closing = False
        client: Redis = Redis.from_url(self._redis_url, decode_responses=True)
        pubsub = client.pubsub()
        try:
            await pubsub.subscribe(OPS_EVENTS_CHANNEL)
        except Exception:
            with suppress(RedisError, OSError):
                await pubsub.aclose()
            with suppress(RedisError, OSError):
                await client.aclose()
            raise
        self._redis = client
        self._pubsub = pubsub
        self._listener_task = asyncio.create_task(self._listen_loop())

    async def close(self) -> None:
        async with self._lock:
            self._closing = True
            for evicted in self._subscribers.values():
                evicted.set()
            self._subscribers.clear()
        task = self._listener_task
        self._listener_task = None
        if task is not None:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        if self._pubsub is not None:
            with suppress(RedisError, OSError):
                await self._pubsub.unsubscribe(OPS_EVENTS_CHANNEL)
                await self._pubsub.aclose()
            self._pubsub = None
        if self._redis is not None:
            with suppress(RedisError, OSError):
                await self._redis.aclose()
            self._redis = None
        if self._cleanup_tasks:
            pending = list(self._cleanup_tasks)
            for cleanup_task in pending:
                cleanup_task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
            self._cleanup_tasks.clear()

    async def _listen_loop(self) -> None:
        delay = 0.25
        while not self._closing and self._redis is not None:
            try:
                if self._pubsub is None:
                    pubsub = self._redis.pubsub()
                    await pubsub.subscribe(OPS_EVENTS_CHANNEL)
                    self._pubsub = pubsub
                async for item in self._pubsub.listen():
                    if self._closing:
                        return
                    if item.get("type") != "message":
                        continue
                    delay = 0.25
                    await self._handle_remote_message(str(item.get("data", "")))
            except asyncio.CancelledError:
                raise
            except (RedisError, OSError) as exc:
                logger.warning("ops_bus_pubsub_reconnecting", error=str(exc), retry_s=delay)
                if self._pubsub is not None:
                    with suppress(RedisError, OSError):
                        await self._pubsub.aclose()
                    self._pubsub = None
                await asyncio.sleep(delay)
                delay = min(5.0, delay * 2)

    async def _handle_remote_message(self, raw_json: str) -> None:
        try:
            message = json.loads(raw_json)
        except (json.JSONDecodeError, TypeError):
            return
        if isinstance(message, dict):
            await self._deliver_local(message)

    async def connect(self, websocket: SubscriberSocket) -> asyncio.Event:
        await websocket.accept()
        evicted = asyncio.Event()
        async with self._lock:
            self._subscribers[websocket] = evicted
        return evicted

    async def disconnect(self, websocket: SubscriberSocket) -> None:
        async with self._lock:
            self._subscribers.pop(websocket, None)

    async def _send_bounded(self, ws: SubscriberSocket, message: dict[str, Any]) -> bool:
        try:
            await asyncio.wait_for(ws.send_json(message), timeout=self._send_timeout)
            return True
        except Exception:
            return False

    async def _close_bounded(self, ws: SubscriberSocket) -> None:
        with suppress(Exception):
            await asyncio.wait_for(ws.close(code=1011), timeout=self._send_timeout)

    async def _close_stale(self, sockets: list[SubscriberSocket]) -> None:
        await asyncio.gather(
            *(self._close_bounded(ws) for ws in sockets),
            return_exceptions=False,
        )

    async def _deliver_local(self, message: dict[str, Any]) -> None:
        async with self._lock:
            targets = list(self._subscribers.keys())
        if not targets:
            return
        results = await asyncio.gather(
            *(self._send_bounded(ws, message) for ws in targets),
            return_exceptions=False,
        )
        stale = [ws for ws, ok in zip(targets, results, strict=True) if not ok]
        if stale:
            evicted_sockets: list[SubscriberSocket] = []
            async with self._lock:
                for ws in stale:
                    evicted = self._subscribers.pop(ws, None)
                    if evicted is not None:
                        evicted.set()
                        evicted_sockets.append(ws)
                closing = self._closing
            if not evicted_sockets or closing:
                return
            cleanup_task = asyncio.create_task(self._close_stale(evicted_sockets))
            self._cleanup_tasks.add(cleanup_task)
            cleanup_task.add_done_callback(self._cleanup_tasks.discard)
            await asyncio.shield(cleanup_task)

    async def publish(self, event_type: str, payload: dict[str, Any]) -> None:
        message = {
            "type": event_type,
            "timestamp": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "payload": payload,
        }
        listener_alive = self._listener_task is not None and not self._listener_task.done()
        if self._redis is not None and listener_alive:
            try:
                await asyncio.wait_for(
                    self._redis.publish(OPS_EVENTS_CHANNEL, json.dumps(message)),
                    timeout=self._send_timeout,
                )
                return
            except (RedisError, OSError, TimeoutError) as exc:
                logger.warning("ops_bus_redis_publish_failed", error=str(exc))
        await self._deliver_local(message)

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)
