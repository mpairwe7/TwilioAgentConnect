from __future__ import annotations

from voice_agent.config import Settings
from voice_agent.memory.conversation_memory import LocalCanonicalMemoryClient
from voice_agent.services.twilio_trust import CallerTrustService
from voice_agent.stores.durable import SQLiteDurableStore


async def test_memory_redacts_pii_and_recalls_seeded_context() -> None:
    store = SQLiteDurableStore(":memory:")
    await store.init_schema()
    memory = LocalCanonicalMemoryClient(store)

    ctx = await memory.load_context("+15550100100")
    assert len(ctx.entries) >= 2
    assert "TechMart Zurich" in ctx.prompt_summary()

    await memory.append_observation(
        "+15550100100",
        "Caller mentioned card 4111 1111 1111 1111",
        channel="voice",
    )
    after = await memory.load_context("+15550100100")
    assert "4111" not in after.prompt_summary()
    assert "[REDACTED_PAN]" in after.prompt_summary()
    await store.close()


async def test_caller_trust_assessment_and_pin_verify() -> None:
    trust = CallerTrustService(Settings(app_env="local"))
    high = await trust.assess_caller("+15550199999")
    assert high.risk_score >= 85
    assert high.sim_swap_risk == "HIGH"

    low = await trust.assess_caller("+15550100100")
    assert low.risk_score < 50

    ok_pin, method = await trust.verify_code(phone="+15550100100", code="4821")
    assert ok_pin is True and method == "dtmf_pin"

    bad_pin, _ = await trust.verify_code(phone="+15550100100", code="0000")
    assert bad_pin is False

    prod_trust = CallerTrustService(Settings(app_env="production"))
    prod_ok, prod_method = await prod_trust.verify_code(
        phone="+15550100999", code="4821", customer=None
    )
    assert prod_ok is False
    assert prod_method == "missing_customer_profile"
