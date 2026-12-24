import json
import time
from typing import Any, Protocol

from redis.asyncio import Redis

_RATE_LIMIT_LUA = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return count
"""


class HotStateStore(Protocol):
    async def get_session(self, call_sid: str) -> dict[str, Any] | None: ...

    async def save_session(
        self, call_sid: str, payload: dict[str, Any], ttl_seconds: int = 3600
    ) -> None: ...

    async def delete_session(self, call_sid: str) -> None: ...

    async def increment_rate_limit(self, key: str, window_seconds: int = 60) -> int: ...

    async def issue_ticket(self, token: str, ttl_seconds: int = 30) -> None: ...

    async def consume_ticket(self, token: str) -> bool: ...

    async def list_active_call_sids(self) -> list[str]: ...

    async def close(self) -> None: ...


class InMemoryHotStateStore:
    def __init__(self) -> None:
        self._sessions: dict[str, tuple[float, dict[str, Any]]] = {}
        self._rate_limits: dict[str, tuple[float, int]] = {}
        self._tickets: dict[str, float] = {}

    def _evict_expired(self) -> None:
        now = time.monotonic()
        expired_sessions = [sid for sid, (exp, _) in self._sessions.items() if exp <= now]
        for sid in expired_sessions:
            del self._sessions[sid]
        expired_rates = [k for k, (exp, _) in self._rate_limits.items() if exp <= now]
        for key in expired_rates:
            del self._rate_limits[key]
        expired_tickets = [t for t, exp in self._tickets.items() if exp <= now]
        for token in expired_tickets:
            del self._tickets[token]

    async def get_session(self, call_sid: str) -> dict[str, Any] | None:
        self._evict_expired()
        entry = self._sessions.get(call_sid)
        if entry is None:
            return None
        return dict(entry[1])

    async def save_session(
        self, call_sid: str, payload: dict[str, Any], ttl_seconds: int = 3600
    ) -> None:
        self._sessions[call_sid] = (time.monotonic() + ttl_seconds, dict(payload))

    async def delete_session(self, call_sid: str) -> None:
        self._sessions.pop(call_sid, None)

    async def increment_rate_limit(self, key: str, window_seconds: int = 60) -> int:
        self._evict_expired()
        now = time.monotonic()
        entry = self._rate_limits.get(key)
        if entry is None:
            self._rate_limits[key] = (now + window_seconds, 1)
            return 1
        expires_at, count = entry
        next_count = count + 1
        self._rate_limits[key] = (expires_at, next_count)
        return next_count

    async def issue_ticket(self, token: str, ttl_seconds: int = 30) -> None:
        self._evict_expired()
        self._tickets[token] = time.monotonic() + ttl_seconds

    async def consume_ticket(self, token: str) -> bool:
        self._evict_expired()
        return self._tickets.pop(token, None) is not None

    async def list_active_call_sids(self) -> list[str]:
        self._evict_expired()
        return sorted(self._sessions.keys())

    async def close(self) -> None:
        self._sessions.clear()
        self._rate_limits.clear()
        self._tickets.clear()


class RedisHotStateStore:
    SESSION_PREFIX = "aegis:session:"
    RATE_PREFIX = "aegis:ratelimit:"
    TICKET_PREFIX = "aegis:wsticket:"

    def __init__(self, redis_url: str) -> None:
        self._client: Redis = Redis.from_url(redis_url, decode_responses=True)

    async def get_session(self, call_sid: str) -> dict[str, Any] | None:
        raw = await self._client.get(f"{self.SESSION_PREFIX}{call_sid}")
        if raw is None:
            return None
        parsed: dict[str, Any] = json.loads(raw)
        return parsed

    async def save_session(
        self, call_sid: str, payload: dict[str, Any], ttl_seconds: int = 3600
    ) -> None:
        await self._client.set(
            f"{self.SESSION_PREFIX}{call_sid}",
            json.dumps(payload),
            ex=ttl_seconds,
        )

    async def delete_session(self, call_sid: str) -> None:
        await self._client.delete(f"{self.SESSION_PREFIX}{call_sid}")

    async def increment_rate_limit(self, key: str, window_seconds: int = 60) -> int:
        namespaced = f"{self.RATE_PREFIX}{key}"
        script = self._client.register_script(_RATE_LIMIT_LUA)
        result = await script(keys=[namespaced], args=[str(window_seconds)])
        return int(result)

    async def issue_ticket(self, token: str, ttl_seconds: int = 30) -> None:
        await self._client.set(f"{self.TICKET_PREFIX}{token}", "1", ex=ttl_seconds)

    async def consume_ticket(self, token: str) -> bool:
        consumed = await self._client.getdel(f"{self.TICKET_PREFIX}{token}")
        return consumed == "1"

    async def list_active_call_sids(self) -> list[str]:
        results: list[str] = []
        prefix_len = len(self.SESSION_PREFIX)
        async for key in self._client.scan_iter(match=f"{self.SESSION_PREFIX}*"):
            results.append(str(key)[prefix_len:])
        return sorted(results)

    async def close(self) -> None:
        await self._client.aclose()


def create_hot_state_store(redis_url: str) -> HotStateStore:
    if redis_url.strip():
        return RedisHotStateStore(redis_url.strip())
    return InMemoryHotStateStore()
