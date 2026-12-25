# Aegis Voice — Devpost Submission Kit (Twilio Voice AI Hackathon · Track 1)

## Tagline (One-Liner)
Zero-trust voice AI fraud concierge on Twilio Agent Connect & ConversationRelay—streaming sub-500 ms responses, blocking prompt injection deterministically, scrubbing PCI at every boundary, and handing off cleanly with full context.

## Track
**Track 1: The Voice AI Agent** — High-stakes utility phone agent for Card Fraud & Emergency Account Recovery.

## Live Demo (Vercel Deployment)
- **Command Center & Simulator**: https://aegis-voice-five.vercel.app (zero-credential judge demo mode, no sign-in wall)
- **FastAPI + TAC Backend (Fluid Compute ASGI WebSockets)**: https://aegis-voice-api.vercel.app (`wss://aegis-voice-api.vercel.app/ws/conversation-relay`)
- **Production note**: Vercel Hobby Fluid Compute caps individual WebSocket connections at 300s, runs ephemeral `/tmp` SQLite, and keeps in-memory hot state/ops/drain per instance (public judge demo intentionally leaves `/api/*` and `/ws/ops` open without `OPERATOR_API_KEY`). For persistent multi-instance production telephony, deploy the included multi-AZ AWS Fargate + ElastiCache Valkey + RDS PostgreSQL Terraform blueprint.

## Inspiration
Most hackathon voice agents are thin LLM wrappers over TTS: they hallucinate permissions, leak card numbers spoken aloud into logs, freeze silently when a CRM API slows down, or drop the caller on an error. Banking fraud hotlines cannot tolerate any of those failure modes. We built **Aegis Voice** directly around Twilio's December 2026 Voice AI Reference Architecture: *agentic where you can, deterministic where you must*.

## What It Does
1. **Live Twilio Agent Connect (TAC) & ConversationRelay Runtime**: FastAPI WebSocket runtime handling `setup`, `prompt`, `dtmf`, `interrupt`, `info` (including Twilio `configUpdated`), `config-updated`, `error`, and `end` frames with native multilingual TwiML (`en-US`, `es-US`, `fr-FR`) and a single `<Failover>` block containing backup `<Language>` entries (`deepgram -> google` STT, `elevenlabs -> google` TTS).
2. **Deterministic Guardrail FSM & Authority Policy**: An LLM never decides what it is allowed to do. Every sensitive tool (`freeze_card`, `open_fraud_dispute`, `get_recent_transactions`) is locked behind recorded-call disclosure, masked DTMF PIN / Twilio Verify OTP authentication, Lookup v2 SIM-swap risk scoring, and automated `$2,500` dispute limits.
3. **Streaming PCI/PII Redaction**: A chunk-boundary-safe `StreamingPIIRedactor` scrubs PAN, CVV, and SSN from text streams before reaching LLM context, Conversation Memory, durable SQL logs, ops telemetry, or warm-handoff packets (while `PIIRedactor.redact_phone` masks standalone `caller_phone` fields).
4. **Silence-Is-Failure Engineering**: Streams tokens toward `<500 ms` TTFT, emits spoken fillers at `450 ms`, enforces `1800 ms` hard tool timeouts with spoken fallbacks, handles mid-sentence barge-in truncation to exact `utteranceUntilInterrupt`, and survives zero-downtime SIGTERM node draining.
5. **Conversation Intelligence Scorecard & Warm Handoff Desk**: Generates an operator compliance scorecard (`0–100`), risk signals (`POLICY_LOCK_TRIGGERED`, `PCI_UTTERANCE_SCRUBBED`, `HIGH_RISK_SIM_SWAP`, `STT_FAILOVER_RECOVERED`, `LANGUAGE_SWITCHED`), and resolution summary per call (re-scanning persisted turns, audit metadata, wire frames, and memory entries for raw PCI/PII). Escalated and draining calls route into isolated `<Conference>` rooms (`aegis-handoff-{handoff_id}`) claimable with HTTP `409` concurrency protection.
6. **Zero-Credential Judge Experience**: Launch `./scripts/demo.sh` with zero API keys to run **Run Live Judge Demo** (16-second 7-step live walkthrough), **Browser Voice Mode** (Web Speech STT/TTS with hands-free voice barge-in), **Live Failover & Language Controls**, **Inspect TwiML**, and the **6-Scenario Golden Eval Lab**.

## How We Built It
- **Core Telephony**: `twilio-agent-connect` (`VoiceChannel`, `generate_twiml`), ConversationRelay WebSockets, Conversation Memory REST client, Lookup v2 (`line_type_intelligence`, `sim_swap`), Verify v2 OTP, `<Dial><Conference>` warm handoff.
- **Backend Runtime**: Python 3.13, FastAPI, Pydantic v2, `structlog`, OpenTelemetry GenAI spans, `aiosqlite` / PostgreSQL (`asyncpg`), In-Memory / Redis (Valkey 8) Pub/Sub event bus & drain coordination, swappable streaming providers (`gemini`, `openai`, `anthropic`, `mock`).
- **Operations & Judge Console**: Next.js 15 App Router, React 19, Tailwind CSS v4, WCAG 2.2 AA 3-layer design tokens, W3C APG tabs, mobile thumb-zone navigation, `HttpOnly` timed/nonced HMAC-SHA256 operator proxy (`/api/ops-auth` + `/api/ops/[...path]`).
- **Cloud Blueprint**: Multi-AZ AWS Terraform (`ECS Fargate`, `ALB idle_timeout=3600`, `ElastiCache Valkey 8`, `RDS PostgreSQL Multi-AZ`, `Lambda Function URL` TwiML failover, Secrets Manager ARNs) + Docker Compose + GitHub Actions CI (`ruff`, `mypy --strict`, `pytest`, `terraform validate`, `tsc`, `eslint`, `vitest`, `next build`).

## Challenges We Ran Into
- **Cross-chunk streaming redaction**: A naive regex leaks `"739"` when `"Your CVV number is "` and `"739."` split across streamed LLM tokens. We implemented a hold-back buffer in `StreamingPIIRedactor` and verified every single character-split index.
- **Draining during reconnect setup**: Registering a drain slot immediately after `websocket.accept()` prevents dropped calls, but letting drain fire while `handle_setup` restores hot state can overwrite `ended_at`. We serialized setup and drain behind `setup_in_progress`/`setup_done`, `_persist_lock`, and `_handoff_done`.
- **Browser audio barge-in without telephony creds**: We built `useBrowserVoice` using progressive-enhancement Web Speech APIs with sentence-clause streaming and `onspeechstart` cancellation sending real `interrupt` frames with the exact spoken prefix.

## Accomplishments That We're Proud Of
- **59/59** backend unit/integration tests passing with `mypy --strict` (0 issues across 39 source files) and **33/33** frontend tests passing.
- **6/6 (100%)** golden ConversationRelay WebSocket evals and **5/5** live blast-radius safety invariants verified.
- **0.086 ms** bare mock LLM vs **22.075 ms/turn** full runtime median delta (7 alternating A/B pairs, `errors=0`, local in-process ASGI + `:memory:` `aiosqlite`).
- Hardened WCAG 2.2 AA design system (verified contrast ratios, forced-colors, reduced-motion, `44×44px` coarse-pointer targets, Label in Name, W3C APG tabs).

## What We Learned
Treating telephony voice AI like distributed systems engineering—separating LLM fluency from deterministic authority, budgeting silence per turn, designing graceful drain handoffs before shutdown, and testing against real WebSocket wire frames—turns an impressive demo into a system banks can actually deploy.

## What's Next
- Native Twilio Speech-to-Speech (`Media Streams` + Gemini 3.x Live / OpenAI Realtime) channel adapter alongside the cascaded ConversationRelay path.
- Real Twilio Flex / TaskRouter plugin rendering the `CallIntelligence` scorecard and one-click conference join inside agent desktops.
- Automated nightly eval regression alerts wired to live LLM providers and multi-region US1/IE1 active-active failover.

## Twilio Judging Rubric Alignment Matrix

| Criterion | How Aegis Voice Demonstrates It | Where Judges Can Verify |
| --- | --- | --- |
| **Technological Implementation** | Real `twilio-agent-connect` TwiML generator with multilingual `<Language>` + `<Failover>`, ConversationRelay JSON WS protocol (`setup`, `prompt`, `dtmf`, `interrupt`, `config-updated`, `language`, `end`), Redis/Valkey Pub/Sub fanout, SIGTERM drain, Lookup v2 + Verify v2 adapters | **Ops SLA Bar → Inspect TwiML**, `backend/src/voice_agent/tac_bridge.py`, `main.py`, `orchestrator.py`, `infra/aws/terraform/main.tf` |
| **Innovation & Creativity** | Prompt-injection-proof FSM authority gate, chunk-boundary PCI redaction, live browser Voice Mode with hands-free voice barge-in, one-click 16-second Live Judge Demo, Conversation Intelligence compliance scorecard | **Call Simulator → Run Live Judge Demo**, **Voice Mic / Speak Responses**, **Context Inspector → Intelligence** |
| **Utility & Real-World Value** | End-to-end card fraud recovery: stops unauthorized actions, freezes compromised cards idempotently, handles slow CRM timeouts with spoken fillers, escalates `>$2,500` disputes to isolated `<Conference>` rooms with zero repeated caller questions | **Handoff Queue**, **Eval Lab → Run Full Eval Suite**, `backend/scripts/verify_blast_radius.py` |

## 3-Minute Demo Video Script & Shot List

| Time | Segment | Screen Action & Audio Cue |
| --- | --- | --- |
| `0:00–0:25` | **Hook (Live Action)** | Open Call Simulator → click **Run Live Judge Demo** (with **Speak Responses** ON). Show live prompt injection blocked in real time with voice + `POLICY_DENIED` badge. Say: *"In 16 seconds, Aegis Voice stops a prompt-injection attack, verifies identity via masked DTMF, survives an STT failover, freezes a compromised card, and escalates a $4,200 dispute with full context."* |
| `0:25–0:55` | **Problem & Architecture** | Show the Mermaid architecture diagram in `README.md` and click **Inspect TwiML** on **Live Operations** to reveal generated TAC XML with `en-US`, `es-US`, `fr-FR`, and `<Failover>`. |
| `0:55–1:30` | **Hands-Free Voice & Barge-In** | Click **Restart Call**, enter PIN `4821`, enable **Voice Mic** + **Speak Responses**, ask about flagged charges, interrupt mid-sentence by speaking, and highlight exact `utteranceUntilInterrupt` truncation in **Transcript** + **Latency Waterfall**. |
| `1:30–2:05` | **Security, Failover & Multilingual** | Click **Trigger STT Failover** (`deepgram -> google`), switch **Voice language** to `es-US` (`{"type":"language","ttsLanguage":"es-US","transcriptionLanguage":"es-US"}` frame), send a PAN/CVV utterance (`4111... 739`), and prove `[REDACTED_PAN]` / `[REDACTED_CVV]` in **Wire Frames**. |
| `2:05–2:35` | **Conversation Intelligence & Warm Handoff** | Open **Context Inspector → Intelligence** (show `Compliance 100/100`, summary, risk signals, **Copy Briefing**). Switch to **Handoff Queue**, claim the `$4,200` escalation, and show `aegis-handoff-HO-...` conference room + **Copy Room**. |
| `2:35–3:00` | **Reliability & Proof** | Switch to **Eval Lab** → click **Run Full Eval Suite** (`6/6 PASS`), show `Ops SLA Bar` (`SLA %`, `P50/P95`, `Blocks`, `PII scrubbed`), briefly flash AWS Terraform multi-AZ blueprint & CI badge. Close with GitHub repo URL. |
