import json
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx
import structlog

from voice_agent.config import Settings
from voice_agent.security.redaction import PIIRedactor
from voice_agent.stores.durable import DurableStore

logger = structlog.get_logger(__name__)


def _matches_caller(conv: dict[str, Any], caller_phone: str, customer_id: str | None) -> bool:
    raw_attrs = conv.get("attributes")
    if not raw_attrs:
        return False
    try:
        attrs = json.loads(raw_attrs) if isinstance(raw_attrs, str) else raw_attrs
    except (json.JSONDecodeError, TypeError):
        return False
    if not isinstance(attrs, dict):
        return False
    if customer_id and str(attrs.get("customer_id", "")) == customer_id:
        return True
    if caller_phone and str(attrs.get("caller_phone", "")) == caller_phone:
        return True
    return False


@dataclass(frozen=True)
class CallerMemoryContext:
    caller_phone: str
    entries: list[dict[str, Any]] = field(default_factory=list)
    source: str = "local"
    degraded: bool = False

    def prompt_summary(self) -> str:
        if not self.entries:
            return "No prior cross-channel fraud observations."
        lines = [
            f"- [{e.get('channel', 'voice')}] {e.get('summary', '')}" for e in self.entries[:5]
        ]
        return "\n".join(lines)


class ConversationMemoryClient(Protocol):
    async def load_context(
        self, caller_phone: str, customer_id: str | None = None
    ) -> CallerMemoryContext: ...

    async def append_observation(
        self,
        caller_phone: str,
        summary: str,
        *,
        customer_id: str | None = None,
        channel: str = "voice",
        tags: list[str] | None = None,
    ) -> dict[str, Any]: ...


class LocalCanonicalMemoryClient:
    def __init__(self, durable: DurableStore) -> None:
        self._durable = durable

    async def load_context(
        self, caller_phone: str, customer_id: str | None = None
    ) -> CallerMemoryContext:
        entries = await self._durable.list_memory(caller_phone)
        return CallerMemoryContext(caller_phone=caller_phone, entries=entries, source="local")

    async def append_observation(
        self,
        caller_phone: str,
        summary: str,
        *,
        customer_id: str | None = None,
        channel: str = "voice",
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        safe_summary = PIIRedactor.redact(summary).text
        return await self._durable.append_memory(
            caller_phone=caller_phone,
            summary=safe_summary,
            customer_id=customer_id,
            channel=channel,
            tags=tags or [],
        )


class TwilioConversationMemoryClient:
    def __init__(
        self,
        account_sid: str,
        auth_token: str,
        service_sid: str,
        fallback: LocalCanonicalMemoryClient,
        timeout_seconds: float = 0.6,
    ) -> None:
        self._account_sid = account_sid
        self._auth_token = auth_token
        self._service_sid = service_sid
        self._fallback = fallback
        self._timeout = timeout_seconds

    async def load_context(
        self, caller_phone: str, customer_id: str | None = None
    ) -> CallerMemoryContext:
        url = f"https://conversations.twilio.com/v1/Services/{self._service_sid}/Conversations"
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.get(
                    url,
                    auth=(self._account_sid, self._auth_token),
                    params={"PageSize": 5},
                )
                resp.raise_for_status()
                body = resp.json()
            remote_entries = [
                {
                    "memory_id": str(c.get("sid", "")),
                    "customer_id": customer_id,
                    "caller_masked": PIIRedactor.redact_phone(caller_phone),
                    "channel": "twilio_conversations",
                    "summary": PIIRedactor.redact(
                        str(c.get("friendly_name") or c.get("unique_name") or "Conversation record")
                    ).text,
                    "tags": ["twilio_memory"],
                    "created_at": str(c.get("date_updated") or c.get("date_created") or ""),
                }
                for c in body.get("conversations", [])
                if isinstance(c, dict) and _matches_caller(c, caller_phone, customer_id)
            ]
            local = await self._fallback.load_context(caller_phone, customer_id)
            return CallerMemoryContext(
                caller_phone=caller_phone,
                entries=[*remote_entries, *local.entries],
                source="twilio_memory",
                degraded=False,
            )
        except httpx.HTTPError as exc:
            logger.warning("twilio_memory_load_failed", error=str(exc))
            local = await self._fallback.load_context(caller_phone, customer_id)
            return CallerMemoryContext(
                caller_phone=caller_phone,
                entries=local.entries,
                source="local_fallback",
                degraded=True,
            )

    async def append_observation(
        self,
        caller_phone: str,
        summary: str,
        *,
        customer_id: str | None = None,
        channel: str = "voice",
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        return await self._fallback.append_observation(
            caller_phone,
            summary,
            customer_id=customer_id,
            channel=channel,
            tags=tags,
        )


def create_memory_client(settings: Settings, durable: DurableStore) -> ConversationMemoryClient:
    local = LocalCanonicalMemoryClient(durable)
    if settings.twilio_configured and settings.twilio_conversation_service_sid:
        return TwilioConversationMemoryClient(
            account_sid=settings.twilio_account_sid,
            auth_token=settings.twilio_auth_token,
            service_sid=settings.twilio_conversation_service_sid,
            fallback=local,
        )
    return local
