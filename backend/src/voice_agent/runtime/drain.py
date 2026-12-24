import asyncio
import json
import uuid
from collections.abc import Awaitable, Callable
from contextlib import suppress
from typing import Any

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError

logger = structlog.get_logger(__name__)
HandoffHandler = Callable[[str], Awaitable[None]]
HANDOFF_CMD_CHANNEL = "aegis:cmd:handoff"


class DrainController:
    def __init__(self, redis_url: str = "", command_timeout_seconds: float = 3.0) -> None:
        self._draining = False
        self._active_handlers: dict[str, HandoffHandler] = {}
        self._idle_event = asyncio.Event()
        self._idle_event.set()
        self._redis_url = redis_url.strip()
        self._command_timeout = command_timeout_seconds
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
            await pubsub.subscribe(HANDOFF_CMD_CHANNEL)
        except Exception:
            with suppress(RedisError, OSError):
                await pubsub.aclose()
            with suppress(RedisError, OSError):
                await client.aclose()
            raise
        self._redis = client
        self._pubsub = pubsub
        self._listener_task = asyncio.create_task(self._listen_commands())

    async def close(self) -> None:
        self._closing = True
        task = self._listener_task
        self._listener_task = None
        if task is not None:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        if self._pubsub is not None:
            with suppress(RedisError, OSError):
                await self._pubsub.unsubscribe(HANDOFF_CMD_CHANNEL)
                await self._pubsub.aclose()
            self._pubsub = None
        if self._redis is not None:
            with suppress(RedisError, OSError):
                await self._redis.aclose()
            self._redis = None

    async def _listen_commands(self) -> None:
        delay = 0.25
        while not self._closing and self._redis is not None:
            try:
                if self._pubsub is None:
                    pubsub = self._redis.pubsub()
                    await pubsub.subscribe(HANDOFF_CMD_CHANNEL)
                    self._pubsub = pubsub
                async for item in self._pubsub.listen():
                    if self._closing:
                        return
                    if item.get("type") != "message":
                        continue
                    delay = 0.25
                    await self._handle_remote_command(str(item.get("data", "")))
            except asyncio.CancelledError:
                raise
            except (RedisError, OSError) as exc:
                logger.warning("drain_cmd_pubsub_reconnecting", error=str(exc), retry_s=delay)
                if self._pubsub is not None:
                    with suppress(RedisError, OSError):
                        await self._pubsub.aclose()
                    self._pubsub = None
                await asyncio.sleep(delay)
                delay = min(5.0, delay * 2)

    async def _handle_remote_command(self, raw_json: str) -> bool:
        try:
            payload = json.loads(raw_json)
        except (json.JSONDecodeError, TypeError):
            return False
        if not isinstance(payload, dict):
            return False
        call_sid = str(payload.get("call_sid") or "")
        reason_code = str(payload.get("reason_code") or "supervisor_takeover")
        reply_channel = str(payload.get("reply_channel") or "")
        handler = self._active_handlers.get(call_sid)
        if handler is None:
            return False
        ok = True
        try:
            await handler(reason_code)
        except Exception as exc:
            ok = False
            logger.warning("remote_handoff_handler_failed", call_sid=call_sid, error=str(exc))
        if reply_channel and self._redis is not None:
            with suppress(RedisError, OSError):
                await self._redis.publish(
                    reply_channel, json.dumps({"ok": ok, "call_sid": call_sid})
                )
        return ok

    @property
    def is_draining(self) -> bool:
        return self._draining

    @property
    def active_count(self) -> int:
        return len(self._active_handlers)

    @property
    def active_call_sids(self) -> list[str]:
        return sorted(self._active_handlers.keys())

    def register(self, call_sid: str, force_handoff: HandoffHandler) -> None:
        self._active_handlers[call_sid] = force_handoff
        self._idle_event.clear()

    def unregister(self, call_sid: str, handler: HandoffHandler | None = None) -> None:
        if handler is not None and self._active_handlers.get(call_sid) is not handler:
            return
        self._active_handlers.pop(call_sid, None)
        if not self._active_handlers:
            self._idle_event.set()

    def start_drain(self) -> None:
        self._draining = True

    def cancel_drain(self) -> None:
        self._draining = False

    async def trigger_handoff(
        self, call_sid: str, reason_code: str = "supervisor_takeover"
    ) -> bool:
        handler = self._active_handlers.get(call_sid)
        if handler is not None:
            await handler(reason_code)
            return True
        if self._redis is None:
            return False
        reply_channel = f"aegis:cmd:handoff:reply:{uuid.uuid4().hex}"
        reply_pubsub = self._redis.pubsub()
        try:
            await reply_pubsub.subscribe(reply_channel)
            await self._redis.publish(
                HANDOFF_CMD_CHANNEL,
                json.dumps(
                    {
                        "call_sid": call_sid,
                        "reason_code": reason_code,
                        "reply_channel": reply_channel,
                    }
                ),
            )
            async with asyncio.timeout(self._command_timeout):
                async for item in reply_pubsub.listen():
                    if item.get("type") != "message":
                        continue
                    try:
                        reply = json.loads(str(item.get("data", "")))
                    except (json.JSONDecodeError, TypeError):
                        return False
                    return bool(isinstance(reply, dict) and reply.get("ok"))
        except TimeoutError:
            return False
        finally:
            with suppress(RedisError, OSError):
                await reply_pubsub.unsubscribe(reply_channel)
                await reply_pubsub.aclose()
        return False

    async def wait_or_handoff(
        self, timeout_seconds: float, handoff_timeout_seconds: float = 5.0
    ) -> int:
        """Wait for active calls to finish naturally; warm-handoff any survivors within a bounded phase."""
        self.start_drain()
        if not self._active_handlers:
            return 0
        try:
            await asyncio.wait_for(self._idle_event.wait(), timeout=timeout_seconds)
            return 0
        except TimeoutError:
            items = list(self._active_handlers.items())

            async def _invoke(handler: HandoffHandler) -> None:
                await handler("drain_deadline")

            tasks: list[asyncio.Task[None]] = [
                asyncio.create_task(_invoke(handler), name=f"drain-handoff-{sid}")
                for sid, handler in items
            ]
            try:
                done, pending = await asyncio.wait(tasks, timeout=handoff_timeout_seconds)
                for task in done:
                    if task.cancelled():
                        continue
                    exc = task.exception()
                    if exc is not None:
                        logger.warning("drain_handoff_failed", task=task.get_name(), error=str(exc))
                if pending:
                    for task in pending:
                        logger.warning("drain_handoff_timed_out", task=task.get_name())
                        task.cancel()
                    await asyncio.gather(*pending, return_exceptions=True)
            finally:
                unfinished = [t for t in tasks if not t.done()]
                for task in unfinished:
                    task.cancel()
                if unfinished:
                    await asyncio.gather(*unfinished, return_exceptions=True)
            return len(items)
