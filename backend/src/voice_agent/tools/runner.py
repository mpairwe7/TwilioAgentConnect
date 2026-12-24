import asyncio
import time
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass, field
from typing import Any

import structlog

from voice_agent.guardrails.fsm import GuardrailEngine, RiskTier

logger = structlog.get_logger(__name__)
ToolHandler = Callable[[dict[str, Any], dict[str, Any]], Awaitable[dict[str, Any]]]
FillerCallback = Callable[[str], Awaitable[None]]


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    risk_tier: RiskTier
    timeout_ms: int
    filler_phrase: str
    spoken_fallback: str
    handler: ToolHandler
    input_schema: dict[str, Any] = field(
        default_factory=lambda: {"type": "object", "properties": {}}
    )
    handoff_on_timeout: bool = False


def export_tool_schemas(tools: dict[str, ToolSpec]) -> list[dict[str, Any]]:
    return [
        {
            "name": spec.name,
            "description": spec.description,
            "parameters": spec.input_schema,
        }
        for spec in tools.values()
    ]


@dataclass(frozen=True)
class ToolOutcome:
    ok: bool
    tool_name: str
    policy_code: str
    spoken_response: str
    duration_ms: float
    filler_emitted: bool = False
    timed_out: bool = False
    requires_handoff: bool = False
    data: dict[str, Any] = field(default_factory=dict)


class TimeoutToolRunner:
    def __init__(self, filler_delay_ms: int = 450, default_timeout_ms: int = 1800) -> None:
        self.filler_delay_ms = filler_delay_ms
        self.default_timeout_ms = default_timeout_ms

    async def execute(
        self,
        spec: ToolSpec,
        args: dict[str, Any],
        context: dict[str, Any],
        guardrails: GuardrailEngine,
        emit_filler: FillerCallback,
    ) -> ToolOutcome:
        started = time.perf_counter()
        decision = guardrails.authorize_tool(spec.name, spec.risk_tier, args)
        if not decision.allowed:
            return ToolOutcome(
                ok=False,
                tool_name=spec.name,
                policy_code=decision.code,
                spoken_response=decision.reason,
                duration_ms=round((time.perf_counter() - started) * 1000, 2),
                requires_handoff=decision.requires_handoff,
                data={"reason": decision.reason},
            )

        timeout_s = max(0.05, (spec.timeout_ms or self.default_timeout_ms) / 1000.0)
        filler_s = max(0.02, self.filler_delay_ms / 1000.0)
        filler_emitted = False

        async def _run_tool() -> dict[str, Any]:
            return await spec.handler(args, context)

        tool_task: asyncio.Task[dict[str, Any]] = asyncio.create_task(_run_tool())

        async def _emit_filler_if_slow() -> None:
            nonlocal filler_emitted
            await asyncio.sleep(filler_s)
            if not tool_task.done() and spec.filler_phrase:
                filler_emitted = True
                await emit_filler(spec.filler_phrase)

        filler_task = asyncio.create_task(_emit_filler_if_slow())
        try:
            result = await asyncio.wait_for(asyncio.shield(tool_task), timeout=timeout_s)
        except TimeoutError:
            tool_task.cancel()
            try:
                await tool_task
            except asyncio.CancelledError:
                pass
            except Exception as exc:
                logger.warning("tool_cleanup_error", tool=spec.name, error=str(exc))
            return ToolOutcome(
                ok=False,
                tool_name=spec.name,
                policy_code="TOOL_TIMEOUT",
                spoken_response=spec.spoken_fallback,
                duration_ms=round((time.perf_counter() - started) * 1000, 2),
                filler_emitted=filler_emitted,
                timed_out=True,
                requires_handoff=spec.handoff_on_timeout,
                data={"timeout_ms": spec.timeout_ms},
            )
        except asyncio.CancelledError:
            tool_task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await tool_task
            raise
        except Exception as exc:
            return ToolOutcome(
                ok=False,
                tool_name=spec.name,
                policy_code="TOOL_ERROR",
                spoken_response=spec.spoken_fallback,
                duration_ms=round((time.perf_counter() - started) * 1000, 2),
                filler_emitted=filler_emitted,
                data={"error": str(exc)},
            )
        finally:
            if not filler_task.done():
                filler_task.cancel()
            try:
                await asyncio.shield(filler_task)
            except asyncio.CancelledError:
                pass

        return ToolOutcome(
            ok=True,
            tool_name=spec.name,
            policy_code=decision.code,
            spoken_response=str(result.get("spoken_response", "")),
            duration_ms=round((time.perf_counter() - started) * 1000, 2),
            filler_emitted=filler_emitted,
            requires_handoff=bool(result.get("requires_handoff", False)),
            data=result,
        )
