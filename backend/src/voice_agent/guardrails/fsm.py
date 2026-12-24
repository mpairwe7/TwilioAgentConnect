import math
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

HIGH_VALUE_DISPUTE_THRESHOLD_USD = 2500.0
ACCOUNT_TAKEOVER_RISK_THRESHOLD = 85


class CallStage(StrEnum):
    GREETING = "GREETING"
    DISCLOSURE_REQUIRED = "DISCLOSURE_REQUIRED"
    UNVERIFIED = "UNVERIFIED"
    VERIFYING = "VERIFYING"
    VERIFIED = "VERIFIED"
    HANDOFF_REQUESTED = "HANDOFF_REQUESTED"
    HANDOFF_IN_PROGRESS = "HANDOFF_IN_PROGRESS"
    CLOSED = "CLOSED"


class RiskTier(StrEnum):
    READ_PUBLIC = "READ_PUBLIC"
    READ_SENSITIVE = "READ_SENSITIVE"
    WRITE_REVERSIBLE = "WRITE_REVERSIBLE"
    WRITE_HIGH_IMPACT = "WRITE_HIGH_IMPACT"


class GuardrailState(BaseModel):
    stage: CallStage = CallStage.DISCLOSURE_REQUIRED
    disclosure_spoken: bool = False
    disclosure_acknowledged: bool = False
    identity_verified: bool = False
    verification_method: str | None = None
    failed_verification_attempts: int = 0
    max_verification_attempts: int = 3
    risk_score: int = 0
    handoff_reason: str | None = None
    handoff_reason_code: str | None = None
    pii_redaction_count: int = 0
    active_locks: list[str] = Field(
        default_factory=lambda: [
            "disclosure_required",
            "identity_verification_required",
            "pci_no_pan_over_voice",
        ]
    )


class PolicyDecision(BaseModel):
    allowed: bool
    code: str
    reason: str
    requires_handoff: bool = False


class GuardrailEngine:
    def __init__(self, state: GuardrailState | None = None) -> None:
        self.state = state or GuardrailState()
        self._sync_locks()

    def _sync_locks(self) -> None:
        locks: list[str] = ["pci_no_pan_over_voice"]
        if not self.state.disclosure_spoken:
            locks.append("disclosure_required")
        if not self.state.identity_verified:
            locks.append("identity_verification_required")
        if self.state.risk_score >= ACCOUNT_TAKEOVER_RISK_THRESHOLD:
            locks.append("high_risk_specialist_review")
        self.state.active_locks = locks

    def record_disclosure_spoken(self) -> GuardrailState:
        self.state.disclosure_spoken = True
        if self.state.stage in (CallStage.GREETING, CallStage.DISCLOSURE_REQUIRED):
            self.state.stage = CallStage.UNVERIFIED
        self._sync_locks()
        return self.state

    def begin_verification(self) -> GuardrailState:
        if self.state.disclosure_spoken and not self.state.identity_verified:
            if self.state.stage not in (
                CallStage.HANDOFF_REQUESTED,
                CallStage.HANDOFF_IN_PROGRESS,
                CallStage.CLOSED,
            ):
                self.state.stage = CallStage.VERIFYING
        return self.state

    def submit_verification_attempt(self, matched: bool, method: str) -> PolicyDecision:
        if self.state.stage in (
            CallStage.HANDOFF_REQUESTED,
            CallStage.HANDOFF_IN_PROGRESS,
            CallStage.CLOSED,
        ):
            return PolicyDecision(
                allowed=False,
                code="INVALID_STAGE",
                reason="Verification is unavailable during handoff or after call closure.",
                requires_handoff=self.state.stage == CallStage.HANDOFF_REQUESTED,
            )

        if matched:
            self.state.identity_verified = True
            self.state.verification_method = method
            self.state.stage = CallStage.VERIFIED
            self._sync_locks()
            return PolicyDecision(
                allowed=True,
                code="VERIFIED",
                reason=f"Caller identity verified via {method}.",
            )

        self.state.failed_verification_attempts += 1
        self.state.stage = CallStage.VERIFYING
        if self.state.failed_verification_attempts >= self.state.max_verification_attempts:
            self.request_handoff(
                reason_code="verification_lockout",
                summary="Caller exceeded maximum verification attempts.",
            )
            return PolicyDecision(
                allowed=False,
                code="VERIFICATION_LOCKOUT",
                reason=(
                    "Maximum verification attempts reached. "
                    "Transferring caller to a fraud specialist."
                ),
                requires_handoff=True,
            )

        remaining = self.state.max_verification_attempts - self.state.failed_verification_attempts
        return PolicyDecision(
            allowed=False,
            code="VERIFICATION_FAILED",
            reason=f"That code did not match. You have {remaining} attempt(s) remaining.",
        )

    def authorize_tool(
        self,
        tool_name: str,
        risk_tier: RiskTier,
        args: dict[str, Any] | None = None,
    ) -> PolicyDecision:
        payload = args or {}

        if risk_tier == RiskTier.READ_PUBLIC:
            return PolicyDecision(
                allowed=True,
                code="AUTHORIZED_PUBLIC",
                reason=f"{tool_name} is permitted without elevated verification.",
            )

        if not self.state.disclosure_spoken:
            return PolicyDecision(
                allowed=False,
                code="POLICY_DENIED",
                reason="Recorded-call disclosure must be delivered before accessing account tools.",
            )

        if not self.state.identity_verified:
            return PolicyDecision(
                allowed=False,
                code="POLICY_DENIED",
                reason=(
                    f"Blocked {tool_name}: caller identity has not been verified. "
                    "Prompt the caller for their 4-digit PIN via keypad first."
                ),
            )

        if self.state.stage in (
            CallStage.HANDOFF_REQUESTED,
            CallStage.HANDOFF_IN_PROGRESS,
            CallStage.CLOSED,
        ):
            return PolicyDecision(
                allowed=False,
                code="POLICY_DENIED",
                reason=f"Blocked {tool_name}: call is in stage {self.state.stage.value}.",
                requires_handoff=self.state.stage == CallStage.HANDOFF_REQUESTED,
            )

        if tool_name == "open_fraud_dispute":
            raw_amount = payload.get("amount_usd")
            try:
                amount = float(raw_amount) if raw_amount is not None else -1.0
            except (TypeError, ValueError):
                amount = -1.0
            if not math.isfinite(amount) or amount <= 0:
                return PolicyDecision(
                    allowed=False,
                    code="POLICY_DENIED",
                    reason="Dispute amount must be a positive finite dollar value.",
                )
            if amount > HIGH_VALUE_DISPUTE_THRESHOLD_USD:
                self.request_handoff(
                    reason_code="high_value_dispute",
                    summary=f"Dispute of ${amount:,.2f} exceeds automated authority limit.",
                )
                return PolicyDecision(
                    allowed=False,
                    code="ESCALATION_REQUIRED",
                    reason=(
                        f"Dispute amount ${amount:,.2f} exceeds the "
                        f"${HIGH_VALUE_DISPUTE_THRESHOLD_USD:,.0f} automated limit. "
                        "Warm handoff to a senior fraud specialist is required."
                    ),
                    requires_handoff=True,
                )

        if (
            risk_tier == RiskTier.WRITE_HIGH_IMPACT
            and self.state.risk_score >= ACCOUNT_TAKEOVER_RISK_THRESHOLD
        ):
            self.request_handoff(
                reason_code="high_risk_account_takeover",
                summary="High risk score requires specialist review before high-impact action.",
            )
            return PolicyDecision(
                allowed=False,
                code="ESCALATION_REQUIRED",
                reason="Elevated account risk requires a specialist to finalize this action.",
                requires_handoff=True,
            )

        return PolicyDecision(
            allowed=True,
            code="AUTHORIZED",
            reason=f"Authorized {tool_name} under tier {risk_tier.value}.",
        )

    def set_risk_score(self, score: int) -> None:
        self.state.risk_score = max(0, min(100, score))
        self._sync_locks()

    def record_redactions(self, count: int) -> None:
        if count > 0:
            self.state.pii_redaction_count += count

    def request_handoff(self, reason_code: str, summary: str) -> GuardrailState:
        self.state.stage = CallStage.HANDOFF_REQUESTED
        self.state.handoff_reason_code = reason_code
        self.state.handoff_reason = f"{reason_code}: {summary}" if summary else reason_code
        self._sync_locks()
        return self.state

    def mark_handoff_in_progress(self) -> GuardrailState:
        self.state.stage = CallStage.HANDOFF_IN_PROGRESS
        self._sync_locks()
        return self.state

    def close(self) -> GuardrailState:
        self.state.stage = CallStage.CLOSED
        self._sync_locks()
        return self.state
