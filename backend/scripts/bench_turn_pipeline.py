"""Alternating benchmark of direct LLM token path vs full guarded ConversationRelay turn."""

from __future__ import annotations

import asyncio
import statistics
import time
import uuid

from fastapi.testclient import TestClient

from voice_agent.config import Settings
from voice_agent.llm.provider import DeterministicMockLLMProvider
from voice_agent.main import create_app


def _drain(ws: object) -> tuple[int, float]:
    count = 0
    first_ms = 0.0
    started = time.perf_counter()
    for _ in range(100):
        frame = ws.receive_json()  # type: ignore[attr-defined]
        count += 1
        if first_ms == 0.0 and frame.get("type") == "text":
            first_ms = (time.perf_counter() - started) * 1000.0
        if frame.get("type") == "end" or (
            frame.get("type") == "text" and frame.get("last") is True
        ):
            break
    return count, (time.perf_counter() - started) * 1000.0


async def _measure_baseline_llm(iterations: int = 20) -> tuple[float, int]:
    provider = DeterministicMockLLMProvider()
    started = time.perf_counter()
    tokens = 0
    for _ in range(iterations):
        async for chunk in provider.stream_turn(
            system_prompt="bench",
            history=[],
            user_text="Status check",
            verified=True,
            custom_parameters={},
        ):
            if chunk.type == "token":
                tokens += 1
    elapsed_ms = ((time.perf_counter() - started) * 1000.0) / iterations
    return round(elapsed_ms, 3), tokens


def _measure_full_guarded_turn(iterations: int = 20) -> tuple[float, int, int]:
    app = create_app(Settings(database_url="sqlite:///:memory:", llm_provider="mock"))
    call_sid = f"CA_BENCH_{uuid.uuid4().hex[:8]}"
    latencies: list[float] = []
    errors = 0
    with TestClient(app) as client:
        with client.websocket_connect("/ws/conversation-relay") as ws:
            ws.send_json(
                {
                    "type": "setup",
                    "sessionId": "SES_BENCH",
                    "callSid": call_sid,
                    "from": "+15550100100",
                    "to": "+18005550199",
                }
            )
            _drain(ws)
            for _ in range(iterations):
                ws.send_json({"type": "prompt", "voicePrompt": "Status check", "last": True})
                frame_count, elapsed_ms = _drain(ws)
                if frame_count < 2:
                    errors += 1
                latencies.append(elapsed_ms)
        detail = client.get(f"/api/calls/{call_sid}").json()
        persisted_turns = len(detail.get("turns", []))
    return round(statistics.median(latencies), 3), persisted_turns, errors


def main() -> int:
    runs = 7
    baseline_samples: list[float] = []
    full_samples: list[float] = []
    total_errors = 0
    last_persisted = 0
    last_tokens = 0

    for run_idx in range(runs):
        # Alternating A/B order avoids warmup and cache drift favoring either side.
        if run_idx % 2 == 0:
            b_ms, last_tokens = asyncio.run(_measure_baseline_llm())
            f_ms, last_persisted, errs = _measure_full_guarded_turn()
        else:
            f_ms, last_persisted, errs = _measure_full_guarded_turn()
            b_ms, last_tokens = asyncio.run(_measure_baseline_llm())
        baseline_samples.append(b_ms)
        full_samples.append(f_ms)
        total_errors += errs

    b_med = statistics.median(baseline_samples)
    f_med = statistics.median(full_samples)
    print(f"Benchmark runs per side: {runs} (alternating A/B, 20 turns/run)")
    print(
        f"Side A (bare mock LLM stream): median={b_med:.3f} ms/turn, "
        f"range={min(baseline_samples):.3f}..{max(baseline_samples):.3f} ms, tokens/run={last_tokens}"
    )
    print(
        f"Side B (full TAC WS + PII redaction + FSM + SQLite + ops): median={f_med:.3f} ms/turn, "
        f"range={min(full_samples):.3f}..{max(full_samples):.3f} ms, persisted_turns={last_persisted}, errors={total_errors}"
    )
    print(
        f"Guardrail + persistence + ASGI WS overhead: {f_med - b_med:.3f} ms/turn "
        "(limiter: synchronous SQLite commits and ASGI TestClient WebSocket framing per turn)"
    )
    return 0 if total_errors == 0 and last_persisted >= 41 else 1


if __name__ == "__main__":
    raise SystemExit(main())
