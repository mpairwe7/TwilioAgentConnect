from __future__ import annotations

import asyncio

from voice_agent.guardrails.fsm import GuardrailEngine, RiskTier
from voice_agent.tools.runner import TimeoutToolRunner, ToolSpec


async def test_slow_tool_emits_filler_then_completes() -> None:
    fillers: list[str] = []

    async def slow_handler(args: dict[str, object], ctx: dict[str, object]) -> dict[str, object]:
        await asyncio.sleep(0.22)
        return {"spoken_response": "Loaded transactions."}

    spec = ToolSpec(
        name="get_recent_transactions",
        description="test",
        risk_tier=RiskTier.READ_SENSITIVE,
        timeout_ms=600,
        filler_phrase="Checking now—one moment.",
        spoken_fallback="Fallback.",
        handler=slow_handler,
    )
    guardrails = GuardrailEngine()
    guardrails.record_disclosure_spoken()
    guardrails.submit_verification_attempt(True, "dtmf_pin")

    async def emit_filler(phrase: str) -> None:
        fillers.append(phrase)

    runner = TimeoutToolRunner(filler_delay_ms=80, default_timeout_ms=600)
    outcome = await runner.execute(spec, {}, {}, guardrails, emit_filler)
    assert outcome.ok is True
    assert outcome.filler_emitted is True
    assert fillers == ["Checking now—one moment."]
    assert outcome.spoken_response == "Loaded transactions."


async def test_hung_tool_emits_filler_and_times_out_with_fallback() -> None:
    fillers: list[str] = []

    async def hung_handler(args: dict[str, object], ctx: dict[str, object]) -> dict[str, object]:
        await asyncio.sleep(2.0)
        return {"spoken_response": "Too late."}

    spec = ToolSpec(
        name="get_recent_transactions",
        description="test",
        risk_tier=RiskTier.READ_SENSITIVE,
        timeout_ms=220,
        filler_phrase="Still checking.",
        spoken_fallback="Service timed out; keeping your line open.",
        handler=hung_handler,
    )
    guardrails = GuardrailEngine()
    guardrails.record_disclosure_spoken()
    guardrails.submit_verification_attempt(True, "dtmf_pin")

    async def emit_filler(phrase: str) -> None:
        fillers.append(phrase)

    runner = TimeoutToolRunner(filler_delay_ms=60, default_timeout_ms=220)
    outcome = await runner.execute(spec, {}, {}, guardrails, emit_filler)
    assert outcome.ok is False
    assert outcome.timed_out is True
    assert outcome.policy_code == "TOOL_TIMEOUT"
    assert outcome.filler_emitted is True
    assert fillers == ["Still checking."]
    assert "keeping your line open" in outcome.spoken_response
