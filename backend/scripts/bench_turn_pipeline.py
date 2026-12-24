import asyncio
import statistics
import time
import uuid

from fastapi.testclient import TestClient

from voice_agent.config import Settings
from voice_agent.evals.runner import receive_turn_frames
from voice_agent.llm.provider import DeterministicMockLLMProvider
from voice_agent.main import create_app


async def _measure_baseline_llm(iterations: int = 20) -> tuple[float, int, int]:
    provider = DeterministicMockLLMProvider()
    latencies: list[float] = []
    tokens = 0
    errors = 0
    for _ in range(iterations):
        started = time.perf_counter()
        turn_tokens = 0
        async for chunk in provider.stream_turn(
            system_prompt="bench",
            history=[],
            user_text="Status check",
            verified=True,
            custom_parameters={},
        ):
            if chunk.type == "token":
                turn_tokens += 1
        if turn_tokens == 0:
            errors += 1
        tokens += turn_tokens
        latencies.append((time.perf_counter() - started) * 1000.0)
    return round(statistics.median(latencies), 3), tokens, errors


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
            receive_turn_frames(ws)
            for digit in "4821":
                ws.send_json({"type": "dtmf", "digit": digit})
            receive_turn_frames(ws)
            for _ in range(iterations):
                started = time.perf_counter()
                ws.send_json({"type": "prompt", "voicePrompt": "Status check", "last": True})
                frames, end_frame = receive_turn_frames(ws)
                elapsed_ms = (time.perf_counter() - started) * 1000.0
                text = "".join(str(f.get("token", "")) for f in frames if f.get("type") == "text")
                if end_frame is not None or "identity is verified" not in text.lower():
                    errors += 1
                latencies.append(elapsed_ms)
        detail = client.get(f"/api/calls/{call_sid}").json()
        persisted_turns = len(detail.get("turns", []))
        if persisted_turns < 2 + iterations * 2:
            errors += 1
    return round(statistics.median(latencies), 3), persisted_turns, errors


def main() -> int:
    runs = 7
    asyncio.run(_measure_baseline_llm(iterations=5))
    _measure_full_guarded_turn(iterations=5)

    baseline_samples: list[float] = []
    full_samples: list[float] = []
    total_errors = 0
    total_tokens = 0
    min_persisted = 10**9

    for run_idx in range(runs):
        if run_idx % 2 == 0:
            b_ms, b_tokens, b_errs = asyncio.run(_measure_baseline_llm())
            f_ms, f_persisted, f_errs = _measure_full_guarded_turn()
        else:
            f_ms, f_persisted, f_errs = _measure_full_guarded_turn()
            b_ms, b_tokens, b_errs = asyncio.run(_measure_baseline_llm())
        baseline_samples.append(b_ms)
        full_samples.append(f_ms)
        total_tokens += b_tokens
        total_errors += b_errs + f_errs
        min_persisted = min(min_persisted, f_persisted)

    b_med = statistics.median(baseline_samples)
    f_med = statistics.median(full_samples)
    print(
        "Scope: local in-process ASGI + aiosqlite (:memory:) + mock LLM (not prod network/LLM/Valkey/Postgres)"
    )
    print(
        f"Runs: {runs} alternating A/B pairs (20 verified turns/run, 1 discarded warmup per side)"
    )
    print(
        f"Side A (bare mock LLM stream): median={b_med:.3f} ms/turn, "
        f"range={min(baseline_samples):.3f}..{max(baseline_samples):.3f} ms, total_tokens={total_tokens}"
    )
    print(
        f"Side B (full TAC WS + PII redaction + FSM + aiosqlite + ops): median={f_med:.3f} ms/turn, "
        f"range={min(full_samples):.3f}..{max(full_samples):.3f} ms, min_persisted_turns={min_persisted}, errors={total_errors}"
    )
    print(
        f"Measured local runtime delta (median-median): {f_med - b_med:.3f} ms/turn "
        "(limiter: unprofiled across aiosqlite commits, Pydantic wire validation, and ASGI TestClient WS framing)"
    )
    return 0 if total_errors == 0 and total_tokens > 0 and min_persisted >= 42 else 1


if __name__ == "__main__":
    raise SystemExit(main())
