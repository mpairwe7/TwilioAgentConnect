# Aegis Voice — 4-Phase Implementation Plan

**Spec:** [2026-12-24-aegis-voice-design.md](../specs/2026-12-24-aegis-voice-design.md)  
**Branch:** `feat/aegis-voice-platform` (branched from initial bootstrap `main`)

## Global Constraints
- Zero-Docker local development and testing using swappable async store protocols (`HotStateStore`, `DurableStore`).
- Official `twilio-agent-connect[server]>=2.0.0` installed and verified directly after `uv sync`.
- Strict static typing (`mypy src`, `tsc --noEmit`), linting (`ruff check`, `pnpm lint`), unit/integration tests (`pytest`, `vitest`), production build (`pnpm build`), and golden eval CLI passing.

## Review Focus
1. Unauthorized tool call while `UNVERIFIED` or pre-disclosure -> blocked with `POLICY_DENIED`, zero mutation.
2. Mid-stream `interrupt` -> task cancelled, zero stale tokens emitted, transcript truncated to `utteranceUntilInterrupt`.
3. Slow tool (`650 ms` / `2500 ms`) -> filler spoken at `~450 ms`, hard timeout fallback at `1800 ms`, call stays live.
4. PCI data (`PAN`, `CVV`, `SSN`) -> scrubbed at every boundary including `handoffData` and ops events.
5. Graceful drain (`SIGTERM` / `POST /api/admin/drain`) -> `/health/ready` returns `503`, active calls finish or warm-handoff.

## Phases
- **Phase 1 — Core Runtime & Guardrails (`backend/`):** `config.py`, `protocol.py`, `security/redaction.py`, `security/twilio_auth.py`, `guardrails/fsm.py`, `stores/hot_state.py`, `stores/durable.py`, `llm/provider.py`, `runtime/orchestrator.py`, `tac_bridge.py`, `main.py`, plus pytest coverage (`test_protocol`, `test_redaction`, `test_guardrails`, `test_stores`, `test_barge_in_and_stream`).
- **Phase 2 — Tools, Memory, Trust & Warm Handoff (`backend/`):** `memory/conversation_memory.py`, `services/twilio_trust.py`, `tools/runner.py`, `tools/fraud_pack.py`, `handoff/manager.py`, `ops/bus.py`, `api/routes.py`, plus pytest coverage (`test_tools_timeout_filler`, `test_memory_and_verify`, `test_handoff_flow`, `test_ops_api`).
- **Phase 3 — Live Voice Operations Command Center UI (`frontend/`):** Next.js App Router + Tailwind v4 + `lucide-react` + Vitest, implementing `TopBar`, `CallRoster`, `GuardrailStepper`, `TranscriptStream`, `LatencyWaterfall`, `ContextInspector`, `HandoffDesk`, `CallSimulator`, and `EvalLab`, verified via `typecheck`, `lint`, `test`, `build`, and live smoke test.
- **Phase 4 — Golden Eval Harness, Drain, Cloud Blueprint & pstack Verification:** `runtime/drain.py`, `evals/scenarios.py`, `evals/runner.py`, Dockerfiles, `docker-compose.yml`, `infra/aws/terraform/`, `scripts/bench_turn_pipeline.py`, `scripts/verify_blast_radius.py`, `comment-sicko` pass, refactoring pass, independent `poteto-agent` audit, and full end-to-end verification.
