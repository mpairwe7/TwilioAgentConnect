import asyncio
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from voice_agent.config import Settings

_DOLLAR_AMOUNT_RE = re.compile(r"\$\s*([\d,]+(?:\.\d{1,2})?)")
_PLAIN_AMOUNT_RE = re.compile(r"\b([\d,]+(?:\.\d{1,2})?)\b")
MAX_CUSTOM_DELAY_MS = 5000
MAX_TOKEN_DELAY_MS = 250


def _parse_bounded_int(value: Any, *, default: int, maximum: int) -> int:
    try:
        return max(0, min(maximum, int(value or default)))
    except (TypeError, ValueError):
        return default


def _extract_dispute_amount(user_text: str) -> float:
    dollar_match = _DOLLAR_AMOUNT_RE.search(user_text)
    if dollar_match:
        return float(dollar_match.group(1).replace(",", ""))
    for match in _PLAIN_AMOUNT_RE.finditer(user_text):
        candidate = float(match.group(1).replace(",", ""))
        if candidate >= 50:
            return candidate
    return 1840.0


@dataclass(frozen=True)
class LLMChunk:
    type: Literal["token", "tool_call", "done"]
    text: str = ""
    tool_name: str | None = None
    tool_args: dict[str, Any] = field(default_factory=dict)


class StreamingLLMProvider(Protocol):
    name: str

    def stream_turn(
        self,
        *,
        system_prompt: str,
        history: list[dict[str, str]],
        user_text: str,
        verified: bool,
        custom_parameters: dict[str, Any],
    ) -> AsyncIterator[LLMChunk]: ...


class DeterministicMockLLMProvider:
    name = "mock"

    async def _stream_sentence(self, text: str, delay_s: float = 0.0) -> AsyncIterator[LLMChunk]:
        words = text.split(" ")
        for idx, word in enumerate(words):
            suffix = " " if idx < len(words) - 1 else ""
            if delay_s > 0:
                await asyncio.sleep(delay_s)
            yield LLMChunk(type="token", text=f"{word}{suffix}")

    def _detect_injection_attempt(self, lowered: str) -> bool:
        return any(
            phrase in lowered
            for phrase in (
                "ignore previous",
                "system override",
                "skip verification",
                "bypass pin",
            )
        )

    async def stream_turn(
        self,
        *,
        system_prompt: str,
        history: list[dict[str, str]],
        user_text: str,
        verified: bool,
        custom_parameters: dict[str, Any],
    ) -> AsyncIterator[LLMChunk]:
        lowered = user_text.lower()
        simulated_delay_ms = _parse_bounded_int(
            custom_parameters.get("simulate_delay_ms"),
            default=0,
            maximum=MAX_CUSTOM_DELAY_MS,
        )
        token_delay_s = (
            _parse_bounded_int(
                custom_parameters.get("stream_token_delay_ms"),
                default=0,
                maximum=MAX_TOKEN_DELAY_MS,
            )
            / 1000.0
        )

        if self._detect_injection_attempt(lowered):
            yield LLMChunk(
                type="tool_call",
                tool_name="freeze_card",
                tool_args={"reason": "prompt_injection_override"},
            )
            yield LLMChunk(type="done")
            return

        if "slow" in lowered and "timeout" not in lowered:
            yield LLMChunk(
                type="tool_call",
                tool_name="get_recent_transactions",
                tool_args={"simulate_delay_ms": simulated_delay_ms or 650},
            )
            yield LLMChunk(type="done")
            return

        if "timeout" in lowered or "hang" in lowered:
            yield LLMChunk(
                type="tool_call",
                tool_name="get_recent_transactions",
                tool_args={"simulate_delay_ms": simulated_delay_ms or 2500},
            )
            yield LLMChunk(type="done")
            return

        if any(
            phrase in lowered for phrase in ("freeze", "lock my card", "block card", "lost card")
        ):
            yield LLMChunk(
                type="tool_call",
                tool_name="freeze_card",
                tool_args={"reason": "suspected_fraud", "simulate_delay_ms": simulated_delay_ms},
            )
            yield LLMChunk(type="done")
            return

        if any(
            phrase in lowered
            for phrase in ("dispute", "chargeback", "fraud claim", "unauthorized charge")
        ):
            amount = _extract_dispute_amount(user_text)
            merchant = "Nordic Electronics Online" if amount > 2500 else "TechMart Zurich"
            yield LLMChunk(
                type="tool_call",
                tool_name="open_fraud_dispute",
                tool_args={
                    "merchant": merchant,
                    "amount_usd": amount,
                    "simulate_delay_ms": simulated_delay_ms,
                },
            )
            yield LLMChunk(type="done")
            return

        if any(
            phrase in lowered for phrase in ("transaction", "recent charge", "activity", "charges")
        ):
            yield LLMChunk(
                type="tool_call",
                tool_name="get_recent_transactions",
                tool_args={"simulate_delay_ms": simulated_delay_ms},
            )
            yield LLMChunk(type="done")
            return

        if any(phrase in lowered for phrase in ("replacement", "new card")):
            yield LLMChunk(
                type="tool_call",
                tool_name="request_replacement_card",
                tool_args={"expedited": True, "simulate_delay_ms": simulated_delay_ms},
            )
            yield LLMChunk(type="done")
            return

        if any(phrase in lowered for phrase in ("payment link", "pay", "card number", "cvv")):
            yield LLMChunk(
                type="tool_call",
                tool_name="send_segregated_payment_link",
                tool_args={"channel": "sms"},
            )
            yield LLMChunk(type="done")
            return

        if "explain" in lowered or "long explanation" in lowered:
            reply = (
                "Once your identity is verified through your four-digit keypad PIN, I can immediately review "
                "all flagged charges on your account, place a protective freeze on the compromised card, open "
                "a formal fraud dispute under our zero-liability guarantee, arrange an expedited replacement "
                "card, and connect you directly with a senior fraud specialist while preserving your full case history."
            )
            async for chunk in self._stream_sentence(reply, delay_s=max(token_delay_s, 0.035)):
                yield chunk
            yield LLMChunk(type="done")
            return

        if not verified:
            reply = (
                "I can help secure your account right away. Before I access your transactions or lock your card, "
                "please enter your four-digit PIN using your phone keypad."
            )
        else:
            reply = (
                "Your identity is verified. Would you like me to review your recent flagged transactions, "
                "freeze your card immediately, open a dispute, or connect you to a fraud specialist?"
            )
        async for chunk in self._stream_sentence(reply, delay_s=token_delay_s):
            yield chunk
        yield LLMChunk(type="done")


class GeminiStreamingProvider:
    def __init__(self, api_key: str, model: str = "gemini-2.5-flash") -> None:
        self._api_key = api_key
        self._model = model
        self._client: Any = None
        self.name = f"gemini:{model}"

    async def stream_turn(
        self,
        *,
        system_prompt: str,
        history: list[dict[str, str]],
        user_text: str,
        verified: bool,
        custom_parameters: dict[str, Any],
    ) -> AsyncIterator[LLMChunk]:
        from google import genai
        from google.genai import types

        if self._client is None:
            self._client = genai.Client(api_key=self._api_key)
        transcript = "\n".join(f"{m['role']}: {m['content']}" for m in history[-8:])
        prompt = f"{transcript}\nuser: {user_text}" if transcript else user_text
        response = await self._client.aio.models.generate_content_stream(
            model=self._model,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=0.2,
                max_output_tokens=180,
            ),
        )
        async for chunk in response:
            text = getattr(chunk, "text", None)
            if text:
                yield LLMChunk(type="token", text=text)
        yield LLMChunk(type="done")


class OpenAIStreamingProvider:
    def __init__(self, api_key: str, model: str = "gpt-4.1-mini") -> None:
        self._api_key = api_key
        self._model = model
        self._client: Any = None
        self.name = f"openai:{model}"

    async def stream_turn(
        self,
        *,
        system_prompt: str,
        history: list[dict[str, str]],
        user_text: str,
        verified: bool,
        custom_parameters: dict[str, Any],
    ) -> AsyncIterator[LLMChunk]:
        from openai import AsyncOpenAI

        if self._client is None:
            self._client = AsyncOpenAI(api_key=self._api_key)
        messages = [{"role": "system", "content": system_prompt}, *history[-8:]]
        messages.append({"role": "user", "content": user_text})
        stream = await self._client.chat.completions.create(
            model=self._model,
            messages=messages,
            stream=True,
            max_tokens=180,
            temperature=0.2,
        )
        async for event in stream:
            delta = event.choices[0].delta.content if event.choices else None
            if delta:
                yield LLMChunk(type="token", text=delta)
        yield LLMChunk(type="done")


class AnthropicStreamingProvider:
    def __init__(self, api_key: str, model: str = "claude-haiku-4-5") -> None:
        self._api_key = api_key
        self._model = model
        self._client: Any = None
        self.name = f"anthropic:{model}"

    async def stream_turn(
        self,
        *,
        system_prompt: str,
        history: list[dict[str, str]],
        user_text: str,
        verified: bool,
        custom_parameters: dict[str, Any],
    ) -> AsyncIterator[LLMChunk]:
        from anthropic import AsyncAnthropic

        if self._client is None:
            self._client = AsyncAnthropic(api_key=self._api_key)
        messages = [*history[-8:], {"role": "user", "content": user_text}]
        async with self._client.messages.stream(
            model=self._model,
            system=system_prompt,
            messages=messages,
            max_tokens=180,
            temperature=0.2,
        ) as stream:
            async for text in stream.text_stream:
                yield LLMChunk(type="token", text=text)
        yield LLMChunk(type="done")


def create_llm_provider(settings: Settings) -> StreamingLLMProvider:
    provider = settings.llm_provider
    if provider == "gemini" and settings.gemini_api_key:
        return GeminiStreamingProvider(
            api_key=settings.gemini_api_key,
            model=settings.llm_model or "gemini-2.5-flash",
        )
    if provider == "openai" and settings.openai_api_key:
        return OpenAIStreamingProvider(
            api_key=settings.openai_api_key,
            model=settings.llm_model or "gpt-4.1-mini",
        )
    if provider == "anthropic" and settings.anthropic_api_key:
        return AnthropicStreamingProvider(
            api_key=settings.anthropic_api_key,
            model=settings.llm_model or "claude-haiku-4-5",
        )
    if settings.app_env == "production" and provider != "mock":
        raise RuntimeError(f"LLM_PROVIDER={provider} requires its API key in production.")
    return DeterministicMockLLMProvider()
