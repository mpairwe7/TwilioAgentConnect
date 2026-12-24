from __future__ import annotations

import asyncio

from voice_agent.stores.durable import SQLiteDurableStore
from voice_agent.stores.hot_state import InMemoryHotStateStore


async def test_hot_state_ttl_and_rate_limit() -> None:
    store = InMemoryHotStateStore()
    await store.save_session("CA1", {"stage": "UNVERIFIED"}, ttl_seconds=1)
    assert await store.get_session("CA1") == {"stage": "UNVERIFIED"}
    assert await store.list_active_call_sids() == ["CA1"]
    assert await store.increment_rate_limit("caller1", window_seconds=60) == 1
    assert await store.increment_rate_limit("caller1", window_seconds=60) == 2

    await store.save_session("CA2", {"stage": "VERIFIED"}, ttl_seconds=0)
    await asyncio.sleep(0.02)
    assert await store.get_session("CA2") is None
    await store.close()


async def test_sqlite_durable_store_seed_and_crud() -> None:
    store = SQLiteDurableStore(":memory:")
    await store.init_schema()

    cust = await store.get_customer_by_phone("+15550100100")
    assert cust is not None
    assert cust["full_name"] == "Maya Lin"

    txs = await store.list_transactions(cust["customer_id"])
    assert len(txs) >= 2

    mem = await store.list_memory("+15550100100")
    assert len(mem) >= 2

    frozen = await store.freeze_card(cust["customer_id"])
    assert frozen is not None and frozen["card_status"] == "FROZEN"

    dispute = await store.create_dispute("CA_TEST", cust["customer_id"], "TechMart Zurich", 1840.0)
    assert dispute["dispute_id"].startswith("DSP-")
    await store.close()
