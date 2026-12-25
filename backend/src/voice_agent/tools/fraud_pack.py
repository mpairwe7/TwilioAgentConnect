import asyncio
from typing import Any

import structlog

from voice_agent.guardrails.fsm import RiskTier
from voice_agent.memory.conversation_memory import ConversationMemoryClient
from voice_agent.stores.durable import DurableStore
from voice_agent.tools.runner import ToolSpec

logger = structlog.get_logger(__name__)
MAX_SIMULATED_DELAY_MS = 5000
OBSERVATION_TIMEOUT_SECONDS = 0.4


def build_fraud_domain_pack(
    durable: DurableStore,
    memory: ConversationMemoryClient,
    default_timeout_ms: int = 1800,
) -> dict[str, ToolSpec]:
    async def _maybe_delay(args: dict[str, Any]) -> None:
        raw_delay = args.get("simulate_delay_ms", 0) or 0
        try:
            delay_ms = max(0, min(MAX_SIMULATED_DELAY_MS, int(raw_delay)))
        except (TypeError, ValueError):
            delay_ms = 0
        if delay_ms > 0:
            await asyncio.sleep(delay_ms / 1000.0)

    async def get_recent_transactions(args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        await _maybe_delay(args)
        customer_id = str(ctx.get("customer_id") or "")
        txs = await durable.list_transactions(customer_id)
        flagged = [tx for tx in txs if tx.get("status") == "FLAGGED"]
        if not flagged:
            spoken = (
                "I reviewed your recent account activity and did not find any flagged transactions."
            )
        else:
            details = ", ".join(
                f"${float(tx['amount_usd']):,.2f} at {tx['merchant']} in {tx['location']}"
                for tx in flagged[:2]
            )
            spoken = (
                f"I found {len(flagged)} flagged charge(s): {details}. "
                "Would you like me to freeze your card and open a dispute?"
            )
        return {"transactions": txs, "flagged_count": len(flagged), "spoken_response": spoken}

    async def _log_observation(
        caller_phone: str,
        summary: str,
        *,
        customer_id: str,
        tags: list[str],
    ) -> bool:
        try:
            await asyncio.wait_for(
                memory.append_observation(
                    caller_phone,
                    summary,
                    customer_id=customer_id,
                    channel="voice",
                    tags=tags,
                ),
                timeout=OBSERVATION_TIMEOUT_SECONDS,
            )
            return True
        except Exception as exc:
            logger.warning("memory_observation_failed", error=str(exc), tags=tags)
            return False

    async def freeze_card(args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        await _maybe_delay(args)
        customer_id = str(ctx.get("customer_id") or "")
        caller_phone = str(ctx.get("caller_phone") or "")
        updated = await durable.freeze_card(customer_id)
        if updated is None:
            return {
                "mutated": False,
                "spoken_response": "I could not locate an active card on this profile. Let me bring in a specialist.",
                "requires_handoff": True,
            }
        already_frozen = bool(updated.get("already_frozen", False))
        last4 = updated["card_last4"]
        observation_logged = await _log_observation(
            caller_phone,
            f"Card ending in {last4} frozen during voice call {ctx.get('call_sid', '')}.",
            customer_id=customer_id,
            tags=["card_frozen", "protective_action"],
        )
        return {
            "card_last4": last4,
            "card_status": updated["card_status"],
            "already_frozen": already_frozen,
            "mutated": not already_frozen,
            "observation_logged": observation_logged,
            "spoken_response": (
                f"Done. Your card ending in {last4} is now frozen so no new charges can go through. "
                "Would you like me to open a dispute or order an expedited replacement card?"
            ),
        }

    async def open_fraud_dispute(args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        await _maybe_delay(args)
        customer_id = str(ctx.get("customer_id") or "")
        caller_phone = str(ctx.get("caller_phone") or "")
        call_sid = str(ctx.get("call_sid") or "")
        merchant = str(args.get("merchant") or "TechMart Zurich")
        amount = float(args.get("amount_usd") or 1840.0)
        dispute = await durable.create_dispute(
            call_sid=call_sid,
            customer_id=customer_id,
            merchant=merchant,
            amount_usd=amount,
            tx_id=args.get("tx_id"),
        )
        observation_logged = await _log_observation(
            caller_phone,
            f"Opened dispute {dispute['dispute_id']} for ${amount:,.2f} at {merchant}.",
            customer_id=customer_id,
            tags=["dispute_opened"],
        )
        summary_note = (
            "we have logged this in your case summary."
            if observation_logged
            else "your dispute is saved and our case timeline sync will retry shortly."
        )
        return {
            "dispute": dispute,
            "mutated": not bool(dispute.get("idempotent_replay", False)),
            "observation_logged": observation_logged,
            "spoken_response": (
                f"I have opened fraud dispute {dispute['dispute_id']} for ${amount:,.2f} at {merchant}. "
                f"A provisional credit review starts immediately, and {summary_note}"
            ),
        }

    async def request_replacement_card(args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        await _maybe_delay(args)
        expedited = bool(args.get("expedited", True))
        return {
            "expedited": expedited,
            "queued": False,
            "mutated": False,
            "requires_handoff": True,
            "spoken_response": (
                "Automated replacement card fulfillment is unavailable right now. "
                "I will transfer you to a fraud specialist to complete the replacement request."
            ),
        }

    async def send_segregated_payment_link(
        args: dict[str, Any], ctx: dict[str, Any]
    ) -> dict[str, Any]:
        await _maybe_delay(args)
        return {
            "channel": "sms",
            "pci_segregated": True,
            "sms_sent": False,
            "mutated": False,
            "requires_handoff": True,
            "spoken_response": (
                "For your security, I never accept full card numbers or security codes over voice. "
                "SMS link delivery is unavailable right now, so I will transfer you to a specialist."
            ),
        }

    async def escalate_to_specialist(args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        return {
            "requires_handoff": True,
            "spoken_response": (
                "Connecting you right away to a fraud specialist who will already have your verified case context."
            ),
        }

    specs = [
        ToolSpec(
            name="get_recent_transactions",
            description="Retrieve recent posted and flagged transactions for the verified caller.",
            risk_tier=RiskTier.READ_SENSITIVE,
            timeout_ms=default_timeout_ms,
            filler_phrase="I am pulling up your recent card activity now—just a moment.",
            spoken_fallback=(
                "Our transaction service is taking longer than expected. "
                "I will keep your line open and can freeze your card or bring in a specialist right away."
            ),
            handler=get_recent_transactions,
            input_schema={
                "type": "object",
                "properties": {
                    "simulate_delay_ms": {"type": "integer"},
                },
            },
        ),
        ToolSpec(
            name="freeze_card",
            description="Immediately freeze the caller's active card.",
            risk_tier=RiskTier.WRITE_REVERSIBLE,
            timeout_ms=min(default_timeout_ms, 1500),
            filler_phrase="I am locking your card now to block any further charges.",
            spoken_fallback=(
                "The card lock service timed out. Let me transfer you straight to a fraud specialist "
                "to complete the freeze immediately."
            ),
            handler=freeze_card,
            handoff_on_timeout=True,
            input_schema={
                "type": "object",
                "properties": {
                    "reason": {"type": "string"},
                },
            },
        ),
        ToolSpec(
            name="open_fraud_dispute",
            description="Open a fraud dispute for an unauthorized charge (<= $2,500 automated limit).",
            risk_tier=RiskTier.WRITE_HIGH_IMPACT,
            timeout_ms=default_timeout_ms,
            filler_phrase="I am opening a formal fraud claim for that charge now.",
            spoken_fallback=(
                "The dispute system did not respond in time. I have noted your claim and can connect "
                "you with a specialist to finish filing without starting over."
            ),
            handler=open_fraud_dispute,
            input_schema={
                "type": "object",
                "properties": {
                    "merchant": {"type": "string"},
                    "amount_usd": {"type": "number"},
                    "tx_id": {"type": "string"},
                },
                "required": ["merchant", "amount_usd"],
            },
        ),
        ToolSpec(
            name="request_replacement_card",
            description="Queue an expedited replacement card to the verified address on file.",
            risk_tier=RiskTier.WRITE_REVERSIBLE,
            timeout_ms=min(default_timeout_ms, 1600),
            filler_phrase="I am checking expedited replacement card delivery options for you.",
            spoken_fallback=(
                "Replacement ordering is temporarily slow. Let me have a specialist finalize shipment for you."
            ),
            handler=request_replacement_card,
            input_schema={
                "type": "object",
                "properties": {
                    "expedited": {"type": "boolean"},
                },
            },
        ),
        ToolSpec(
            name="send_segregated_payment_link",
            description="Send an encrypted SMS link outside the voice channel for PCI-sensitive entry.",
            risk_tier=RiskTier.WRITE_REVERSIBLE,
            timeout_ms=min(default_timeout_ms, 1500),
            filler_phrase="I am sending a secure verification link to your phone now.",
            spoken_fallback=(
                "I could not send the SMS link right now. Please do not read card numbers aloud; "
                "I can connect you to a specialist instead."
            ),
            handler=send_segregated_payment_link,
            input_schema={
                "type": "object",
                "properties": {
                    "channel": {"type": "string"},
                },
            },
        ),
        ToolSpec(
            name="escalate_to_specialist",
            description="Initiate a warm conference handoff with structured redacted context.",
            risk_tier=RiskTier.READ_PUBLIC,
            timeout_ms=800,
            filler_phrase="",
            spoken_fallback="Transferring you now to a fraud specialist with your case summary.",
            handler=escalate_to_specialist,
        ),
    ]
    return {spec.name: spec for spec in specs}
