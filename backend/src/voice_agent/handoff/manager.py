import html
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field

from voice_agent.guardrails.fsm import GuardrailState
from voice_agent.ops.bus import OpsEventBus
from voice_agent.security.redaction import PIIRedactor
from voice_agent.stores.durable import DurableStore


class HandoffPacket(BaseModel):
    handoff_id: str
    call_sid: str
    reason_code: str
    urgency: str = "HIGH"
    caller_masked: str
    customer_name: str
    verification_status: str
    risk_score: int
    memory_summary: str
    executed_actions: list[str] = Field(default_factory=list)
    recent_turns: list[dict[str, str]] = Field(default_factory=list)
    recommended_next_step: str
    created_at: str


def _recommend_next_step(reason_code: str) -> str:
    recommendations = {
        "high_value_dispute": "Confirm merchant details and finalize high-value dispute above $2,500 automated limit.",
        "verification_lockout": "Perform manual step-up KYC verification before disclosing account data.",
        "high_risk_account_takeover": "Complete SIM-swap and account takeover protocol prior to any card action.",
        "drain_deadline": "Resume caller conversation seamlessly; this server node is draining for deploy.",
        "runtime_error": "Apologize for the brief interruption and resume from the verified actions below.",
        "supervisor_takeover": "Supervisor requested live takeover from the command center.",
        "caller_requested_human": "Greet caller by name without repeating prior questions and resolve open request.",
    }
    return recommendations.get(
        reason_code, "Review executed actions and continue assisting the caller warmly."
    )


class HandoffManager:
    def __init__(self, durable: DurableStore, ops_bus: OpsEventBus) -> None:
        self._durable = durable
        self._ops_bus = ops_bus

    async def initiate_handoff(
        self,
        *,
        call_sid: str,
        reason_code: str,
        caller_masked: str,
        customer_name: str,
        guardrail: GuardrailState,
        memory_entries: list[dict[str, Any]],
        executed_actions: list[str],
        recent_turns: list[dict[str, str]],
        urgency: str = "HIGH",
        handoff_id: str | None = None,
        preserve_existing: bool = False,
    ) -> HandoffPacket:
        resolved_handoff_id = handoff_id or f"HO-{uuid.uuid4().hex[:8].upper()}"
        safe_memory = (
            "; ".join(
                PIIRedactor.redact(str(entry.get("summary", ""))).text
                for entry in memory_entries[:3]
            )
            or "No prior cross-channel history."
        )
        safe_turns = [
            {
                "role": str(turn.get("role", "")),
                "content": PIIRedactor.redact(str(turn.get("content", ""))).text,
            }
            for turn in recent_turns[-6:]
        ]
        safe_actions = [PIIRedactor.redact(action).text for action in executed_actions]

        packet = HandoffPacket(
            handoff_id=resolved_handoff_id,
            call_sid=call_sid,
            reason_code=reason_code,
            urgency=urgency,
            caller_masked=caller_masked,
            customer_name=customer_name or "Unidentified Caller",
            verification_status="VERIFIED" if guardrail.identity_verified else "UNVERIFIED",
            risk_score=guardrail.risk_score,
            memory_summary=safe_memory,
            executed_actions=safe_actions,
            recent_turns=safe_turns,
            recommended_next_step=_recommend_next_step(reason_code),
            created_at=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        )
        record = {
            "handoff_id": packet.handoff_id,
            "call_sid": packet.call_sid,
            "reason_code": packet.reason_code,
            "urgency": packet.urgency,
            "status": "QUEUED",
            "claimed_by": None,
            "packet": packet.model_dump(),
            "created_at": packet.created_at,
        }
        if preserve_existing:
            inserted = await self._durable.save_handoff_if_absent(record)
            if not inserted:
                return packet
        else:
            await self._durable.save_handoff(record)
        await self._durable.append_audit_event(
            call_sid=call_sid,
            event_type="HANDOFF_INITIATED",
            severity="WARN",
            summary=f"Warm handoff {resolved_handoff_id} queued ({reason_code}).",
            metadata={"handoff_id": resolved_handoff_id, "urgency": urgency},
        )
        await self._ops_bus.publish("handoff_created", record)
        return packet

    @staticmethod
    def build_conference_twiml(handoff_data_raw: str) -> str:
        safe_id = f"fallback-{uuid.uuid4().hex[:8]}"
        if handoff_data_raw:
            try:
                parsed = json.loads(handoff_data_raw)
                if isinstance(parsed, dict) and parsed.get("handoff_id"):
                    safe_id = str(parsed["handoff_id"]).replace(" ", "-")[:40]
            except (json.JSONDecodeError, TypeError, ValueError):
                pass
        room_name = html.escape(f"aegis-handoff-{safe_id}", quote=True)
        return (
            '<?xml version="1.0" encoding="UTF-8"?>'
            "<Response>"
            "<Say>Connecting you now to a fraud specialist who already has your verified case summary.</Say>"
            "<Dial>"
            f'<Conference beep="false" statusCallbackEvent="start end join leave">{room_name}</Conference>'
            "</Dial>"
            "</Response>"
        )
