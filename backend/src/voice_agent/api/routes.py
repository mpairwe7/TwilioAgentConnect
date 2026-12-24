"""REST API routes for system status, calls, handoffs, evals, and admin drain."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel

from voice_agent.evals.runner import run_eval_suite
from voice_agent.evals.scenarios import GOLDEN_SCENARIOS

router = APIRouter(prefix="/api")


class ClaimHandoffRequest(BaseModel):
    supervisor_name: str = "On-Duty Fraud Lead"


class DrainRequest(BaseModel):
    draining: bool = True


@router.get("/system/status")
async def get_system_status(request: Request) -> dict[str, Any]:
    state = request.app.state
    calls = await state.durable.list_calls()
    ttft_values = [
        float(c["last_ttft_ms"])
        for c in calls
        if c.get("last_ttft_ms") is not None and c["last_ttft_ms"] > 0
    ]
    ttft_values.sort()
    p50 = round(ttft_values[len(ttft_values) // 2], 2) if ttft_values else None
    p95 = round(ttft_values[int((len(ttft_values) - 1) * 0.95)], 2) if ttft_values else None
    handoffs = await state.durable.list_handoffs()
    queued_handoffs = sum(1 for h in handoffs if h["status"] == "QUEUED")
    tac_info = state.tac_integration.status()

    return {
        "service": "aegis-voice",
        "region": tac_info.region,
        "tac_sdk_version": tac_info.sdk_version,
        "tac_mode": tac_info.mode,
        "twilio_configured": tac_info.twilio_configured,
        "stt_provider": tac_info.stt_provider,
        "stt_fallback_provider": tac_info.stt_fallback_provider,
        "tts_provider": tac_info.tts_provider,
        "tts_voice": tac_info.tts_voice,
        "llm_provider": state.llm.name,
        "hot_state_backend": "redis" if state.settings.redis_url else "in_memory",
        "durable_backend": (
            "postgresql" if state.settings.database_url.startswith("postgres") else "sqlite"
        ),
        "active_calls": state.drain.active_count,
        "total_calls": len(calls),
        "queued_handoffs": queued_handoffs,
        "draining": state.drain.is_draining,
        "p50_ttft_ms": p50,
        "p95_ttft_ms": p95,
        "ttft_budget_ms": state.settings.ttft_budget_ms,
        "ttft_warn_ms": state.settings.ttft_warn_ms,
        "tool_filler_delay_ms": state.settings.tool_filler_delay_ms,
        "tool_timeout_ms": state.settings.tool_timeout_ms,
    }


@router.get("/calls")
async def list_calls(request: Request, status_filter: str | None = None) -> dict[str, Any]:
    calls = await request.app.state.durable.list_calls(status_filter=status_filter)
    return {"calls": calls}


@router.get("/calls/{call_sid}")
async def get_call_detail(call_sid: str, request: Request) -> dict[str, Any]:
    detail: dict[str, Any] | None = await request.app.state.durable.get_call_detail(call_sid)
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Call not found.")
    return detail


@router.post("/calls/{call_sid}/force-handoff")
async def force_handoff(call_sid: str, request: Request) -> dict[str, Any]:
    triggered = await request.app.state.drain.trigger_handoff(call_sid)
    if not triggered:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Call is not currently active on this runtime node.",
        )
    return {"call_sid": call_sid, "handoff_triggered": True}


@router.get("/handoffs")
async def list_handoffs(request: Request) -> dict[str, Any]:
    handoffs = await request.app.state.durable.list_handoffs()
    return {"handoffs": handoffs}


@router.post("/handoffs/{handoff_id}/claim")
async def claim_handoff(
    handoff_id: str, body: ClaimHandoffRequest, request: Request
) -> dict[str, Any]:
    updated: dict[str, Any] | None = await request.app.state.durable.update_handoff_status(
        handoff_id, status="CLAIMED", claimed_by=body.supervisor_name
    )
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Handoff not found.")
    await request.app.state.ops_bus.publish("handoff_updated", updated)
    return updated


@router.post("/handoffs/{handoff_id}/resolve")
async def resolve_handoff(handoff_id: str, request: Request) -> dict[str, Any]:
    updated: dict[str, Any] | None = await request.app.state.durable.update_handoff_status(
        handoff_id, status="RESOLVED"
    )
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Handoff not found.")
    await request.app.state.ops_bus.publish("handoff_updated", updated)
    return updated


@router.get("/evals/scenarios")
async def list_eval_scenarios() -> dict[str, Any]:
    return {
        "scenarios": [
            {
                "scenario_id": s.scenario_id,
                "title": s.title,
                "category": s.category,
                "description": s.description,
                "expected_assertions": list(s.expected_assertions),
                "max_ttft_ms": s.max_ttft_ms,
            }
            for s in GOLDEN_SCENARIOS
        ]
    }


@router.post("/evals/run")
async def trigger_eval_run(request: Request) -> dict[str, Any]:
    report = await run_eval_suite()
    await request.app.state.durable.save_eval_run(report)
    await request.app.state.ops_bus.publish(
        "eval_completed",
        {"run_id": report["run_id"], "passed": report["passed"], "total": report["total"]},
    )
    return report


@router.get("/evals/runs")
async def list_eval_runs(request: Request) -> dict[str, Any]:
    runs = await request.app.state.durable.list_eval_runs(limit=20)
    return {"runs": runs}


@router.post("/admin/drain")
async def set_drain_state(body: DrainRequest, request: Request) -> dict[str, Any]:
    drain = request.app.state.drain
    if body.draining:
        drain.start_drain()
    else:
        drain.cancel_drain()
    await request.app.state.ops_bus.publish(
        "drain_changed",
        {"draining": drain.is_draining, "active_calls": drain.active_count},
    )
    return {"draining": drain.is_draining, "active_calls": drain.active_count}
