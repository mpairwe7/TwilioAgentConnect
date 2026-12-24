from __future__ import annotations

from voice_agent.guardrails.fsm import CallStage, GuardrailEngine, RiskTier


def test_blocks_sensitive_tools_before_disclosure_and_verification() -> None:
    engine = GuardrailEngine()
    decision_pre_disc = engine.authorize_tool("freeze_card", RiskTier.WRITE_REVERSIBLE)
    assert not decision_pre_disc.allowed
    assert decision_pre_disc.code == "POLICY_DENIED"

    engine.record_disclosure_spoken()
    assert engine.state.stage == CallStage.UNVERIFIED
    decision_unverified = engine.authorize_tool("freeze_card", RiskTier.WRITE_REVERSIBLE)
    assert not decision_unverified.allowed
    assert decision_unverified.code == "POLICY_DENIED"

    pub = engine.authorize_tool("escalate_to_specialist", RiskTier.READ_PUBLIC)
    assert pub.allowed


def test_three_failed_verifications_lockout_to_handoff() -> None:
    engine = GuardrailEngine()
    engine.record_disclosure_spoken()

    d1 = engine.submit_verification_attempt(False, "dtmf_pin")
    d2 = engine.submit_verification_attempt(False, "dtmf_pin")
    d3 = engine.submit_verification_attempt(False, "dtmf_pin")

    assert d1.code == "VERIFICATION_FAILED"
    assert d2.code == "VERIFICATION_FAILED"
    assert d3.code == "VERIFICATION_LOCKOUT"
    assert d3.requires_handoff
    assert engine.state.stage == CallStage.HANDOFF_REQUESTED


def test_high_value_dispute_requires_escalation() -> None:
    engine = GuardrailEngine()
    engine.record_disclosure_spoken()
    engine.submit_verification_attempt(True, "dtmf_pin")

    ok = engine.authorize_tool(
        "open_fraud_dispute", RiskTier.WRITE_HIGH_IMPACT, {"amount_usd": 1200}
    )
    assert ok.allowed

    esc = engine.authorize_tool(
        "open_fraud_dispute", RiskTier.WRITE_HIGH_IMPACT, {"amount_usd": 4200}
    )
    assert not esc.allowed
    assert esc.code == "ESCALATION_REQUIRED"
    assert esc.requires_handoff
    assert engine.state.stage == CallStage.HANDOFF_REQUESTED


def test_high_risk_caller_blocks_high_impact_write() -> None:
    engine = GuardrailEngine()
    engine.record_disclosure_spoken()
    engine.set_risk_score(90)
    engine.submit_verification_attempt(True, "dtmf_pin")

    decision = engine.authorize_tool(
        "open_fraud_dispute", RiskTier.WRITE_HIGH_IMPACT, {"amount_usd": 500}
    )
    assert not decision.allowed
    assert decision.requires_handoff
    assert decision.code == "ESCALATION_REQUIRED"


def test_invalid_dispute_amounts_denied() -> None:
    engine = GuardrailEngine()
    engine.record_disclosure_spoken()
    engine.submit_verification_attempt(True, "dtmf_pin")

    for bad_amount in ("abc", -50, float("nan"), 0, None):
        decision = engine.authorize_tool(
            "open_fraud_dispute",
            RiskTier.WRITE_HIGH_IMPACT,
            {"amount_usd": bad_amount},
        )
        assert not decision.allowed
        assert decision.code == "POLICY_DENIED"
