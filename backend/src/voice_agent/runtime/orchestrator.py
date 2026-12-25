import asyncio
import hashlib
import time
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from voice_agent.config import Settings
from voice_agent.guardrails.fsm import GuardrailEngine, GuardrailState
from voice_agent.handoff.manager import HandoffManager, HandoffPacket
from voice_agent.llm.provider import StreamingLLMProvider
from voice_agent.memory.conversation_memory import CallerMemoryContext, ConversationMemoryClient
from voice_agent.ops.bus import OpsEventBus
from voice_agent.protocol import (
    ConfigUpdatedEvent,
    DtmfEvent,
    EndSessionMessage,
    ErrorEvent,
    InfoEvent,
    InterruptEvent,
    LanguageMessage,
    OutboundRelayMessage,
    PromptEvent,
    SetupEvent,
    TextTokenMessage,
)
from voice_agent.security.redaction import PIIRedactor, StreamingPIIRedactor
from voice_agent.services.twilio_trust import CallerTrustService
from voice_agent.stores.durable import DurableStore
from voice_agent.stores.hot_state import HotStateStore
from voice_agent.tac_bridge import SUPPORTED_LANGUAGES
from voice_agent.telemetry.tracing import span_context
from voice_agent.tools.runner import TimeoutToolRunner, ToolSpec, export_tool_schemas

SendMessageCallback = Callable[[OutboundRelayMessage], Awaitable[None]]

_ESCALATION_KEYWORDS = (
    "human",
    "representative",
    "live agent",
    "real person",
    "supervisor",
    "speak to someone",
    "manager",
    "transfer me",
)

_SYSTEM_PROMPT = (
    "You are Aegis Voice, a concise, calm bank fraud protection specialist speaking over a phone call. "
    "Respond in one or two short spoken sentences without markdown. Never ask callers to read card "
    "numbers, CVVs, or SSNs aloud; verification happens strictly via keypad PIN."
)


def _extract_config_updated_event(value: dict[str, Any]) -> ConfigUpdatedEvent:
    raw_session = value.get("session")
    session: dict[str, Any] = raw_session if isinstance(raw_session, dict) else {}
    lang_raw = value.get("language")
    language: str | None = None
    lang_cfg: dict[str, Any] = {}

    raw_session_lang = session.get("ttsLanguage") or session.get("transcriptionLanguage")
    if isinstance(raw_session_lang, str) and raw_session_lang:
        language = raw_session_lang

    if isinstance(lang_raw, str) and lang_raw:
        language = language or lang_raw
    elif isinstance(lang_raw, dict):
        code = lang_raw.get("code")
        if isinstance(code, str) and code:
            if language is None:
                language = code
                lang_cfg = lang_raw
            elif code == language:
                lang_cfg = lang_raw
        elif language and isinstance(lang_raw.get(language), dict):
            lang_cfg = lang_raw[language]
    elif isinstance(lang_raw, list) and language:
        for entry in lang_raw:
            if isinstance(entry, dict) and entry.get("code") == language:
                lang_cfg = entry
                break

    def _pick(key: str) -> str | None:
        raw = session.get(key) or lang_cfg.get(key) or value.get(key)
        return str(raw) if isinstance(raw, str) and raw else None

    return ConfigUpdatedEvent(
        type="config-updated",
        transcriptionProvider=_pick("transcriptionProvider"),
        ttsProvider=_pick("ttsProvider"),
        voice=_pick("voice"),
        language=language,
    )


class TurnOrchestrator:
    def __init__(
        self,
        *,
        settings: Settings,
        hot_state: HotStateStore,
        durable: DurableStore,
        memory: ConversationMemoryClient,
        trust: CallerTrustService,
        llm: StreamingLLMProvider,
        tool_runner: TimeoutToolRunner,
        tools: dict[str, ToolSpec],
        handoff_manager: HandoffManager,
        ops_bus: OpsEventBus,
        send_fn: SendMessageCallback,
    ) -> None:
        self._settings = settings
        self._hot_state = hot_state
        self._durable = durable
        self._memory = memory
        self._trust = trust
        self._llm = llm
        self._tool_runner = tool_runner
        self._tools = tools
        self._handoff = handoff_manager
        self._ops = ops_bus
        self._send = send_fn

        self.call_sid = ""
        self.session_id = ""
        self.caller_phone = ""
        self.caller_masked = ""
        self.customer: dict[str, Any] | None = None
        self.custom_parameters: dict[str, Any] = {}
        self.memory_context = CallerMemoryContext(caller_phone="")
        self.guardrails = GuardrailEngine()

        self.active_turn_id = 0
        self._active_task: asyncio.Task[None] | None = None
        self._send_lock = asyncio.Lock()
        self._persist_lock = asyncio.Lock()
        self._dtmf_buffer: list[str] = []
        self._history: list[dict[str, str]] = []
        self._executed_actions: list[str] = []
        self._ttft_samples: list[float] = []
        self._persisted_assistant_turns: set[int] = set()
        self._status = "LIVE"
        self._closed = False
        self._handoff_sent = False
        self._handoff_in_progress = False
        self._handoff_done: asyncio.Event | None = None
        self._pending_handoff_id: str | None = None
        self._pending_handoff_packet: HandoffPacket | None = None
        self._active_language = "en-US"
        self._active_stt_provider = settings.stt_provider
        self._active_tts_provider = settings.tts_provider

    @property
    def is_closed(self) -> bool:
        return self._closed

    def _is_terminal_or_handoff(self) -> bool:
        return self._closed or self._handoff_sent or self._handoff_in_progress

    async def _emit_wire(self, msg: OutboundRelayMessage) -> None:
        payload = msg.model_dump(by_alias=True)
        async with self._send_lock:
            await self._send(msg)
        if self.call_sid:
            await self._durable.append_wire_frame(self.call_sid, "outbound", msg.type, payload)

    async def _emit_token(self, turn_id: int, token: str, *, last: bool = False) -> bool:
        async with self._send_lock:
            if turn_id != self.active_turn_id or self._closed:
                return False
            msg = TextTokenMessage(token=token, last=last, interruptible=True)
            await self._send(msg)
            payload = msg.model_dump(by_alias=True)
        if self.call_sid:
            await self._durable.append_wire_frame(self.call_sid, "outbound", msg.type, payload)
        return True

    async def _persist_call_state(self, *, ended: bool = False) -> None:
        if not self.call_sid:
            return
        async with self._persist_lock:
            if not ended and self._is_terminal_or_handoff():
                return
            avg_ttft = (
                round(sum(self._ttft_samples) / len(self._ttft_samples), 2)
                if self._ttft_samples
                else None
            )
            last_ttft = round(self._ttft_samples[-1], 2) if self._ttft_samples else None
            ended_at = datetime.now(UTC).isoformat().replace("+00:00", "Z") if ended else None
            record = {
                "call_sid": self.call_sid,
                "session_id": self.session_id,
                "caller_phone": self.caller_phone,
                "caller_masked": self.caller_masked,
                "customer_id": self.customer["customer_id"] if self.customer else None,
                "customer_name": self.customer["full_name"] if self.customer else None,
                "stage": self.guardrails.state.stage.value,
                "status": self._status,
                "guardrail": self.guardrails.state.model_dump(),
                "avg_ttft_ms": avg_ttft,
                "last_ttft_ms": last_ttft,
                "ended_at": ended_at,
            }
            if ended:
                await self._durable.upsert_call(record)
                await self._hot_state.delete_session(self.call_sid)
            else:
                await self._hot_state.save_session(
                    self.call_sid,
                    {
                        "call_sid": self.call_sid,
                        "stage": record["stage"],
                        "status": self._status,
                        "identity_verified": self.guardrails.state.identity_verified,
                        "dtmf_buffer_len": len(self._dtmf_buffer),
                        "guardrail": self.guardrails.state.model_dump(),
                        "executed_actions": list(self._executed_actions),
                        "active_language": self._active_language,
                    },
                    ttl_seconds=self._settings.session_ttl_seconds,
                )
                await self._durable.upsert_call(record)
        public_record = {k: v for k, v in record.items() if k != "caller_phone"}
        await self._ops.publish("call_updated", public_record)

    async def handle_setup(self, event: SetupEvent) -> None:
        self.call_sid = event.call_sid
        self.session_id = event.session_id
        self.caller_phone = event.from_number
        self.caller_masked = PIIRedactor.redact_phone(event.from_number)
        self.custom_parameters = dict(event.custom_parameters)

        setup_wire = event.model_dump(by_alias=True)
        setup_wire["from"] = self.caller_masked
        await self._durable.append_wire_frame(self.call_sid, "inbound", "setup", setup_wire)

        existing_session = await self._hot_state.get_session(event.call_sid)
        if (
            existing_session is not None
            and existing_session.get("status") == "LIVE"
            and isinstance(existing_session.get("guardrail"), dict)
        ):
            self.guardrails = GuardrailEngine(
                GuardrailState.model_validate(existing_session["guardrail"])
            )
            self._executed_actions = [str(a) for a in existing_session.get("executed_actions", [])]
            saved_lang = str(existing_session.get("active_language") or "en-US")
            if saved_lang in SUPPORTED_LANGUAGES:
                self._active_language = saved_lang
            self.customer = await self._durable.get_customer_by_phone(self.caller_phone)
            self.memory_context = await self._memory.load_context(
                self.caller_phone,
                customer_id=self.customer["customer_id"] if self.customer else None,
            )
            prior = await self._durable.get_call_detail(event.call_sid)
            if prior is not None:
                self._history = [
                    {"role": str(t["role"]), "content": str(t["content"])}
                    for t in prior.get("turns", [])
                ]
                self.active_turn_id = max(
                    (int(t["turn_id"]) for t in prior.get("turns", [])),
                    default=0,
                )
            await self._durable.append_audit_event(
                self.call_sid,
                "SESSION_RECOVERED",
                "INFO",
                "Restored active session state after WebSocket reconnect.",
                metadata={
                    "stage": self.guardrails.state.stage.value,
                    "identity_verified": self.guardrails.state.identity_verified,
                    "restored_turns": len(self._history),
                    "active_language": self._active_language,
                },
            )
            self.active_turn_id += 1
            reconnect_greeting = (
                "Welcome back—I still have your verified session right where we left off. "
                "How would you like to continue?"
                if self.guardrails.state.identity_verified
                else "Welcome back—we are reconnected. Please continue or enter your four-digit PIN."
            )
            self._history.append({"role": "assistant", "content": reconnect_greeting})
            await self._durable.append_turn(
                self.call_sid,
                self.active_turn_id,
                "assistant",
                reconnect_greeting,
                latency={
                    "guardrail_ms": 0.4,
                    "llm_ttft_ms": 0.0,
                    "tool_ms": 0.0,
                    "total_ms": 0.4,
                    "filler_emitted": False,
                },
            )
            self._persisted_assistant_turns.add(self.active_turn_id)
            await self._persist_call_state()
            if self._active_language != "en-US":
                await self._emit_wire(
                    LanguageMessage(
                        ttsLanguage=self._active_language,
                        transcriptionLanguage=self._active_language,
                    )
                )
            await self._emit_token(self.active_turn_id, reconnect_greeting, last=True)
            return

        rate_key = hashlib.sha256(self.caller_phone.encode("utf-8")).hexdigest()[:16]
        rate_count = await self._hot_state.increment_rate_limit(rate_key, window_seconds=60)
        if rate_count > self._settings.rate_limit_max_calls_per_minute:
            await self._durable.append_audit_event(
                self.call_sid,
                "RATE_LIMIT_EXCEEDED",
                "WARN",
                f"Caller {self.caller_masked} exceeded call rate threshold ({rate_count}/min).",
            )
            await self.trigger_warm_handoff("runtime_error", urgency="NORMAL")
            return

        self.customer = await self._durable.get_customer_by_phone(self.caller_phone)
        risk = await self._trust.assess_caller(self.caller_phone, self.customer)
        self.guardrails.set_risk_score(risk.risk_score)
        self.memory_context = await self._memory.load_context(
            self.caller_phone,
            customer_id=self.customer["customer_id"] if self.customer else None,
        )

        await self._durable.append_audit_event(
            self.call_sid,
            "CALL_SETUP",
            "INFO",
            (
                f"Session initialized (risk={risk.risk_score}, sim_swap={risk.sim_swap_risk}, "
                f"memory_source={self.memory_context.source})."
            ),
            metadata={
                "risk_score": risk.risk_score,
                "line_type": risk.line_type,
                "memory_entries": len(self.memory_context.entries),
            },
        )

        self.active_turn_id += 1
        greeting = self._build_opening_greeting()
        self._history.append({"role": "assistant", "content": greeting})
        await self._durable.append_turn(
            self.call_sid,
            self.active_turn_id,
            "assistant",
            greeting,
            latency={
                "guardrail_ms": 0.4,
                "llm_ttft_ms": 0.0,
                "tool_ms": 0.0,
                "total_ms": 0.4,
                "filler_emitted": False,
            },
        )
        self._persisted_assistant_turns.add(self.active_turn_id)
        self.guardrails.record_disclosure_spoken()
        await self._durable.append_audit_event(
            self.call_sid,
            "DISCLOSURE_SPOKEN",
            "INFO",
            "Mandatory recorded-call fraud protection disclosure delivered.",
        )
        await self._persist_call_state()
        await self._emit_token(self.active_turn_id, greeting, last=True)

    def _build_opening_greeting(self) -> str:
        if self.customer and self.memory_context.entries:
            first_name = str(self.customer["full_name"]).split(" ")[0]
            return (
                f"Hello {first_name}, you have reached Aegis Bank Fraud Protection. "
                "This call is recorded for your security. I see a recent fraud alert on your profile. "
                "Please enter your four-digit PIN on your keypad so I can help secure your account."
            )
        return self._settings.welcome_greeting

    async def cancel_active_turn(self) -> None:
        task = self._active_task
        self._active_task = None
        if task is not None and task is not asyncio.current_task() and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    async def handle_interrupt(self, event: InterruptEvent) -> None:
        if self._is_terminal_or_handoff():
            return
        interrupted_turn = self.active_turn_id
        self.active_turn_id += 1
        await self.cancel_active_turn()

        heard = PIIRedactor.redact(event.utterance_until_interrupt.strip()).text
        interrupt_wire = event.model_dump(by_alias=True)
        interrupt_wire["utteranceUntilInterrupt"] = heard
        await self._durable.append_wire_frame(self.call_sid, "inbound", "interrupt", interrupt_wire)
        if interrupted_turn in self._persisted_assistant_turns:
            if self._history and self._history[-1]["role"] == "assistant":
                self._history[-1]["content"] = heard
            await self._durable.truncate_assistant_turn(self.call_sid, interrupted_turn, heard)
        else:
            self._history.append({"role": "assistant", "content": heard})
            await self._durable.append_turn(
                self.call_sid,
                interrupted_turn,
                "assistant",
                heard,
                interrupted=True,
                utterance_until_interrupt=heard,
                latency={
                    "guardrail_ms": 0.4,
                    "llm_ttft_ms": 0.0,
                    "tool_ms": 0.0,
                    "total_ms": float(event.duration_until_interrupt_ms),
                    "filler_emitted": False,
                },
            )
            self._persisted_assistant_turns.add(interrupted_turn)
        with span_context(
            "barge_in",
            {
                "gen_ai.operation.name": "barge_in",
                "gen_ai.conversation.id": self.call_sid,
                "voice.barge_in": True,
                "voice.interrupt_duration_ms": event.duration_until_interrupt_ms,
            },
        ):
            await self._durable.append_audit_event(
                self.call_sid,
                "BARGE_IN",
                "INFO",
                f"Caller interrupted turn {interrupted_turn} at {event.duration_until_interrupt_ms} ms.",
                metadata={
                    "turn_id": interrupted_turn,
                    "utterance_until_interrupt": heard,
                    "duration_ms": event.duration_until_interrupt_ms,
                },
            )
        await self._ops.publish(
            "barge_in",
            {
                "call_sid": self.call_sid,
                "turn_id": interrupted_turn,
                "utterance_until_interrupt": heard,
                "duration_ms": event.duration_until_interrupt_ms,
            },
        )

    async def handle_dtmf(self, event: DtmfEvent) -> None:
        if self._is_terminal_or_handoff():
            return
        await self.cancel_active_turn()
        masked_digit = "#" if event.digit == "#" else "*"
        await self._durable.append_wire_frame(
            self.call_sid, "inbound", "dtmf", {"type": "dtmf", "digit": masked_digit}
        )
        self.guardrails.begin_verification()

        if event.digit != "#":
            self._dtmf_buffer.append(event.digit)

        expected_len = 6 if self._settings.twilio_verify_service_sid else 4
        should_verify = event.digit == "#" or len(self._dtmf_buffer) >= expected_len
        if not should_verify:
            await self._persist_call_state()
            return

        code = "".join(self._dtmf_buffer)
        self._dtmf_buffer.clear()

        matched, method = await self._trust.verify_code(
            phone=self.caller_phone,
            code=code,
            customer=self.customer,
        )
        if method == "twilio_verify_unavailable":
            await self._durable.append_audit_event(
                self.call_sid,
                "VERIFY_UNAVAILABLE",
                "ERROR",
                "Verification service unreachable; transferring without penalizing attempts.",
            )
            await self.trigger_warm_handoff("runtime_error", urgency="HIGH")
            return

        decision = self.guardrails.submit_verification_attempt(matched=matched, method=method)
        await self._durable.append_audit_event(
            self.call_sid,
            decision.code,
            "INFO" if matched else "WARN",
            decision.reason,
            metadata={
                "method": method,
                "attempts": self.guardrails.state.failed_verification_attempts,
            },
        )

        self.active_turn_id += 1
        turn_id = self.active_turn_id
        if matched:
            name = self.customer["full_name"] if self.customer else "there"
            reply = (
                f"Thank you, {name}. Your identity is verified. "
                "Would you like me to review your flagged charges, freeze your card, or open a dispute?"
            )
        else:
            reply = decision.reason

        self._history.append({"role": "assistant", "content": reply})
        await self._durable.append_turn(
            self.call_sid,
            turn_id,
            "assistant",
            reply,
            latency={
                "guardrail_ms": 0.6,
                "llm_ttft_ms": 0.0,
                "tool_ms": 0.0,
                "total_ms": 0.6,
                "filler_emitted": False,
            },
        )
        self._persisted_assistant_turns.add(turn_id)
        await self._persist_call_state()
        await self._emit_token(turn_id, reply, last=True)

        if decision.requires_handoff:
            await self.trigger_warm_handoff("verification_lockout", urgency="HIGH")

    async def handle_prompt(self, event: PromptEvent) -> None:
        if self._is_terminal_or_handoff():
            return
        await self.cancel_active_turn()
        self.active_turn_id += 1
        turn_id = self.active_turn_id
        self._active_task = asyncio.create_task(self._run_prompt_turn(turn_id, event))

    async def _run_prompt_turn(self, turn_id: int, event: PromptEvent) -> None:
        turn_started = time.perf_counter()
        try:
            redaction = PIIRedactor.redact(event.voice_prompt)
            safe_prompt = redaction.text
            await self._durable.append_wire_frame(
                self.call_sid,
                "inbound",
                "prompt",
                {
                    "type": "prompt",
                    "voicePrompt": safe_prompt,
                    "lang": event.lang,
                    "last": event.last,
                },
            )
            if redaction.count > 0:
                self.guardrails.record_redactions(redaction.count)
                await self._durable.append_audit_event(
                    self.call_sid,
                    "PII_REDACTED",
                    "WARN",
                    f"Redacted {redaction.count} sensitive item(s) ({', '.join(redaction.categories)}).",
                    metadata={"categories": list(redaction.categories), "count": redaction.count},
                )

            self._history.append({"role": "user", "content": safe_prompt})
            await self._durable.append_turn(self.call_sid, turn_id, "user", safe_prompt)
            guardrail_ms = round((time.perf_counter() - turn_started) * 1000, 2)

            if any(phrase in safe_prompt.lower() for phrase in _ESCALATION_KEYWORDS):
                reply = (
                    "Of course. I am connecting you to a fraud specialist now and passing along "
                    "your verified case summary so you will not need to repeat yourself."
                )
                self._history.append({"role": "assistant", "content": reply})
                await self._durable.append_turn(
                    self.call_sid,
                    turn_id,
                    "assistant",
                    reply,
                    latency={
                        "guardrail_ms": guardrail_ms,
                        "llm_ttft_ms": 0.0,
                        "tool_ms": 0.0,
                        "total_ms": round((time.perf_counter() - turn_started) * 1000, 2),
                        "filler_emitted": False,
                    },
                )
                self._persisted_assistant_turns.add(turn_id)
                await self._persist_call_state()
                await self._emit_token(turn_id, reply, last=False)
                await self.trigger_warm_handoff("caller_requested_human", urgency="HIGH")
                return

            first_token_ms: float | None = None
            tool_ms = 0.0
            filler_emitted = False
            collected_text: list[str] = []
            tool_events: list[dict[str, Any]] = []
            pending_handoff_reason: str | None = None
            stream_redactor = StreamingPIIRedactor()

            async def _record_stream_redaction(count: int, categories: tuple[str, ...]) -> None:
                if count <= 0:
                    return
                self.guardrails.record_redactions(count)
                await self._durable.append_audit_event(
                    self.call_sid,
                    "PII_REDACTED",
                    "WARN",
                    f"Redacted {count} sensitive item(s) ({', '.join(categories)}) in outbound stream.",
                    metadata={"categories": list(categories), "count": count},
                )

            async def _flush_stream_redactor() -> bool:
                nonlocal first_token_ms
                flushed = stream_redactor.flush()
                if flushed.count > 0:
                    await _record_stream_redaction(flushed.count, flushed.categories)
                if not flushed.text:
                    return True
                if first_token_ms is None:
                    first_token_ms = round((time.perf_counter() - turn_started) * 1000, 2)
                collected_text.append(flushed.text)
                return await self._emit_token(turn_id, flushed.text, last=False)

            with span_context(
                "invoke_agent",
                {
                    "gen_ai.operation.name": "invoke_agent",
                    "gen_ai.agent.name": "aegis-fraud-concierge",
                    "gen_ai.conversation.id": self.call_sid,
                },
            ) as agent_span:
                tool_schemas = export_tool_schemas(self._tools)
                try:
                    async with asyncio.timeout(self._settings.llm_turn_timeout_seconds):
                        with span_context(
                            "chat",
                            {
                                "gen_ai.operation.name": "chat",
                                "gen_ai.provider.name": self._llm.name,
                                "gen_ai.conversation.id": self.call_sid,
                            },
                        ):
                            async for chunk in self._llm.stream_turn(
                                system_prompt=(
                                    f"{_SYSTEM_PROMPT}\n"
                                    f"Active caller language: {self._active_language}\n"
                                    f"Prior context:\n{self.memory_context.prompt_summary()}"
                                ),
                                history=self._history[:-1],
                                user_text=safe_prompt,
                                verified=self.guardrails.state.identity_verified,
                                custom_parameters=self.custom_parameters,
                                tool_schemas=tool_schemas,
                            ):
                                if turn_id != self.active_turn_id or self._closed:
                                    return

                                if chunk.type == "token" and chunk.text:
                                    redacted_chunk = stream_redactor.feed(chunk.text)
                                    if redacted_chunk.count > 0:
                                        await _record_stream_redaction(
                                            redacted_chunk.count, redacted_chunk.categories
                                        )
                                    if not redacted_chunk.text:
                                        continue
                                    if first_token_ms is None:
                                        first_token_ms = round(
                                            (time.perf_counter() - turn_started) * 1000, 2
                                        )
                                    collected_text.append(redacted_chunk.text)
                                    emitted = await self._emit_token(
                                        turn_id, redacted_chunk.text, last=False
                                    )
                                    if not emitted:
                                        return

                                elif chunk.type == "tool_call" and chunk.tool_name:
                                    if not await _flush_stream_redactor():
                                        return
                                    spec = self._tools.get(chunk.tool_name)
                                    if spec is None:
                                        continue

                                    async def _emit_filler(
                                        phrase: str, tool_name: str = spec.name
                                    ) -> None:
                                        nonlocal filler_emitted, first_token_ms
                                        if turn_id != self.active_turn_id or self._closed:
                                            return
                                        filler_emitted = True
                                        if first_token_ms is None:
                                            first_token_ms = round(
                                                (time.perf_counter() - turn_started) * 1000, 2
                                            )
                                        collected_text.append(f"{phrase} ")
                                        await self._emit_token(turn_id, f"{phrase} ", last=False)
                                        await self._durable.append_audit_event(
                                            self.call_sid,
                                            "FILLER_EMITTED",
                                            "INFO",
                                            f"Spoken filler emitted while waiting on {tool_name}.",
                                            metadata={"tool": tool_name, "filler": phrase},
                                        )

                                    with span_context(
                                        "execute_tool",
                                        {
                                            "gen_ai.operation.name": "execute_tool",
                                            "gen_ai.tool.name": spec.name,
                                            "gen_ai.conversation.id": self.call_sid,
                                        },
                                    ) as tool_span:
                                        outcome = await self._tool_runner.execute(
                                            spec=spec,
                                            args=chunk.tool_args,
                                            context={
                                                "call_sid": self.call_sid,
                                                "caller_phone": self.caller_phone,
                                                "customer_id": (
                                                    self.customer["customer_id"]
                                                    if self.customer
                                                    else None
                                                ),
                                            },
                                            guardrails=self.guardrails,
                                            emit_filler=_emit_filler,
                                        )
                                        tool_span.set_attribute(
                                            "aegis.policy.code", outcome.policy_code
                                        )
                                        tool_span.set_attribute(
                                            "aegis.tool.timed_out", outcome.timed_out
                                        )
                                    tool_ms = round(tool_ms + outcome.duration_ms, 2)
                                    filler_emitted = filler_emitted or outcome.filler_emitted
                                    execution_id = f"exec_{uuid.uuid4().hex[:12]}"
                                    mutated = bool(
                                        outcome.ok and outcome.data.get("mutated", False)
                                    )
                                    tool_events.append(
                                        {
                                            "execution_id": execution_id,
                                            "tool_name": outcome.tool_name,
                                            "ok": outcome.ok,
                                            "mutated": mutated,
                                            "policy_code": outcome.policy_code,
                                            "duration_ms": outcome.duration_ms,
                                            "filler_emitted": outcome.filler_emitted,
                                            "timed_out": outcome.timed_out,
                                        }
                                    )

                                    severity = (
                                        "INFO"
                                        if outcome.ok
                                        else ("ERROR" if outcome.timed_out else "WARN")
                                    )
                                    await self._durable.append_audit_event(
                                        self.call_sid,
                                        outcome.policy_code,
                                        severity,
                                        f"Tool {outcome.tool_name}: {outcome.policy_code} ({outcome.duration_ms} ms).",
                                        metadata=tool_events[-1],
                                    )
                                    if outcome.ok:
                                        if mutated or "mutated" not in outcome.data:
                                            self._executed_actions.append(
                                                f"{outcome.tool_name} succeeded"
                                            )
                                        elif outcome.data.get("already_frozen"):
                                            self._executed_actions.append(
                                                f"{outcome.tool_name} already_applied"
                                            )
                                        else:
                                            self._executed_actions.append(
                                                f"{outcome.tool_name} no_op"
                                            )
                                    elif outcome.timed_out:
                                        self._executed_actions.append(
                                            f"{outcome.tool_name} timed out"
                                        )

                                    safe_reply = PIIRedactor.redact(outcome.spoken_response).text
                                    if first_token_ms is None:
                                        first_token_ms = round(
                                            (time.perf_counter() - turn_started) * 1000, 2
                                        )
                                    collected_text.append(safe_reply)
                                    emitted = await self._emit_token(
                                        turn_id, safe_reply, last=False
                                    )
                                    if not emitted:
                                        return

                                    if outcome.requires_handoff:
                                        if outcome.policy_code == "POLICY_DENIED":
                                            pending_handoff_reason = (
                                                self.guardrails.state.handoff_reason_code
                                                or "high_risk_account_takeover"
                                            )
                                        elif outcome.timed_out:
                                            pending_handoff_reason = "runtime_error"
                                        elif outcome.policy_code == "ESCALATION_REQUIRED":
                                            pending_handoff_reason = (
                                                "high_value_dispute"
                                                if outcome.tool_name == "open_fraud_dispute"
                                                else "high_risk_account_takeover"
                                            )
                                        else:
                                            pending_handoff_reason = "caller_requested_human"
                        if turn_id == self.active_turn_id and not self._closed:
                            if not await _flush_stream_redactor():
                                return
                except TimeoutError:
                    await self._durable.append_audit_event(
                        self.call_sid,
                        "LLM_TIMEOUT",
                        "ERROR",
                        f"LLM stream exceeded {self._settings.llm_turn_timeout_seconds}s budget; transferring caller.",
                    )
                    await self.trigger_warm_handoff("runtime_error", urgency="HIGH")
                    return

                if turn_id != self.active_turn_id or self._closed:
                    return

                total_ms = round((time.perf_counter() - turn_started) * 1000, 2)
                final_ttft = first_token_ms if first_token_ms is not None else total_ms
                agent_span.set_attribute("voice.ttft_ms", final_ttft)
                agent_span.set_attribute("voice.pipeline.latency_ms", total_ms)
                agent_span.set_attribute("voice.filler_emitted", filler_emitted)
                self._ttft_samples.append(final_ttft)

            full_reply = "".join(collected_text).strip()
            self._history.append({"role": "assistant", "content": full_reply})
            latency = {
                "guardrail_ms": guardrail_ms,
                "llm_ttft_ms": final_ttft,
                "tool_ms": tool_ms,
                "total_ms": total_ms,
                "filler_emitted": filler_emitted,
            }
            await self._durable.append_turn(
                self.call_sid,
                turn_id,
                "assistant",
                full_reply,
                latency=latency,
                tool_events=tool_events,
            )
            self._persisted_assistant_turns.add(turn_id)
            await self._persist_call_state()
            await self._ops.publish(
                "turn_completed",
                {
                    "call_sid": self.call_sid,
                    "turn_id": turn_id,
                    "user_text": safe_prompt,
                    "assistant_text": full_reply,
                    "latency": latency,
                    "tool_events": tool_events,
                },
            )
            if pending_handoff_reason:
                await self.trigger_warm_handoff(pending_handoff_reason, urgency="HIGH")
            else:
                await self._emit_token(turn_id, "", last=True)

        except asyncio.CancelledError:
            raise
        except Exception as exc:
            await self._durable.append_audit_event(
                self.call_sid,
                "RUNTIME_ERROR",
                "ERROR",
                f"Turn execution failed ({type(exc).__name__}); initiating warm handoff.",
            )
            await self.trigger_warm_handoff("runtime_error", urgency="HIGH")

    async def handle_info(self, event: InfoEvent) -> None:
        if self._is_terminal_or_handoff() or not self.call_sid:
            return
        safe_payload, redacted_count = PIIRedactor.redact_structure(event.model_dump(by_alias=True))
        if redacted_count > 0:
            self.guardrails.record_redactions(redacted_count)
            await self._durable.append_audit_event(
                self.call_sid,
                "PII_REDACTED",
                "WARN",
                f"Redacted {redacted_count} sensitive item(s) from info frame.",
                metadata={"source": "info", "count": redacted_count},
            )
        await self._durable.append_wire_frame(self.call_sid, "inbound", "info", safe_payload)
        safe_value = safe_payload.get("value")
        if event.name == "configUpdated" and isinstance(safe_value, dict):
            await self.handle_config_updated(
                _extract_config_updated_event(safe_value),
                emit_language_command=False,
            )
            return
        safe_name = str(safe_payload.get("name") or "unnamed")
        await self._durable.append_audit_event(
            self.call_sid,
            "RELAY_INFO",
            "INFO",
            f"ConversationRelay info event: {safe_name}.",
            metadata={"name": safe_name},
        )

    async def handle_config_updated(
        self,
        event: ConfigUpdatedEvent,
        *,
        emit_language_command: bool = True,
    ) -> None:
        if self._is_terminal_or_handoff() or not self.call_sid:
            return
        raw_payload = event.model_dump(by_alias=True, exclude_none=True)
        payload, redacted_count = PIIRedactor.redact_structure(raw_payload)
        if redacted_count > 0:
            self.guardrails.record_redactions(redacted_count)
            await self._durable.append_audit_event(
                self.call_sid,
                "PII_REDACTED",
                "WARN",
                f"Redacted {redacted_count} sensitive item(s) from config-updated frame.",
                metadata={"source": "config-updated", "count": redacted_count},
            )
        await self._durable.append_wire_frame(self.call_sid, "inbound", "config-updated", payload)

        next_stt = payload.get("transcriptionProvider")
        next_tts = payload.get("ttsProvider")
        stt_changed = isinstance(next_stt, str) and next_stt != self._active_stt_provider
        tts_changed = isinstance(next_tts, str) and next_tts != self._active_tts_provider
        if stt_changed or tts_changed:
            if stt_changed and isinstance(next_stt, str):
                self._active_stt_provider = next_stt
            if tts_changed and isinstance(next_tts, str):
                self._active_tts_provider = next_tts
            await self._durable.append_audit_event(
                self.call_sid,
                "PROVIDER_FAILOVER",
                "WARN",
                "ConversationRelay switched speech provider cleanly mid-call.",
                metadata=payload,
            )
            await self._ops.publish(
                "provider_failover",
                {"call_sid": self.call_sid, **payload},
            )

        safe_lang = payload.get("language")
        if isinstance(safe_lang, str) and safe_lang:
            if safe_lang not in SUPPORTED_LANGUAGES:
                await self._durable.append_audit_event(
                    self.call_sid,
                    "UNSUPPORTED_LANGUAGE_IGNORED",
                    "WARN",
                    f"Ignored unsupported language code: {safe_lang[:24]}.",
                )
                return
            if safe_lang != self._active_language:
                self._active_language = safe_lang
                await self._persist_call_state()
                await self._durable.append_audit_event(
                    self.call_sid,
                    "LANGUAGE_SWITCHED",
                    "INFO",
                    f"ConversationRelay switched active language to {safe_lang}.",
                    metadata={"language": safe_lang},
                )
                await self._ops.publish(
                    "language_switched",
                    {"call_sid": self.call_sid, "language": safe_lang},
                )
                if emit_language_command:
                    await self._emit_wire(
                        LanguageMessage(
                            ttsLanguage=safe_lang,
                            transcriptionLanguage=safe_lang,
                        )
                    )

    async def handle_error(self, event: ErrorEvent) -> None:
        desc_redacted = PIIRedactor.redact(event.description)
        if desc_redacted.count > 0:
            self.guardrails.record_redactions(desc_redacted.count)
            await self._durable.append_audit_event(
                self.call_sid,
                "PII_REDACTED",
                "WARN",
                f"Redacted {desc_redacted.count} sensitive item(s) from error frame.",
                metadata={"source": "error", "count": desc_redacted.count},
            )
        safe_payload = event.model_dump(by_alias=True)
        safe_payload["description"] = desc_redacted.text
        await self._durable.append_wire_frame(self.call_sid, "inbound", "error", safe_payload)
        await self._durable.append_audit_event(
            self.call_sid,
            "RELAY_ERROR",
            "ERROR",
            f"ConversationRelay error: {desc_redacted.text}",
        )
        await self.trigger_warm_handoff("runtime_error", urgency="HIGH")

    async def trigger_warm_handoff(self, reason_code: str, urgency: str = "HIGH") -> None:
        if self._handoff_in_progress and self._handoff_done is not None:
            await self._handoff_done.wait()
            return
        if self._handoff_sent or self._closed or not self.call_sid:
            return
        self._handoff_in_progress = True
        self._handoff_done = asyncio.Event()
        try:
            await self.cancel_active_turn()
            self.guardrails.request_handoff(reason_code, "")

            packet = self._pending_handoff_packet
            if packet is None:
                if self._pending_handoff_id is None:
                    self._pending_handoff_id = f"HO-{hashlib.sha256(f'{self.call_sid}:{time.time_ns()}'.encode()).hexdigest()[:8].upper()}"
                packet = await self._handoff.initiate_handoff(
                    call_sid=self.call_sid,
                    reason_code=reason_code,
                    caller_masked=self.caller_masked,
                    customer_name=str(self.customer["full_name"])
                    if self.customer
                    else "Unidentified Caller",
                    guardrail=self.guardrails.state,
                    memory_entries=self.memory_context.entries,
                    executed_actions=self._executed_actions,
                    recent_turns=self._history,
                    urgency=urgency,
                    handoff_id=self._pending_handoff_id,
                )
                self._pending_handoff_packet = packet

            end_msg = EndSessionMessage(handoffData=packet.model_dump_json())
            async with self._send_lock:
                await self._send(end_msg)
            self._handoff_sent = True
            self.guardrails.mark_handoff_in_progress()
            self._status = "HANDOFF"
            try:
                await self._durable.append_wire_frame(
                    self.call_sid, "outbound", end_msg.type, end_msg.model_dump(by_alias=True)
                )
            except Exception:
                pass
            try:
                await self._persist_call_state(ended=True)
            finally:
                try:
                    async with self._persist_lock:
                        await self._hot_state.delete_session(self.call_sid)
                finally:
                    self._closed = True
        finally:
            done_event = self._handoff_done
            if not self._handoff_sent:
                self._handoff_in_progress = False
            if done_event is not None:
                done_event.set()

    async def close(self, *, terminal: bool = True) -> None:
        if self._closed:
            return
        self._closed = True
        await self.cancel_active_turn()
        if self.call_sid:
            if not terminal and self._status == "LIVE":
                await self._hot_state.save_session(
                    self.call_sid,
                    {
                        "call_sid": self.call_sid,
                        "stage": self.guardrails.state.stage.value,
                        "status": "LIVE",
                        "identity_verified": self.guardrails.state.identity_verified,
                        "dtmf_buffer_len": len(self._dtmf_buffer),
                        "guardrail": self.guardrails.state.model_dump(),
                        "executed_actions": list(self._executed_actions),
                        "active_language": self._active_language,
                    },
                    ttl_seconds=120,
                )
                return
            if not self._handoff_sent:
                self.guardrails.close()
                self._status = "CLOSED"
            await self._persist_call_state(ended=True)
            await self._hot_state.delete_session(self.call_sid)
