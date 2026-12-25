import asyncio
import json
import sqlite3
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

import aiosqlite
import asyncpg

from voice_agent.security.credentials import hash_secret
from voice_agent.security.redaction import PIIRedactor

WIRE_FRAME_DISPLAY_LIMIT = 120

SEED_CUSTOMERS: list[dict[str, Any]] = [
    {
        "customer_id": "cust_maya_lin",
        "phone": "+15550100100",
        "full_name": "Maya Lin",
        "card_last4": "4921",
        "card_status": "ACTIVE",
        "pin": hash_secret("4821", "cust_maya_lin"),
        "otp": hash_secret("123456", "cust_maya_lin"),
        "risk_tier": "STANDARD",
    },
    {
        "customer_id": "cust_david_okafor",
        "phone": "+15550100200",
        "full_name": "David Okafor",
        "card_last4": "8834",
        "card_status": "ACTIVE",
        "pin": hash_secret("4821", "cust_david_okafor"),
        "otp": hash_secret("123456", "cust_david_okafor"),
        "risk_tier": "STANDARD",
    },
    {
        "customer_id": "cust_high_risk",
        "phone": "+15550199999",
        "full_name": "Elena Vance",
        "card_last4": "1047",
        "card_status": "ACTIVE",
        "pin": hash_secret("4821", "cust_high_risk"),
        "otp": hash_secret("123456", "cust_high_risk"),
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


def _build_schema(pk_type: str, float_type: str) -> str:
    return f"""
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
    amount_usd {float_type} NOT NULL,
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
    amount_usd {float_type} NOT NULL,
    status TEXT NOT NULL,
    idempotency_key TEXT UNIQUE,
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
    avg_ttft_ms {float_type},
    last_ttft_ms {float_type},
    started_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    ended_at TEXT
);

CREATE TABLE IF NOT EXISTS turns (
    id {pk_type},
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
    id {pk_type},
    call_sid TEXT NOT NULL,
    event_type TEXT NOT NULL,
    severity TEXT NOT NULL,
    summary TEXT NOT NULL,
    metadata_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS wire_frames (
    id {pk_type},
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
    pass_rate {float_type} NOT NULL,
    p50_ttft_ms {float_type},
    p95_ttft_ms {float_type},
    results_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


_SQLITE_SCHEMA = _build_schema("INTEGER PRIMARY KEY AUTOINCREMENT", "REAL")
_POSTGRES_SCHEMA = _build_schema("BIGSERIAL PRIMARY KEY", "DOUBLE PRECISION")


def _utcnow_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _map_call_summary(row: Any) -> dict[str, Any]:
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
    }


def _map_turn(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "turn_id": row["turn_id"],
        "role": row["role"],
        "content": row["content"],
        "interrupted": bool(row["interrupted"]),
        "utterance_until_interrupt": row["utterance_until_interrupt"],
        "latency": json.loads(row["latency_json"]) if row["latency_json"] else None,
        "tool_events": json.loads(row["tool_events_json"]) if row["tool_events_json"] else [],
        "created_at": row["created_at"],
    }


def _map_audit(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "call_sid": row["call_sid"],
        "event_type": row["event_type"],
        "severity": row["severity"],
        "summary": row["summary"],
        "metadata": json.loads(row["metadata_json"]),
        "created_at": row["created_at"],
    }


def _map_frame(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "direction": row["direction"],
        "frame_type": row["frame_type"],
        "payload": json.loads(row["payload_json"]),
        "created_at": row["created_at"],
    }


def _map_memory(row: Any) -> dict[str, Any]:
    return {
        "memory_id": row["memory_id"],
        "customer_id": row["customer_id"],
        "caller_masked": PIIRedactor.redact_phone(str(row["caller_phone"])),
        "channel": row["channel"],
        "summary": row["summary"],
        "tags": json.loads(row["tags"]),
        "created_at": row["created_at"],
    }


def _map_handoff(row: Any) -> dict[str, Any]:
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


def _map_eval_run(row: Any) -> dict[str, Any]:
    return {
        "run_id": row["run_id"],
        "passed": row["passed"],
        "total": row["total"],
        "pass_rate": row["pass_rate"],
        "p50_ttft_ms": row["p50_ttft_ms"],
        "p95_ttft_ms": row["p95_ttft_ms"],
        "results": json.loads(row["results_json"]),
        "created_at": row["created_at"],
    }


def _new_dispute_record(
    call_sid: str,
    customer_id: str,
    merchant: str,
    amount_usd: float,
    tx_id: str | None,
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    key = idempotency_key or f"{call_sid}:{customer_id}:{merchant.lower()}:{amount_usd:.2f}"
    return {
        "dispute_id": f"DSP-{uuid.uuid4().hex[:8].upper()}",
        "call_sid": call_sid,
        "customer_id": customer_id,
        "tx_id": tx_id,
        "merchant": merchant,
        "amount_usd": amount_usd,
        "status": "OPEN",
        "idempotency_key": key,
        "created_at": _utcnow_iso(),
    }


class DurableStore(Protocol):
    async def init_schema(self, *, seed_demo: bool = True) -> None: ...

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

    async def list_all_wire_frames(self, call_sid: str) -> list[dict[str, Any]]: ...

    async def has_handoff_for_call(self, call_sid: str) -> bool: ...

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
        idempotency_key: str | None = None,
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

    async def save_handoff_if_absent(self, handoff: dict[str, Any]) -> bool: ...

    async def update_handoff_status(
        self,
        handoff_id: str,
        status: str,
        claimed_by: str | None = None,
        *,
        allowed_from_statuses: tuple[str, ...] | None = None,
    ) -> dict[str, Any] | None: ...

    async def list_handoffs(self) -> list[dict[str, Any]]: ...

    async def save_eval_run(self, eval_run: dict[str, Any]) -> None: ...

    async def list_eval_runs(self, limit: int = 20) -> list[dict[str, Any]]: ...

    async def get_ops_audit_counts(self) -> dict[str, int]: ...

    async def close(self) -> None: ...


class SQLiteDurableStore:
    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        self._conn: aiosqlite.Connection | None = None
        self._conn_lock = asyncio.Lock()

    async def _get_conn(self) -> aiosqlite.Connection:
        if self._conn is not None:
            return self._conn
        async with self._conn_lock:
            if self._conn is None:
                if self._db_path != ":memory:":
                    Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
                conn = await aiosqlite.connect(self._db_path)
                conn.row_factory = aiosqlite.Row
                self._conn = conn
            return self._conn

    async def init_schema(self, *, seed_demo: bool = True) -> None:
        conn = await self._get_conn()
        await conn.executescript(_SQLITE_SCHEMA)
        if not seed_demo:
            await conn.commit()
            return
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
        return [_map_call_summary(r) for r in await cursor.fetchall()]

    async def get_call_detail(self, call_sid: str) -> dict[str, Any] | None:
        conn = await self._get_conn()
        row = await (
            await conn.execute("SELECT * FROM calls WHERE call_sid = ?", (call_sid,))
        ).fetchone()
        if row is None:
            return None
        turns_rows = await (
            await conn.execute(
                "SELECT * FROM turns WHERE call_sid = ? ORDER BY id ASC", (call_sid,)
            )
        ).fetchall()
        audit_rows = await (
            await conn.execute(
                "SELECT * FROM audit_events WHERE call_sid = ? ORDER BY id DESC", (call_sid,)
            )
        ).fetchall()
        frame_rows = await (
            await conn.execute(
                "SELECT * FROM wire_frames WHERE call_sid = ? ORDER BY id DESC LIMIT ?",
                (call_sid, WIRE_FRAME_DISPLAY_LIMIT),
            )
        ).fetchall()
        detail = _map_call_summary(row)
        detail["turns"] = [_map_turn(t) for t in turns_rows]
        detail["audit_events"] = [_map_audit(a) for a in audit_rows]
        detail["wire_frames"] = [_map_frame(f) for f in reversed(list(frame_rows))]
        detail["memory_entries"] = await self.list_memory(str(row["caller_phone"]))
        return detail

    async def list_all_wire_frames(self, call_sid: str) -> list[dict[str, Any]]:
        conn = await self._get_conn()
        frame_rows = await (
            await conn.execute(
                "SELECT * FROM wire_frames WHERE call_sid = ? ORDER BY id ASC",
                (call_sid,),
            )
        ).fetchall()
        return [_map_frame(f) for f in frame_rows]

    async def has_handoff_for_call(self, call_sid: str) -> bool:
        conn = await self._get_conn()
        row = await (
            await conn.execute("SELECT 1 FROM handoffs WHERE call_sid = ? LIMIT 1", (call_sid,))
        ).fetchone()
        return row is not None

    async def get_customer_by_phone(self, phone: str) -> dict[str, Any] | None:
        conn = await self._get_conn()
        row = await (
            await conn.execute("SELECT * FROM customers WHERE phone = ?", (phone,))
        ).fetchone()
        return dict(row) if row is not None else None

    async def list_transactions(self, customer_id: str) -> list[dict[str, Any]]:
        conn = await self._get_conn()
        rows = await (
            await conn.execute(
                "SELECT * FROM transactions WHERE customer_id = ? ORDER BY occurred_at DESC",
                (customer_id,),
            )
        ).fetchall()
        return [dict(r) for r in rows]

    async def freeze_card(self, customer_id: str) -> dict[str, Any] | None:
        conn = await self._get_conn()
        existing = await (
            await conn.execute(
                "SELECT customer_id, full_name, card_last4, card_status FROM customers WHERE customer_id = ?",
                (customer_id,),
            )
        ).fetchone()
        if existing is None:
            return None
        if existing["card_status"] == "FROZEN":
            result = dict(existing)
            result["already_frozen"] = True
            return result
        await conn.execute(
            "UPDATE customers SET card_status = 'FROZEN' WHERE customer_id = ?",
            (customer_id,),
        )
        await conn.commit()
        row = await (
            await conn.execute(
                "SELECT customer_id, full_name, card_last4, card_status FROM customers WHERE customer_id = ?",
                (customer_id,),
            )
        ).fetchone()
        if row is None:
            return None
        result = dict(row)
        result["already_frozen"] = False
        return result

    async def create_dispute(
        self,
        call_sid: str,
        customer_id: str,
        merchant: str,
        amount_usd: float,
        tx_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        conn = await self._get_conn()
        dispute = _new_dispute_record(
            call_sid, customer_id, merchant, amount_usd, tx_id, idempotency_key
        )
        existing = await (
            await conn.execute(
                "SELECT * FROM disputes WHERE idempotency_key = ?",
                (dispute["idempotency_key"],),
            )
        ).fetchone()
        if existing is not None:
            replay = dict(existing)
            replay["idempotent_replay"] = True
            return replay
        try:
            await conn.execute(
                """
                INSERT INTO disputes
                (dispute_id, call_sid, customer_id, tx_id, merchant, amount_usd, status, idempotency_key, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    dispute["dispute_id"],
                    dispute["call_sid"],
                    dispute["customer_id"],
                    dispute["tx_id"],
                    dispute["merchant"],
                    dispute["amount_usd"],
                    dispute["status"],
                    dispute["idempotency_key"],
                    dispute["created_at"],
                ),
            )
            await conn.commit()
        except sqlite3.IntegrityError:
            existing = await (
                await conn.execute(
                    "SELECT * FROM disputes WHERE idempotency_key = ?",
                    (dispute["idempotency_key"],),
                )
            ).fetchone()
            if existing is not None:
                replay = dict(existing)
                replay["idempotent_replay"] = True
                return replay
            raise
        dispute["idempotent_replay"] = False
        return dispute

    async def list_memory(self, caller_phone: str) -> list[dict[str, Any]]:
        conn = await self._get_conn()
        rows = await (
            await conn.execute(
                "SELECT * FROM memory_entries WHERE caller_phone = ? ORDER BY created_at DESC LIMIT 25",
                (caller_phone,),
            )
        ).fetchall()
        return [_map_memory(r) for r in rows]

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
        memory_id = f"mem_{uuid.uuid4().hex[:10]}"
        created_at = _utcnow_iso()
        tag_list = tags or []
        await conn.execute(
            """
            INSERT INTO memory_entries
            (memory_id, customer_id, caller_phone, channel, summary, tags, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                memory_id,
                customer_id,
                caller_phone,
                channel,
                summary,
                json.dumps(tag_list),
                created_at,
            ),
        )
        await conn.commit()
        return {
            "memory_id": memory_id,
            "customer_id": customer_id,
            "caller_masked": PIIRedactor.redact_phone(caller_phone),
            "channel": channel,
            "summary": summary,
            "tags": tag_list,
            "created_at": created_at,
        }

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

    async def save_handoff_if_absent(self, handoff: dict[str, Any]) -> bool:
        conn = await self._get_conn()
        now = _utcnow_iso()
        cursor = await conn.execute(
            """
            INSERT INTO handoffs (
                handoff_id, call_sid, reason_code, urgency, status, claimed_by,
                packet_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(handoff_id) DO NOTHING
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
        return bool(cursor.rowcount and cursor.rowcount > 0)

    async def update_handoff_status(
        self,
        handoff_id: str,
        status: str,
        claimed_by: str | None = None,
        *,
        allowed_from_statuses: tuple[str, ...] | None = None,
    ) -> dict[str, Any] | None:
        conn = await self._get_conn()
        now = _utcnow_iso()
        where_clause = "WHERE handoff_id = ?"
        params: list[Any] = [status]
        set_clause = "status = ?, updated_at = ?"
        if claimed_by is not None:
            set_clause = "status = ?, claimed_by = ?, updated_at = ?"
            params.append(claimed_by)
        params.append(now)
        params.append(handoff_id)
        if allowed_from_statuses:
            placeholders = ", ".join("?" for _ in allowed_from_statuses)
            where_clause += f" AND status IN ({placeholders})"
            params.extend(allowed_from_statuses)
        cursor = await conn.execute(
            f"UPDATE handoffs SET {set_clause} {where_clause}", tuple(params)
        )
        await conn.commit()
        if cursor.rowcount == 0:
            return None
        row = await (
            await conn.execute("SELECT * FROM handoffs WHERE handoff_id = ?", (handoff_id,))
        ).fetchone()
        return _map_handoff(row) if row is not None else None

    async def list_handoffs(self) -> list[dict[str, Any]]:
        conn = await self._get_conn()
        rows = await (
            await conn.execute("SELECT * FROM handoffs ORDER BY created_at DESC")
        ).fetchall()
        return [_map_handoff(r) for r in rows]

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
        rows = await (
            await conn.execute("SELECT * FROM eval_runs ORDER BY created_at DESC LIMIT ?", (limit,))
        ).fetchall()
        return [_map_eval_run(r) for r in rows]

    async def get_ops_audit_counts(self) -> dict[str, int]:
        conn = await self._get_conn()
        rows = await (
            await conn.execute(
                """
                SELECT event_type, COUNT(*) AS cnt
                FROM audit_events
                WHERE event_type IN ('POLICY_DENIED', 'PROVIDER_FAILOVER', 'BARGE_IN')
                GROUP BY event_type
                """
            )
        ).fetchall()
        return {str(r["event_type"]): int(r["cnt"]) for r in rows}

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None


class PostgresDurableStore:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._pool: asyncpg.Pool | None = None

    async def _get_pool(self) -> asyncpg.Pool:
        if self._pool is None:
            self._pool = await asyncpg.create_pool(self._dsn, min_size=2, max_size=20)
        return self._pool

    async def init_schema(self, *, seed_demo: bool = True) -> None:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            await conn.execute(_POSTGRES_SCHEMA)
            if not seed_demo:
                return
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
        return [_map_call_summary(r) for r in rows]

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
                "SELECT * FROM wire_frames WHERE call_sid = $1 ORDER BY id DESC LIMIT $2",
                call_sid,
                WIRE_FRAME_DISPLAY_LIMIT,
            )
        detail = _map_call_summary(row)
        detail["turns"] = [_map_turn(t) for t in turns_rows]
        detail["audit_events"] = [_map_audit(a) for a in audit_rows]
        detail["wire_frames"] = [_map_frame(f) for f in reversed(list(frame_rows))]
        detail["memory_entries"] = await self.list_memory(str(row["caller_phone"]))
        return detail

    async def list_all_wire_frames(self, call_sid: str) -> list[dict[str, Any]]:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            frame_rows = await conn.fetch(
                "SELECT * FROM wire_frames WHERE call_sid = $1 ORDER BY id ASC",
                call_sid,
            )
        return [_map_frame(f) for f in frame_rows]

    async def has_handoff_for_call(self, call_sid: str) -> bool:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT 1 FROM handoffs WHERE call_sid = $1 LIMIT 1", call_sid
            )
        return row is not None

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
            existing = await conn.fetchrow(
                "SELECT customer_id, full_name, card_last4, card_status FROM customers WHERE customer_id = $1",
                customer_id,
            )
            if existing is None:
                return None
            if existing["card_status"] == "FROZEN":
                result = dict(existing)
                result["already_frozen"] = True
                return result
            await conn.execute(
                "UPDATE customers SET card_status = 'FROZEN' WHERE customer_id = $1",
                customer_id,
            )
            row = await conn.fetchrow(
                "SELECT customer_id, full_name, card_last4, card_status FROM customers WHERE customer_id = $1",
                customer_id,
            )
            if row is None:
                return None
            result = dict(row)
            result["already_frozen"] = False
            return result

    async def create_dispute(
        self,
        call_sid: str,
        customer_id: str,
        merchant: str,
        amount_usd: float,
        tx_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        pool = await self._get_pool()
        dispute = _new_dispute_record(
            call_sid, customer_id, merchant, amount_usd, tx_id, idempotency_key
        )
        async with pool.acquire() as conn:
            existing = await conn.fetchrow(
                "SELECT * FROM disputes WHERE idempotency_key = $1",
                dispute["idempotency_key"],
            )
            if existing is not None:
                replay = dict(existing)
                replay["idempotent_replay"] = True
                return replay
            try:
                await conn.execute(
                    """
                    INSERT INTO disputes
                    (dispute_id, call_sid, customer_id, tx_id, merchant, amount_usd, status, idempotency_key, created_at)
                    VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)
                    """,
                    dispute["dispute_id"],
                    dispute["call_sid"],
                    dispute["customer_id"],
                    dispute["tx_id"],
                    dispute["merchant"],
                    dispute["amount_usd"],
                    dispute["status"],
                    dispute["idempotency_key"],
                    dispute["created_at"],
                )
            except asyncpg.UniqueViolationError:
                existing = await conn.fetchrow(
                    "SELECT * FROM disputes WHERE idempotency_key = $1",
                    dispute["idempotency_key"],
                )
                if existing is not None:
                    replay = dict(existing)
                    replay["idempotent_replay"] = True
                    return replay
                raise
        dispute["idempotent_replay"] = False
        return dispute

    async def list_memory(self, caller_phone: str) -> list[dict[str, Any]]:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT * FROM memory_entries WHERE caller_phone = $1 ORDER BY created_at DESC LIMIT 25",
                caller_phone,
            )
        return [_map_memory(r) for r in rows]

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
        memory_id = f"mem_{uuid.uuid4().hex[:10]}"
        created_at = _utcnow_iso()
        tag_list = tags or []
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO memory_entries
                (memory_id, customer_id, caller_phone, channel, summary, tags, created_at)
                VALUES ($1,$2,$3,$4,$5,$6,$7)
                """,
                memory_id,
                customer_id,
                caller_phone,
                channel,
                summary,
                json.dumps(tag_list),
                created_at,
            )
        return {
            "memory_id": memory_id,
            "customer_id": customer_id,
            "caller_masked": PIIRedactor.redact_phone(caller_phone),
            "channel": channel,
            "summary": summary,
            "tags": tag_list,
            "created_at": created_at,
        }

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

    async def save_handoff_if_absent(self, handoff: dict[str, Any]) -> bool:
        pool = await self._get_pool()
        now = _utcnow_iso()
        async with pool.acquire() as conn:
            inserted = await conn.fetchval(
                """
                INSERT INTO handoffs (
                    handoff_id, call_sid, reason_code, urgency, status, claimed_by,
                    packet_json, created_at, updated_at
                ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)
                ON CONFLICT(handoff_id) DO NOTHING
                RETURNING handoff_id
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
            return inserted is not None

    async def update_handoff_status(
        self,
        handoff_id: str,
        status: str,
        claimed_by: str | None = None,
        *,
        allowed_from_statuses: tuple[str, ...] | None = None,
    ) -> dict[str, Any] | None:
        pool = await self._get_pool()
        now = _utcnow_iso()
        async with pool.acquire() as conn:
            if claimed_by is not None:
                if allowed_from_statuses:
                    row = await conn.fetchrow(
                        "UPDATE handoffs SET status = $1, claimed_by = $2, updated_at = $3 "
                        "WHERE handoff_id = $4 AND status = ANY($5::text[]) RETURNING *",
                        status,
                        claimed_by,
                        now,
                        handoff_id,
                        list(allowed_from_statuses),
                    )
                else:
                    row = await conn.fetchrow(
                        "UPDATE handoffs SET status = $1, claimed_by = $2, updated_at = $3 "
                        "WHERE handoff_id = $4 RETURNING *",
                        status,
                        claimed_by,
                        now,
                        handoff_id,
                    )
            else:
                if allowed_from_statuses:
                    row = await conn.fetchrow(
                        "UPDATE handoffs SET status = $1, updated_at = $2 "
                        "WHERE handoff_id = $3 AND status = ANY($4::text[]) RETURNING *",
                        status,
                        now,
                        handoff_id,
                        list(allowed_from_statuses),
                    )
                else:
                    row = await conn.fetchrow(
                        "UPDATE handoffs SET status = $1, updated_at = $2 "
                        "WHERE handoff_id = $3 RETURNING *",
                        status,
                        now,
                        handoff_id,
                    )
        return _map_handoff(row) if row is not None else None

    async def list_handoffs(self) -> list[dict[str, Any]]:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch("SELECT * FROM handoffs ORDER BY created_at DESC")
        return [_map_handoff(r) for r in rows]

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
        return [_map_eval_run(r) for r in rows]

    async def get_ops_audit_counts(self) -> dict[str, int]:
        pool = await self._get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT event_type, COUNT(*) AS cnt
                FROM audit_events
                WHERE event_type IN ('POLICY_DENIED', 'PROVIDER_FAILOVER', 'BARGE_IN')
                GROUP BY event_type
                """
            )
        return {str(r["event_type"]): int(r["cnt"]) for r in rows}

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
