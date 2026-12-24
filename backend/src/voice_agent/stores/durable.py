"""Durable canonical store interfaces plus SQLite (local) and PostgreSQL (prod) adapters."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

import aiosqlite
import asyncpg

SEED_CUSTOMERS: list[dict[str, Any]] = [
    {
        "customer_id": "cust_maya_lin",
        "phone": "+15550100100",
        "full_name": "Maya Lin",
        "card_last4": "4921",
        "card_status": "ACTIVE",
        "pin": "4821",
        "otp": "123456",
        "risk_tier": "STANDARD",
    },
    {
        "customer_id": "cust_david_okafor",
        "phone": "+15550100200",
        "full_name": "David Okafor",
        "card_last4": "8834",
        "card_status": "ACTIVE",
        "pin": "4821",
        "otp": "123456",
        "risk_tier": "STANDARD",
    },
    {
        "customer_id": "cust_high_risk",
        "phone": "+15550199999",
        "full_name": "Elena Vance",
        "card_last4": "1047",
        "card_status": "ACTIVE",
        "pin": "4821",
        "otp": "123456",
        "risk_tier": "ELEVATED",
    },
]

SEED_TRANSACTIONS: list[dict[str, Any]] = [
    {
        "tx_id": "tx_1001",
        "customer_id": "cust_maya_lin",
        "merchant": "TechMart Zurich",
        "amount_usd": 1840.00,
        "location": "Zurich, CH",
        "status": "FLAGGED",
        "occurred_at": "2026-12-24T22:48:00Z",
    },
    {
        "tx_id": "tx_1002",
        "customer_id": "cust_maya_lin",
        "merchant": "Nordic Electronics Online",
        "amount_usd": 4200.00,
        "location": "Stockholm, SE",
        "status": "FLAGGED",
        "occurred_at": "2026-12-24T22:55:00Z",
    },
    {
        "tx_id": "tx_1003",
        "customer_id": "cust_maya_lin",
        "merchant": "Blue Bottle Coffee",
        "amount_usd": 7.85,
        "location": "San Francisco, US",
        "status": "POSTED",
        "occurred_at": "2026-12-24T16:12:00Z",
    },
    {
        "tx_id": "tx_2001",
        "customer_id": "cust_david_okafor",
        "merchant": "Apex Luxury Air",
        "amount_usd": 3120.50,
        "location": "London, UK",
        "status": "FLAGGED",
        "occurred_at": "2026-12-24T21:19:00Z",
    },
    {
        "tx_id": "tx_3001",
        "customer_id": "cust_high_risk",
        "merchant": "CryptoSwap Direct",
        "amount_usd": 2950.00,
        "location": "Unknown",
        "status": "FLAGGED",
        "occurred_at": "2026-12-24T22:30:00Z",
    },
]

SEED_MEMORY: list[dict[str, Any]] = [
    {
        "memory_id": "mem_seed_1",
        "customer_id": "cust_maya_lin",
        "caller_phone": "+15550100100",
        "channel": "sms",
        "summary": "SMS fraud alert sent 14m ago for $1,840.00 charge at TechMart Zurich.",
        "tags": '["fraud_alert","sms","zurich"]',
        "created_at": "2026-12-24T22:49:00Z",
    },
    {
        "memory_id": "mem_seed_2",
        "customer_id": "cust_maya_lin",
        "caller_phone": "+15550100100",
        "channel": "app",
        "summary": "Cardholder replied NO to push notification for Nordic Electronics Online ($4,200.00).",
        "tags": '["declined_recognition","high_value"]',
        "created_at": "2026-12-24T22:57:00Z",
    },
    {
        "memory_id": "mem_seed_3",
        "customer_id": "cust_high_risk",
        "caller_phone": "+15550199999",
        "channel": "security",
        "summary": "Carrier SIM-swap signal detected in past 48 hours; heightened specialist review active.",
        "tags": '["sim_swap","elevated_risk"]',
        "created_at": "2026-12-24T20:10:00Z",
    },
]

_SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    customer_id TEXT PRIMARY KEY,
    phone TEXT UNIQUE NOT NULL,
    full_name TEXT NOT NULL,
    card_last4 TEXT NOT NULL,
    card_status TEXT NOT NULL,
    pin TEXT NOT NULL,
    otp TEXT NOT NULL,
    risk_tier TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS transactions (
    tx_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    merchant TEXT NOT NULL,
    amount_usd REAL NOT NULL,
    location TEXT NOT NULL,
    status TEXT NOT NULL,
    occurred_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS disputes (
    dispute_id TEXT PRIMARY KEY,
    call_sid TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    tx_id TEXT,
    merchant TEXT NOT NULL,
    amount_usd REAL NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS calls (
    call_sid TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    caller_phone TEXT NOT NULL,
    caller_masked TEXT NOT NULL,
    customer_id TEXT,
    customer_name TEXT,
    stage TEXT NOT NULL,
    status TEXT NOT NULL,
    guardrail_json TEXT NOT NULL,
    avg_ttft_ms REAL,
    last_ttft_ms REAL,
    started_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    ended_at TEXT
);

CREATE TABLE IF NOT EXISTS turns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    call_sid TEXT NOT NULL,
    turn_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    interrupted INTEGER NOT NULL DEFAULT 0,
    utterance_until_interrupt TEXT,
    latency_json TEXT,
    tool_events_json TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    call_sid TEXT NOT NULL,
    event_type TEXT NOT NULL,
    severity TEXT NOT NULL,
    summary TEXT NOT NULL,
    metadata_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS wire_frames (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    call_sid TEXT NOT NULL,
    direction TEXT NOT NULL,
    frame_type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS memory_entries (
    memory_id TEXT PRIMARY KEY,
    customer_id TEXT,
    caller_phone TEXT NOT NULL,
    channel TEXT NOT NULL,
    summary TEXT NOT NULL,
    tags TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS handoffs (
    handoff_id TEXT PRIMARY KEY,
    call_sid TEXT NOT NULL,
    reason_code TEXT NOT NULL,
    urgency TEXT NOT NULL,
    status TEXT NOT NULL,
    claimed_by TEXT,
    packet_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS eval_runs (
    run_id TEXT PRIMARY KEY,
    passed INTEGER NOT NULL,
    total INTEGER NOT NULL,
    pass_rate REAL NOT NULL,
    p50_ttft_ms REAL,
    p95_ttft_ms REAL,
    results_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""

_POSTGRES_SCHEMA = _SQLITE_SCHEMA.replace(
    "INTEGER PRIMARY KEY AUTOINCREMENT",
    "BIGSERIAL PRIMARY KEY",
).replace("REAL", "DOUBLE PRECISION")


def _utcnow_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


class DurableStore(Protocol):
    async def init_schema(self) -> None: ...

    async def upsert_call(self, call: dict[str, Any]) -> None: ...

    async def append_turn(
        self,
        call_sid: str,
        turn_id: int,
        role: str,
        content: str,
        *,
        interrupted: bool = False,
        utterance_until_interrupt: str | None = None,
        latency: dict[str, Any] | None = None,
        tool_events: list[dict[str, Any]] | None = None,
    ) -> int: ...

    async def truncate_assistant_turn(
        self, call_sid: str, turn_id: int, utterance_until_interrupt: str
    ) -> None: ...

    async def append_audit_event(
        self,
        call_sid: str,
        event_type: str,
        severity: str,
        summary: str,
        metadata: dict[str, Any] | None = None,
    ) -> None: ...

    async def append_wire_frame(
        self, call_sid: str, direction: str, frame_type: str, payload: dict[str, Any]
    ) -> None: ...

    async def list_calls(self, status_filter: str | None = None) -> list[dict[str, Any]]: ...

    async def get_call_detail(self, call_sid: str) -> dict[str, Any] | None: ...

    async def get_customer_by_phone(self, phone: str) -> dict[str, Any] | None: ...

    async def list_transactions(self, customer_id: str) -> list[dict[str, Any]]: ...

    async def freeze_card(self, customer_id: str) -> dict[str, Any] | None: ...

    async def create_dispute(
        self,
        call_sid: str,
        customer_id: str,
        merchant: str,
        amount_usd: float,
        tx_id: str | None = None,
    ) -> dict[str, Any]: ...

    async def list_memory(self, caller_phone: str) -> list[dict[str, Any]]: ...

    async def append_memory(
        self,
        caller_phone: str,
        summary: str,
        *,
        customer_id: str | None = None,
        channel: str = "voice",
        tags: list[str] | None = None,
    ) -> dict[str, Any]: ...

    async def save_handoff(self, handoff: dict[str, Any]) -> None: ...

    async def update_handoff_status(
        self, handoff_id: str, status: str, claimed_by: str | None = None
    ) -> dict[str, Any] | None: ...

    async def list_handoffs(self) -> list[dict[str, Any]]: ...

    async def save_eval_run(self, eval_run: dict[str, Any]) -> None: ...

    async def list_eval_runs(self, limit: int = 20) -> list[dict[str, Any]]: ...

    async def close(self) -> None: ...


class SQLiteDurableStore:
    """Zero-Docker async SQLite durable store for local dev, tests, and evals."""

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        self._conn: aiosqlite.Connection | None = None

    async def _get_conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            if self._db_path != ":memory:":
                Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
            self._conn = await aiosqlite.connect(self._db_path)
            self._conn.row_factory = aiosqlite.Row
        return self._conn

    async def init_schema(self) -> None:
        conn = await self._get_conn()
        await conn.executescript(_SQLITE_SCHEMA)
        for cust in SEED_CUSTOMERS:
            await conn.execute(
                """
                INSERT OR IGNORE INTO customers
                (customer_id, phone, full_name, card_last4, card_status, pin, otp, risk_tier)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cust["customer_id"],
                    cust["phone"],
                    cust["full_name"],
                    cust["card_last4"],
                    cust["card_status"],
                    cust["pin"],
                    cust["otp"],
                    cust["risk_tier"],
                ),
            )
        for tx in SEED_TRANSACTIONS:
            await conn.execute(
                """
                INSERT OR IGNORE INTO transactions
                (tx_id, customer_id, merchant, amount_usd, location, status, occurred_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tx["tx_id"],
                    tx["customer_id"],
                    tx["merchant"],
                    tx["amount_usd"],
                    tx["location"],
                    tx["status"],
                    tx["occurred_at"],
                ),
            )
        for mem in SEED_MEMORY:
            await conn.execute(
                """
                INSERT OR IGNORE INTO memory_entries
                (memory_id, customer_id, caller_phone, channel, summary, tags, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    mem["memory_id"],
                    mem["customer_id"],
                    mem["caller_phone"],
                    mem["channel"],
                    mem["summary"],
                    mem["tags"],
                    mem["created_at"],
                ),
            )
        await conn.commit()

    async def upsert_call(self, call: dict[str, Any]) -> None:
        conn = await self._get_conn()
        now = _utcnow_iso()
        await conn.execute(
            """
            INSERT INTO calls (
                call_sid, session_id, caller_phone, caller_masked, customer_id, customer_name,
                stage, status, guardrail_json, avg_ttft_ms, last_ttft_ms, started_at, updated_at, ended_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(call_sid) DO UPDATE SET
                stage = excluded.stage,
                status = excluded.status,
                customer_id = excluded.customer_id,
                customer_name = excluded.customer_name,
                guardrail_json = excluded.guardrail_json,
                avg_ttft_ms = excluded.avg_ttft_ms,
                last_ttft_ms = excluded.last_ttft_ms,
                updated_at = excluded.updated_at,
                ended_at = excluded.ended_at
            """,
            (
                call["call_sid"],
                call["session_id"],
                call["caller_phone"],
                call["caller_masked"],
                call.get("customer_id"),
                call.get("customer_name"),
                call["stage"],
                call["status"],
                json.dumps(call["guardrail"]),
                call.get("avg_ttft_ms"),
                call.get("last_ttft_ms"),
                call.get("started_at", now),
                now,
                call.get("ended_at"),
            ),
        )
        await conn.commit()

    async def append_turn(
        self,
        call_sid: str,
        turn_id: int,
        role: str,
        content: str,
        *,
        interrupted: bool = False,
        utterance_until_interrupt: str | None = None,
        latency: dict[str, Any] | None = None,
        tool_events: list[dict[str, Any]] | None = None,
    ) -> int:
        conn = await self._get_conn()
        cursor = await conn.execute(
            """
            INSERT INTO turns (
                call_sid, turn_id, role, content, interrupted,
                utterance_until_interrupt, latency_json, tool_events_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                call_sid,
                turn_id,
                role,
                content,
                1 if interrupted else 0,
                utterance_until_interrupt,
                json.dumps(latency) if latency is not None else None,
                json.dumps(tool_events or []),
                _utcnow_iso(),
            ),
        )
        await conn.commit()
        return int(cursor.lastrowid or 0)

    async def truncate_assistant_turn(
        self, call_sid: str, turn_id: int, utterance_until_interrupt: str
    ) -> None:
        conn = await self._get_conn()
        await conn.execute(
            """
            UPDATE turns
            SET content = ?, interrupted = 1, utterance_until_interrupt = ?
            WHERE call_sid = ? AND turn_id = ? AND role = 'assistant'
            """,
            (utterance_until_interrupt, utterance_until_interrupt, call_sid, turn_id),
        )
        await conn.commit()

    async def append_audit_event(
        self,
        call_sid: str,
        event_type: str,
        severity: str,
        summary: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        conn = await self._get_conn()
        await conn.execute(
            """
            INSERT INTO audit_events (call_sid, event_type, severity, summary, metadata_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (call_sid, event_type, severity, summary, json.dumps(metadata or {}), _utcnow_iso()),
        )
        await conn.commit()

    async def append_wire_frame(
        self, call_sid: str, direction: str, frame_type: str, payload: dict[str, Any]
    ) -> None:
        conn = await self._get_conn()
        await conn.execute(
            """
            INSERT INTO wire_frames (call_sid, direction, frame_type, payload_json, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (call_sid, direction, frame_type, json.dumps(payload), _utcnow_iso()),
        )
        await conn.commit()

    async def list_calls(self, status_filter: str | None = None) -> list[dict[str, Any]]:
        conn = await self._get_conn()
        if status_filter and status_filter.lower() != "all":
            cursor = await conn.execute(
                "SELECT * FROM calls WHERE LOWER(status) = LOWER(?) ORDER BY updated_at DESC",
                (status_filter,),
            )
        else:
            cursor = await conn.execute("SELECT * FROM calls ORDER BY updated_at DESC")
        rows = await cursor.fetchall()
        return [
            {
                "call_sid": r["call_sid"],
                "session_id": r["session_id"],
                "caller_masked": r["caller_masked"],
                "customer_id": r["customer_id"],
                "customer_name": r["customer_name"],
                "stage": r["stage"],
                "status": r["status"],
                "guardrail": json.loads(r["guardrail_json"]),
                "avg_ttft_ms": r["avg_ttft_ms"],
                "last_ttft_ms": r["last_ttft_ms"],
                "started_at": r["started_at"],
                "updated_at": r["updated_at"],
                "ended_at": r["ended_at"],
            }
            for r in rows
        ]

    async def get_call_detail(self, call_sid: str) -> dict[str, Any] | None:
        conn = await self._get_conn()
        cursor = await conn.execute("SELECT * FROM calls WHERE call_sid = ?", (call_sid,))
        row = await cursor.fetchone()
        if row is None:
            return None

        turns_cur = await conn.execute(
            "SELECT * FROM turns WHERE call_sid = ? ORDER BY id ASC", (call_sid,)
        )
        audit_cur = await conn.execute(
            "SELECT * FROM audit_events WHERE call_sid = ? ORDER BY id DESC", (call_sid,)
        )
        frames_cur = await conn.execute(
            "SELECT * FROM wire_frames WHERE call_sid = ? ORDER BY id DESC LIMIT 120", (call_sid,)
        )
        mem_rows = await self.list_memory(row["caller_phone"])
        turns = [
            {
                "id": t["id"],
                "turn_id": t["turn_id"],
                "role": t["role"],
                "content": t["content"],
                "interrupted": bool(t["interrupted"]),
                "utterance_until_interrupt": t["utterance_until_interrupt"],
                "latency": json.loads(t["latency_json"]) if t["latency_json"] else None,
                "tool_events": json.loads(t["tool_events_json"]) if t["tool_events_json"] else [],
                "created_at": t["created_at"],
            }
            for t in await turns_cur.fetchall()
        ]
        audits = [
            {
                "id": a["id"],
                "call_sid": a["call_sid"],
                "event_type": a["event_type"],
                "severity": a["severity"],
                "summary": a["summary"],
                "metadata": json.loads(a["metadata_json"]),
                "created_at": a["created_at"],
            }
            for a in await audit_cur.fetchall()
        ]
        frames = [
            {
                "id": f["id"],
                "direction": f["direction"],
                "frame_type": f["frame_type"],
                "payload": json.loads(f["payload_json"]),
                "created_at": f["created_at"],
            }
            for f in reversed(list(await frames_cur.fetchall()))
        ]
        return {
            "call_sid": row["call_sid"],
            "session_id": row["session_id"],
            "caller_masked": row["caller_masked"],
            "customer_id": row["customer_id"],
            "customer_name": row["customer_name"],
            "stage": row["stage"],
            "status": row["status"],
            "guardrail": json.loads(row["guardrail_json"]),
            "avg_ttft_ms": row["avg_ttft_ms"],
            "last_ttft_ms": row["last_ttft_ms"],
            "started_at": row["started_at"],
            "updated_at": row["updated_at"],
            "ended_at": row["ended_at"],
            "turns": turns,
            "audit_events": audits,
            "wire_frames": frames,
            "memory_entries": mem_rows,
        }

    async def get_customer_by_phone(self, phone: str) -> dict[str, Any] | None:
        conn = await self._get_conn()
        cursor = await conn.execute("SELECT * FROM customers WHERE phone = ?", (phone,))
        row = await cursor.fetchone()
        return dict(row) if row is not None else None

    async def list_transactions(self, customer_id: str) -> list[dict[str, Any]]:
        conn = await self._get_conn()
        cursor = await conn.execute(
            "SELECT * FROM transactions WHERE customer_id = ? ORDER BY occurred_at DESC",
            (customer_id,),
        )
        return [dict(r) for r in await cursor.fetchall()]

    async def freeze_card(self, customer_id: str) -> dict[str, Any] | None:
        conn = await self._get_conn()
        await conn.execute(
            "UPDATE customers SET card_status = 'FROZEN' WHERE customer_id = ?",
            (customer_id,),
        )
        await conn.commit()
        cursor = await conn.execute(
            "SELECT customer_id, full_name, card_last4, card_status FROM customers WHERE customer_id = ?",
            (customer_id,),
        )
        row = await cursor.fetchone()
        return dict(row) if row is not None else None

    async def create_dispute(
        self,
        call_sid: str,
        customer_id: str,
        merchant: str,
        amount_usd: float,
        tx_id: str | None = None,
    ) -> dict[str, Any]:
        conn = await self._get_conn()
        dispute = {
            "dispute_id": f"DSP-{uuid.uuid4().hex[:8].upper()}",
            "call_sid": call_sid,
            "customer_id": customer_id,
            "tx_id": tx_id,
            "merchant": merchant,
            "amount_usd": amount_usd,
            "status": "OPEN",
            "created_at": _utcnow_iso(),
        }
        await conn.execute(
            """
            INSERT INTO disputes
            (dispute_id, call_sid, customer_id, tx_id, merchant, amount_usd, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                dispute["dispute_id"],
                dispute["call_sid"],
                dispute["customer_id"],
                dispute["tx_id"],
                dispute["merchant"],
                dispute["amount_usd"],
                dispute["status"],
                dispute["created_at"],
            ),
        )
        await conn.commit()
        return dispute

    async def list_memory(self, caller_phone: str) -> list[dict[str, Any]]:
        conn = await self._get_conn()
        cursor = await conn.execute(
            "SELECT * FROM memory_entries WHERE caller_phone = ? ORDER BY created_at DESC LIMIT 25",
            (caller_phone,),
        )
        return [
            {
                "memory_id": r["memory_id"],
                "customer_id": r["customer_id"],
                "caller_phone": r["caller_phone"],
                "channel": r["channel"],
                "summary": r["summary"],
                "tags": json.loads(r["tags"]),
                "created_at": r["created_at"],
            }
            for r in await cursor.fetchall()
        ]

    async def append_memory(
        self,
        caller_phone: str,
        summary: str,
        *,
        customer_id: str | None = None,
        channel: str = "voice",
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        conn = await self._get_conn()
        entry = {
            "memory_id": f"mem_{uuid.uuid4().hex[:10]}",
            "customer_id": customer_id,
            "caller_phone": caller_phone,
            "channel": channel,
            "summary": summary,
            "tags": tags or [],
            "created_at": _utcnow_iso(),
        }
        await conn.execute(
            """
            INSERT INTO memory_entries
            (memory_id, customer_id, caller_phone, channel, summary, tags, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                entry["memory_id"],
                entry["customer_id"],
                entry["caller_phone"],
                entry["channel"],
                entry["summary"],
                json.dumps(entry["tags"]),
                entry["created_at"],
            ),
        )
        await conn.commit()
        return entry

    async def save_handoff(self, handoff: dict[str, Any]) -> None:
        conn = await self._get_conn()
        now = _utcnow_iso()
        await conn.execute(
            """
            INSERT INTO handoffs (
                handoff_id, call_sid, reason_code, urgency, status, claimed_by,
                packet_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(handoff_id) DO UPDATE SET
                status = excluded.status,
                claimed_by = excluded.claimed_by,
                packet_json = excluded.packet_json,
                updated_at = excluded.updated_at
            """,
            (
                handoff["handoff_id"],
                handoff["call_sid"],
                handoff["reason_code"],
                handoff["urgency"],
                handoff["status"],
                handoff.get("claimed_by"),
                json.dumps(handoff["packet"]),
                handoff.get("created_at", now),
                now,
            ),
        )
        await conn.commit()

    async def update_handoff_status(
        self, handoff_id: str, status: str, claimed_by: str | None = None
    ) -> dict[str, Any] | None:
        conn = await self._get_conn()
        now = _utcnow_iso()
        if claimed_by is not None:
            await conn.execute(
                "UPDATE handoffs SET status = ?, claimed_by = ?, updated_at = ? WHERE handoff_id = ?",
                (status, claimed_by, now, handoff_id),
            )
        else:
            await conn.execute(
                "UPDATE handoffs SET status = ?, updated_at = ? WHERE handoff_id = ?",
                (status, now, handoff_id),
            )
        await conn.commit()
        cursor = await conn.execute("SELECT * FROM handoffs WHERE handoff_id = ?", (handoff_id,))
        row = await cursor.fetchone()
        if row is None:
            return None
        return {
            "handoff_id": row["handoff_id"],
            "call_sid": row["call_sid"],
            "reason_code": row["reason_code"],
            "urgency": row["urgency"],
            "status": row["status"],
            "claimed_by": row["claimed_by"],
            "packet": json.loads(row["packet_json"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    async def list_handoffs(self) -> list[dict[str, Any]]:
        conn = await self._get_conn()
        cursor = await conn.execute("SELECT * FROM handoffs ORDER BY created_at DESC")
        return [
            {
                "handoff_id": r["handoff_id"],
                "call_sid": r["call_sid"],
                "reason_code": r["reason_code"],
                "urgency": r["urgency"],
                "status": r["status"],
                "claimed_by": r["claimed_by"],
                "packet": json.loads(r["packet_json"]),
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
            }
            for r in await cursor.fetchall()
        ]

    async def save_eval_run(self, eval_run: dict[str, Any]) -> None:
        conn = await self._get_conn()
        await conn.execute(
            """
            INSERT INTO eval_runs (
                run_id, passed, total, pass_rate, p50_ttft_ms, p95_ttft_ms, results_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                eval_run["run_id"],
                eval_run["passed"],
                eval_run["total"],
                eval_run["pass_rate"],
                eval_run.get("p50_ttft_ms"),
                eval_run.get("p95_ttft_ms"),
                json.dumps(eval_run["results"]),
                eval_run["created_at"],
            ),
        )
        await conn.commit()

    async def list_eval_runs(self, limit: int = 20) -> list[dict[str, Any]]:
        conn = await self._get_conn()
        cursor = await conn.execute(
            "SELECT * FROM eval_runs ORDER BY created_at DESC LIMIT ?", (limit,)
        )
        return [
            {
                "run_id": r["run_id"],
                "passed": r["passed"],
                "total": r["total"],
                "pass_rate": r["pass_rate"],
                "p50_ttft_ms": r["p50_ttft_ms"],
                "p95_ttft_ms": r["p95_ttft_ms"],
                "results": json.loads(r["results_json"]),
                "created_at": r["created_at"],
            }
            for r in await cursor.fetchall()
        ]

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None


class PostgresDurableStore:
    """Production PostgreSQL (asyncpg) durable store with parity schema."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._pool: asyncpg.Pool | None = None

    async def _get_pool(self) -> asyncpg.Pool:
        if self._pool is None:
            self._pool = await asyncpg.create_pool(self._dsn, min_size=2, max_size=20)
        return self._pool

    async def init_schema(self) -> None:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            await conn.execute(_POSTGRES_SCHEMA)
            for cust in SEED_CUSTOMERS:
                await conn.execute(
                    """
                    INSERT INTO customers
                    (customer_id, phone, full_name, card_last4, card_status, pin, otp, risk_tier)
                    VALUES ($1,$2,$3,$4,$5,$6,$7,$8)
                    ON CONFLICT (customer_id) DO NOTHING
                    """,
                    cust["customer_id"],
                    cust["phone"],
                    cust["full_name"],
                    cust["card_last4"],
                    cust["card_status"],
                    cust["pin"],
                    cust["otp"],
                    cust["risk_tier"],
                )
            for tx in SEED_TRANSACTIONS:
                await conn.execute(
                    """
                    INSERT INTO transactions
                    (tx_id, customer_id, merchant, amount_usd, location, status, occurred_at)
                    VALUES ($1,$2,$3,$4,$5,$6,$7)
                    ON CONFLICT (tx_id) DO NOTHING
                    """,
                    tx["tx_id"],
                    tx["customer_id"],
                    tx["merchant"],
                    tx["amount_usd"],
                    tx["location"],
                    tx["status"],
                    tx["occurred_at"],
                )
            for mem in SEED_MEMORY:
                await conn.execute(
                    """
                    INSERT INTO memory_entries
                    (memory_id, customer_id, caller_phone, channel, summary, tags, created_at)
                    VALUES ($1,$2,$3,$4,$5,$6,$7)
                    ON CONFLICT (memory_id) DO NOTHING
                    """,
                    mem["memory_id"],
                    mem["customer_id"],
                    mem["caller_phone"],
                    mem["channel"],
                    mem["summary"],
                    mem["tags"],
                    mem["created_at"],
                )

    async def upsert_call(self, call: dict[str, Any]) -> None:
        pool = await self._get_pool()
        now = _utcnow_iso()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO calls (
                    call_sid, session_id, caller_phone, caller_masked, customer_id, customer_name,
                    stage, status, guardrail_json, avg_ttft_ms, last_ttft_ms, started_at, updated_at, ended_at
                ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14)
                ON CONFLICT(call_sid) DO UPDATE SET
                    stage = EXCLUDED.stage, status = EXCLUDED.status,
                    customer_id = EXCLUDED.customer_id, customer_name = EXCLUDED.customer_name,
                    guardrail_json = EXCLUDED.guardrail_json, avg_ttft_ms = EXCLUDED.avg_ttft_ms,
                    last_ttft_ms = EXCLUDED.last_ttft_ms, updated_at = EXCLUDED.updated_at,
                    ended_at = EXCLUDED.ended_at
                """,
                call["call_sid"],
                call["session_id"],
                call["caller_phone"],
                call["caller_masked"],
                call.get("customer_id"),
                call.get("customer_name"),
                call["stage"],
                call["status"],
                json.dumps(call["guardrail"]),
                call.get("avg_ttft_ms"),
                call.get("last_ttft_ms"),
                call.get("started_at", now),
                now,
                call.get("ended_at"),
            )

    async def append_turn(
        self,
        call_sid: str,
        turn_id: int,
        role: str,
        content: str,
        *,
        interrupted: bool = False,
        utterance_until_interrupt: str | None = None,
        latency: dict[str, Any] | None = None,
        tool_events: list[dict[str, Any]] | None = None,
    ) -> int:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            row_id = await conn.fetchval(
                """
                INSERT INTO turns (
                    call_sid, turn_id, role, content, interrupted,
                    utterance_until_interrupt, latency_json, tool_events_json, created_at
                ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)
                RETURNING id
                """,
                call_sid,
                turn_id,
                role,
                content,
                1 if interrupted else 0,
                utterance_until_interrupt,
                json.dumps(latency) if latency is not None else None,
                json.dumps(tool_events or []),
                _utcnow_iso(),
            )
            return int(row_id or 0)

    async def truncate_assistant_turn(
        self, call_sid: str, turn_id: int, utterance_until_interrupt: str
    ) -> None:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                UPDATE turns
                SET content = $1, interrupted = 1, utterance_until_interrupt = $2
                WHERE call_sid = $3 AND turn_id = $4 AND role = 'assistant'
                """,
                utterance_until_interrupt,
                utterance_until_interrupt,
                call_sid,
                turn_id,
            )

    async def append_audit_event(
        self,
        call_sid: str,
        event_type: str,
        severity: str,
        summary: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO audit_events (call_sid, event_type, severity, summary, metadata_json, created_at)
                VALUES ($1,$2,$3,$4,$5,$6)
                """,
                call_sid,
                event_type,
                severity,
                summary,
                json.dumps(metadata or {}),
                _utcnow_iso(),
            )

    async def append_wire_frame(
        self, call_sid: str, direction: str, frame_type: str, payload: dict[str, Any]
    ) -> None:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO wire_frames (call_sid, direction, frame_type, payload_json, created_at)
                VALUES ($1,$2,$3,$4,$5)
                """,
                call_sid,
                direction,
                frame_type,
                json.dumps(payload),
                _utcnow_iso(),
            )

    async def list_calls(self, status_filter: str | None = None) -> list[dict[str, Any]]:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            if status_filter and status_filter.lower() != "all":
                rows = await conn.fetch(
                    "SELECT * FROM calls WHERE LOWER(status) = LOWER($1) ORDER BY updated_at DESC",
                    status_filter,
                )
            else:
                rows = await conn.fetch("SELECT * FROM calls ORDER BY updated_at DESC")
        return [
            {
                "call_sid": r["call_sid"],
                "session_id": r["session_id"],
                "caller_masked": r["caller_masked"],
                "customer_id": r["customer_id"],
                "customer_name": r["customer_name"],
                "stage": r["stage"],
                "status": r["status"],
                "guardrail": json.loads(r["guardrail_json"]),
                "avg_ttft_ms": r["avg_ttft_ms"],
                "last_ttft_ms": r["last_ttft_ms"],
                "started_at": r["started_at"],
                "updated_at": r["updated_at"],
                "ended_at": r["ended_at"],
            }
            for r in rows
        ]

    async def get_call_detail(self, call_sid: str) -> dict[str, Any] | None:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM calls WHERE call_sid = $1", call_sid)
            if row is None:
                return None
            turns_rows = await conn.fetch(
                "SELECT * FROM turns WHERE call_sid = $1 ORDER BY id ASC", call_sid
            )
            audit_rows = await conn.fetch(
                "SELECT * FROM audit_events WHERE call_sid = $1 ORDER BY id DESC", call_sid
            )
            frame_rows = await conn.fetch(
                "SELECT * FROM wire_frames WHERE call_sid = $1 ORDER BY id DESC LIMIT 120",
                call_sid,
            )
        mem_rows = await self.list_memory(row["caller_phone"])
        return {
            "call_sid": row["call_sid"],
            "session_id": row["session_id"],
            "caller_masked": row["caller_masked"],
            "customer_id": row["customer_id"],
            "customer_name": row["customer_name"],
            "stage": row["stage"],
            "status": row["status"],
            "guardrail": json.loads(row["guardrail_json"]),
            "avg_ttft_ms": row["avg_ttft_ms"],
            "last_ttft_ms": row["last_ttft_ms"],
            "started_at": row["started_at"],
            "updated_at": row["updated_at"],
            "ended_at": row["ended_at"],
            "turns": [
                {
                    "id": t["id"],
                    "turn_id": t["turn_id"],
                    "role": t["role"],
                    "content": t["content"],
                    "interrupted": bool(t["interrupted"]),
                    "utterance_until_interrupt": t["utterance_until_interrupt"],
                    "latency": json.loads(t["latency_json"]) if t["latency_json"] else None,
                    "tool_events": json.loads(t["tool_events_json"])
                    if t["tool_events_json"]
                    else [],
                    "created_at": t["created_at"],
                }
                for t in turns_rows
            ],
            "audit_events": [
                {
                    "id": a["id"],
                    "call_sid": a["call_sid"],
                    "event_type": a["event_type"],
                    "severity": a["severity"],
                    "summary": a["summary"],
                    "metadata": json.loads(a["metadata_json"]),
                    "created_at": a["created_at"],
                }
                for a in audit_rows
            ],
            "wire_frames": [
                {
                    "id": f["id"],
                    "direction": f["direction"],
                    "frame_type": f["frame_type"],
                    "payload": json.loads(f["payload_json"]),
                    "created_at": f["created_at"],
                }
                for f in reversed(frame_rows)
            ],
            "memory_entries": mem_rows,
        }

    async def get_customer_by_phone(self, phone: str) -> dict[str, Any] | None:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM customers WHERE phone = $1", phone)
            return dict(row) if row is not None else None

    async def list_transactions(self, customer_id: str) -> list[dict[str, Any]]:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT * FROM transactions WHERE customer_id = $1 ORDER BY occurred_at DESC",
                customer_id,
            )
            return [dict(r) for r in rows]

    async def freeze_card(self, customer_id: str) -> dict[str, Any] | None:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                "UPDATE customers SET card_status = 'FROZEN' WHERE customer_id = $1",
                customer_id,
            )
            row = await conn.fetchrow(
                "SELECT customer_id, full_name, card_last4, card_status FROM customers WHERE customer_id = $1",
                customer_id,
            )
            return dict(row) if row is not None else None

    async def create_dispute(
        self,
        call_sid: str,
        customer_id: str,
        merchant: str,
        amount_usd: float,
        tx_id: str | None = None,
    ) -> dict[str, Any]:
        pool = await self._get_pool()
        dispute = {
            "dispute_id": f"DSP-{uuid.uuid4().hex[:8].upper()}",
            "call_sid": call_sid,
            "customer_id": customer_id,
            "tx_id": tx_id,
            "merchant": merchant,
            "amount_usd": amount_usd,
            "status": "OPEN",
            "created_at": _utcnow_iso(),
        }
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO disputes
                (dispute_id, call_sid, customer_id, tx_id, merchant, amount_usd, status, created_at)
                VALUES ($1,$2,$3,$4,$5,$6,$7,$8)
                """,
                dispute["dispute_id"],
                dispute["call_sid"],
                dispute["customer_id"],
                dispute["tx_id"],
                dispute["merchant"],
                dispute["amount_usd"],
                dispute["status"],
                dispute["created_at"],
            )
        return dispute

    async def list_memory(self, caller_phone: str) -> list[dict[str, Any]]:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT * FROM memory_entries WHERE caller_phone = $1 ORDER BY created_at DESC LIMIT 25",
                caller_phone,
            )
        return [
            {
                "memory_id": r["memory_id"],
                "customer_id": r["customer_id"],
                "caller_phone": r["caller_phone"],
                "channel": r["channel"],
                "summary": r["summary"],
                "tags": json.loads(r["tags"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    async def append_memory(
        self,
        caller_phone: str,
        summary: str,
        *,
        customer_id: str | None = None,
        channel: str = "voice",
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        pool = await self._get_pool()
        entry = {
            "memory_id": f"mem_{uuid.uuid4().hex[:10]}",
            "customer_id": customer_id,
            "caller_phone": caller_phone,
            "channel": channel,
            "summary": summary,
            "tags": tags or [],
            "created_at": _utcnow_iso(),
        }
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO memory_entries
                (memory_id, customer_id, caller_phone, channel, summary, tags, created_at)
                VALUES ($1,$2,$3,$4,$5,$6,$7)
                """,
                entry["memory_id"],
                entry["customer_id"],
                entry["caller_phone"],
                entry["channel"],
                entry["summary"],
                json.dumps(entry["tags"]),
                entry["created_at"],
            )
        return entry

    async def save_handoff(self, handoff: dict[str, Any]) -> None:
        pool = await self._get_pool()
        now = _utcnow_iso()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO handoffs (
                    handoff_id, call_sid, reason_code, urgency, status, claimed_by,
                    packet_json, created_at, updated_at
                ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)
                ON CONFLICT(handoff_id) DO UPDATE SET
                    status = EXCLUDED.status, claimed_by = EXCLUDED.claimed_by,
                    packet_json = EXCLUDED.packet_json, updated_at = EXCLUDED.updated_at
                """,
                handoff["handoff_id"],
                handoff["call_sid"],
                handoff["reason_code"],
                handoff["urgency"],
                handoff["status"],
                handoff.get("claimed_by"),
                json.dumps(handoff["packet"]),
                handoff.get("created_at", now),
                now,
            )

    async def update_handoff_status(
        self, handoff_id: str, status: str, claimed_by: str | None = None
    ) -> dict[str, Any] | None:
        pool = await self._get_pool()
        now = _utcnow_iso()
        async with pool.acquire() as conn:
            if claimed_by is not None:
                await conn.execute(
                    "UPDATE handoffs SET status = $1, claimed_by = $2, updated_at = $3 WHERE handoff_id = $4",
                    status,
                    claimed_by,
                    now,
                    handoff_id,
                )
            else:
                await conn.execute(
                    "UPDATE handoffs SET status = $1, updated_at = $2 WHERE handoff_id = $3",
                    status,
                    now,
                    handoff_id,
                )
            row = await conn.fetchrow("SELECT * FROM handoffs WHERE handoff_id = $1", handoff_id)
        if row is None:
            return None
        return {
            "handoff_id": row["handoff_id"],
            "call_sid": row["call_sid"],
            "reason_code": row["reason_code"],
            "urgency": row["urgency"],
            "status": row["status"],
            "claimed_by": row["claimed_by"],
            "packet": json.loads(row["packet_json"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    async def list_handoffs(self) -> list[dict[str, Any]]:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch("SELECT * FROM handoffs ORDER BY created_at DESC")
        return [
            {
                "handoff_id": r["handoff_id"],
                "call_sid": r["call_sid"],
                "reason_code": r["reason_code"],
                "urgency": r["urgency"],
                "status": r["status"],
                "claimed_by": r["claimed_by"],
                "packet": json.loads(r["packet_json"]),
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
            }
            for r in rows
        ]

    async def save_eval_run(self, eval_run: dict[str, Any]) -> None:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO eval_runs (
                    run_id, passed, total, pass_rate, p50_ttft_ms, p95_ttft_ms, results_json, created_at
                ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8)
                """,
                eval_run["run_id"],
                eval_run["passed"],
                eval_run["total"],
                eval_run["pass_rate"],
                eval_run.get("p50_ttft_ms"),
                eval_run.get("p95_ttft_ms"),
                json.dumps(eval_run["results"]),
                eval_run["created_at"],
            )

    async def list_eval_runs(self, limit: int = 20) -> list[dict[str, Any]]:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT * FROM eval_runs ORDER BY created_at DESC LIMIT $1", limit
            )
        return [
            {
                "run_id": r["run_id"],
                "passed": r["passed"],
                "total": r["total"],
                "pass_rate": r["pass_rate"],
                "p50_ttft_ms": r["p50_ttft_ms"],
                "p95_ttft_ms": r["p95_ttft_ms"],
                "results": json.loads(r["results_json"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None


def create_durable_store(database_url: str) -> DurableStore:
    if database_url.startswith("postgres://") or database_url.startswith("postgresql://"):
        return PostgresDurableStore(database_url)
    path = database_url
    for prefix in ("sqlite+aiosqlite:///", "sqlite:///"):
        if path.startswith(prefix):
            path = path[len(prefix) :]
            break
    return SQLiteDurableStore(path or ":memory:")
