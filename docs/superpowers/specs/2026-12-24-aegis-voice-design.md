# Aegis Voice — Detailed System Design Specification

**Date:** 2026-12-24  
**Status:** Approved for phased implementation  
**Domain:** High-Stakes Card Fraud & Emergency Account Recovery Concierge

## 1. Intent & Architectural Principles
Aegis Voice implements Twilio's December 2026 Voice AI Reference Architecture using **Twilio Agent Connect (TAC)** over **ConversationRelay** WebSockets, paired with a real-time **Operations & Handoff Command Center**.

1. **Agentic where you can, deterministic where you must:** The streaming LLM drives natural turn conversation, while `GuardrailEngine` owns mandatory recorded-call disclosure, DTMF/OTP verification, lockout thresholds, PCI redaction, and escalation routing.
2. **Keep authority out of the model:** Every tool call is checked by `AuthorityPolicy` (`stage`, `disclosure_spoken`, `identity_verified`, `risk_tier`, amount limits) *before* executing. Denials emit `POLICY_DENIED` audit events without mutating state.
3. **One canonical home per context:**
   - **Conversation Memory** (`ConversationMemoryClient`): cross-channel customer observations & summaries (SMS/voice/chat history).
   - **Hot State** (`HotStateStore`: Redis/Valkey in prod, TTL in-memory locally): live call session snapshot, active stage, DTMF buffer, rate limits.
   - **Durable Store** (`DurableStore`: PostgreSQL in prod, SQLite locally): customers, cards, transactions, disputes, transcripts, wire frames, immutable audit log, handoff packets, eval runs.
4. **Silence is failure:** Target `<500 ms` TTFT (`700 ms` warning). Emit spoken fillers at `450 ms` for slow tools, hard-timeout tools at `1800 ms` with deterministic spoken fallbacks, and cancel active turn tasks immediately on inbound `interrupt`.
5. **Hand off, never hang up:** Any escalation, 3x verification lockout, dispute `>$2,500`, drain deadline expiry, or unhandled runtime error emits a PCI-redacted `HandoffPacket` via ConversationRelay `end` (`handoffData`) to `/webhooks/handoff` (`<Dial><Conference>`), visible immediately on the Supervisor Handoff Desk.
6. **Test like code:** Six golden ConversationRelay WebSocket scenarios run deterministically via CLI and UI Eval Lab with strict assertions and latency bounds.

## 2. Telephony & TAC Integration
- `POST /twiml`: optionally validates `X-Twilio-Signature`, checks drain state (warm fallback if draining), and returns `<Connect action="{public_domain}/webhooks/handoff"><ConversationRelay ... /></Connect>` with `transcriptionProvider="deepgram"`, `transcriptionFallbackProvider` metadata, `ttsProvider="elevenlabs"`, `interruptible="true"`, and `welcomeGreeting`.
- `WS /ws/conversation-relay`: parses inbound `setup`, `prompt`, `interrupt`, `dtmf`, and `error` frames via strict Pydantic v2 discriminated union and emits outbound `text` (token-streamed with `last`), `play`, `sendDigits`, `language`, and `end` (`handoffData`) frames.
- `tac_bridge.py`: integrates official `twilio-agent-connect[server]` (`TAC`, `TACConfig`, `VoiceChannel`) when Twilio credentials are configured, reporting live TAC SDK metadata on `/api/system/status` while preserving full local zero-key operation.

## 3. Deterministic Guardrail State Machine
Stages: `GREETING` -> `DISCLOSURE_REQUIRED` -> `UNVERIFIED` -> `VERIFYING` -> `VERIFIED` -> `HANDOFF_REQUESTED` -> `HANDOFF_IN_PROGRESS` -> `CLOSED`.

Risk Tiers & Gates:
- `READ_PUBLIC`: always allowed (e.g., `escalate_to_specialist`).
- `READ_SENSITIVE`: requires `disclosure_spoken == True` AND `identity_verified == True`.
- `WRITE_REVERSIBLE`: requires `disclosure_spoken == True` AND `identity_verified == True`.
- `WRITE_HIGH_IMPACT`: requires `disclosure_spoken == True` AND `identity_verified == True`; `open_fraud_dispute` with `amount_usd > 2500` executes escalation recommendation with `requires_handoff = True`.

Verification:
- DTMF digits are buffered strictly inside `TurnOrchestrator` (never sent to LLM prompt context). Reaching 4 digits or `#` validates deterministically via `CallerTrustService` (local PIN `4821` / OTP `123456`). 3 failed attempts trigger automatic `verification_lockout` warm handoff.

## 4. Security & PCI Boundary
`PIIRedactor` runs at every boundary: inbound caller prompt, LLM context assembly, Conversation Memory write, durable turn persistence, ops WebSocket broadcast, and `HandoffPacket` serialization.
- 13–19 digit formatted/unformatted Luhn-valid card numbers -> `[REDACTED_PAN]`
- SSN patterns (`XXX-XX-XXXX` or `ssn ...`) -> `[REDACTED_SSN]`
- Spoken/labeled CVV (`cvv 123`, `security code 1234`) -> `[REDACTED_CVV]`
- Phone numbers, case IDs, dollar amounts, and transaction dates remain intact.

## 5. Streaming Turn & Barge-In Concurrency Model
Each session tracks `active_turn_id: int` and `active_turn_task: asyncio.Task | None`.
- New `prompt` or `interrupt` increments `active_turn_id` and cancels any in-flight task, awaiting cancellation safely.
- Every outbound `TextTokenMessage` and spoken filler checks `if turn_id != self.active_turn_id: return` *before* writing to the WebSocket.
- On `interrupt`, the last assistant turn text is truncated to exact `utteranceUntilInterrupt` (matched safely as prefix/substring), persisted, and broadcast as a `BARGE_IN` event.

## 6. UI / UX Surface Architecture
Next.js App Router + TypeScript strict + Tailwind CSS v4 command center adhering to `Operate` mode:
- **TopBar**: branding, 4 primary views (`Live Operations`, `Handoff Queue`, `Call Simulator`, `Eval Lab`), live telemetry indicators (TAC mode, active calls, region `us1`, drain control), theme toggle.
- **Live Operations**: 3-column layout (`CallRoster` | `GuardrailStepper` + `TranscriptStream` + `LatencyWaterfall` | `ContextInspector` tabbed between Conversation Memory, Audit Log, and Relay Wire Frames).
- **Handoff Queue**: Escalation triage list, redacted supervisor briefing, tool trail, `HandoffData` JSON, Claim / Resolve actions.
- **Call Simulator**: Real ConversationRelay WebSocket client with 4 deterministic presets, utterance composer, quick actions, DTMF keypad, live Interrupt button, and wire-frame log.
- **Eval Lab**: Golden scenario matrix, Run Suite action, aggregate p50/p95 TTFT & pass rate, assertion drill-down.

## 7. Production Deployment Topology
AWS `us-east-1` (closest to Twilio `us1`) multi-AZ Terraform blueprint:
- ALB with `idle_timeout = 3600` for long-lived WebSockets, `/health/ready` checks, and graceful deregistration delay.
- ECS Fargate agent runtime scaling on ALB `ActiveConnectionCount` (concurrent calls, not RPS).
- ElastiCache Valkey replication group (multi-AZ) for hot state & rate limits.
- RDS PostgreSQL Multi-AZ for durable transcripts, disputes, and immutable audit logs.
- Lightweight Lambda TwiML failover router for regional/drain continuity.
- AWS Secrets Manager for Twilio Auth Token and LLM API keys.
