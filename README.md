# Aegis Voice

High-stakes Twilio Agent Connect (TAC) & ConversationRelay Voice AI platform for **Card Fraud & Emergency Account Recovery**, paired with a real-time **Operations & Handoff Command Center**.

Grounded in Twilio's December 2026 Voice AI Reference Architecture:
1. **Agentic where you can, deterministic where you must** — the LLM owns open conversation; a server-side finite-state machine (`GuardrailEngine`) owns disclosures, identity verification, and escalations.
2. **Keep authority out of the model** — `AuthorityPolicy` deterministically gates every tool execution by FSM stage and risk tier.
3. **One canonical home per context** — Conversation Memory holds cross-session customer context, Redis/Valkey holds hot call state and rate limits, PostgreSQL (or SQLite locally) holds durable transcripts, cases, and immutable audit logs.
4. **Silence is failure** — streaming tokens target `<500 ms` TTFT (`700 ms` warn), spoken fillers fire at `450 ms`, tools hard-timeout at `1800 ms`, and barge-in cancels in-flight generation immediately.
5. **Hand off, never hang up** — PCI-redacted `handoffData` flows to `/webhooks/handoff` (`<Dial><Conference>`) and the live Supervisor Handoff Desk.
6. **Test like code** — six golden ConversationRelay WebSocket scenarios verify guardrails, redaction, barge-in truncation, filler/timeout behavior, and warm handoff.

## Architecture

```text
Caller -> Twilio Voice / SIP
       -> TwiML POST /twiml (<Connect action="/webhooks/handoff"><ConversationRelay ... /></Connect>)
       -> Twilio ConversationRelay (Deepgram STT + Google fallback, ElevenLabs TTS, barge-in)
       -> WebSocket /ws/conversation-relay (TAC VoiceChannel bridge + TurnOrchestrator)
              |
              +-- PIIRedactor (PAN / SSN / CVV scrubbed before LLM, Memory, DB, Ops, handoffData)
              +-- GuardrailEngine FSM + AuthorityPolicy (deterministic stage & risk-tier locks)
              +-- ConversationMemoryClient (Twilio REST or Local canonical store)
              +-- HotStateStore (Redis/Valkey or TTL InMemory)
              +-- DurableStore (PostgreSQL or SQLite with immutable audit log)
              +-- StreamingLLMProvider (Gemini / OpenAI / Anthropic / deterministic Mock)
              +-- TimeoutToolRunner (450 ms spoken filler, 1800 ms hard timeout, fallback)
              +-- HandoffManager (end-session handoffData -> <Dial><Conference>)
              +-- OpsEventBus -> WebSocket /ws/ops -> Next.js Command Center
```

## Quickstart (Zero-Docker Local Mode)

### 1. Backend (Python 3.13 + `uv`)

```bash
cd backend
cp .env.example .env
uv sync
uv run uvicorn voice_agent.main:create_app --factory --host 127.0.0.1 --port 8000 --reload
```

Verify health: `curl http://127.0.0.1:8000/health/ready`

### 2. Frontend (Node 26 + `pnpm`)

```bash
cd frontend
pnpm install
pnpm dev
```

Open `http://localhost:3000` and try the **Call Simulator** tab to run real ConversationRelay JSON WebSocket sessions (with DTMF keypad, mid-sentence barge-in, slow-CRM filler/timeout triggers, and prompt-injection tests).

## Verification & Eval Commands

```bash
# Backend tests, lint, typecheck
cd backend
uv run pytest -v
uv run ruff check src tests
uv run mypy src

# Golden eval suite (real ASGI WebSocket + handoff webhook)
uv run python -m voice_agent.evals.runner

# Blast-radius safety invariant proofs & turn-pipeline latency benchmark
uv run python scripts/verify_blast_radius.py
uv run python scripts/bench_turn_pipeline.py

# Frontend checks
cd ../frontend
pnpm typecheck
pnpm lint
pnpm test
pnpm build
```

## Live Twilio TAC Mode

Install the optional live LLM SDKs before starting in live mode (the default `uv sync` stays sufficient for zero-key mock mode):

```bash
cd backend
uv sync --extra llms
```

Set credentials in `backend/.env`:
- `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_PUBLIC_DOMAIN`, `TWILIO_VALIDATE_SIGNATURE=true`
- `TWILIO_CONVERSATION_SERVICE_SID` (optional Conversation Memory service)
- `LLM_PROVIDER=gemini|openai|anthropic` with corresponding API key
- `REDIS_URL=redis://...` and `DATABASE_URL=postgresql://...`

Point your Twilio Voice number webhook to `POST https://<your-domain>/twiml` and its fallback URL ("A call comes in" fails) to the Terraform output `failover_lambda_url` (or an API Gateway/signature-validating wrapper in front of `aws_lambda_function.twiml_failover`).

### Warm Handoff Specialist Conference Join
1. When a call escalates, Twilio posts `HandoffData` to `POST /webhooks/handoff`, placing the caller into an isolated `<Conference>` named `aegis-handoff-{handoff_id}`. Calls routed by `POST /twiml` while the runtime is draining also register a `QUEUED` handoff row (`handoff_id = CallSid`) in the Handoff Desk with room `aegis-handoff-{CallSid}` when the durable store is reachable.
2. In the **Handoff Desk** tab, click **Claim Handoff** (calls `POST /api/handoffs/{handoff_id}/claim`; duplicate claims return HTTP `409 Conflict`).
3. Read the displayed **Conference Room** (`aegis-handoff-{handoff_id}`) and `dial_status` on the claimed card (`GET /api/handoffs` also returns both fields for claimed items).
4. During a total database outage or Lambda failover (`failover_lambda_url`), no handoff row can be created in the Desk; locate the caller's `CallSid` in the Twilio Console / Call Logs and join `aegis-handoff-{CallSid}` directly.
5. Join the specialist into that exact room using Twilio Flex/TaskRouter or the Twilio REST API:

```bash
curl -X POST "https://api.twilio.com/2010-04-01/Accounts/${TWILIO_ACCOUNT_SID}/Calls.json" \
  -u "${TWILIO_ACCOUNT_SID}:${TWILIO_AUTH_TOKEN}" \
  --data-urlencode "To=${TWILIO_SPECIALIST_PHONE}" \
  --data-urlencode "From=${TWILIO_PHONE_NUMBER}" \
  --data-urlencode "Twiml=<Response><Dial><Conference>aegis-handoff-HO-XXXXXXXX</Conference></Dial></Response>"
```

### Production Environment Variables
- `APP_ENV=production` **requires** `OPERATOR_API_KEY` (server refuses to start without it; `/api/*` enforces constant-time `X-API-Key`, `/ws/ops` checks `?api_key=` or single-use 30s `?ticket=` issued via `POST /api/ops/ws-ticket`). Demo customer seeds run only when `APP_ENV=local`.
- Outside `APP_ENV=local`, configuring `TWILIO_ACCOUNT_SID` and `TWILIO_AUTH_TOKEN` **requires** `TWILIO_VALIDATE_SIGNATURE=true` (server refuses to start otherwise). Zero-credential simulation mode stays available without Twilio keys.
- The Next.js console proxies `/api/*` through `/api/ops/[...path]` using server-only `BACKEND_INTERNAL_URL` and `OPERATOR_API_KEY` (never expose the key via `NEXT_PUBLIC_*`). When `NODE_ENV=production` and `APP_ENV!=local`, the proxy fails closed (`503`) if neither `OPERATOR_API_KEY` nor `OPS_PROXY_TRUST_UPSTREAM_AUTH=true` is configured. When `OPERATOR_API_KEY` is set, callers must authenticate with either `Authorization: Bearer <CONSOLE_AUTH_TOKEN|OPERATOR_API_KEY>` or the `HttpOnly; SameSite=Lax` `aegis_ops_session` timed/nonced HMAC cookie issued by the browser Operator Sign-In form (`POST /api/ops-auth`; in default Docker Compose the token is `CONSOLE_AUTH_TOKEN` when set, otherwise `OPERATOR_API_KEY`, defaulting to `local-compose-change-me`). Setting `OPS_PROXY_TRUST_UPSTREAM_AUTH=true` delegates authentication only to an upstream SSO gateway (optionally enforcing non-empty `OPS_UPSTREAM_AUTH_HEADER`). Separately, every `POST` request to `/api/ops/[...path]` and `/api/ops-auth` (and `DELETE /api/ops-auth`) always requires a matching same-origin scheme + host `Origin` header, including requests authenticated by an upstream gateway. Configure `PUBLIC_APP_ORIGIN` when terminating TLS externally, and set `OPS_TRUST_PROXY_HEADERS=true` only behind a trusted reverse proxy appending `X-Forwarded-Proto`.
- Full TAC SDK mode requires `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_API_KEY`, and `TWILIO_API_SECRET` (otherwise the server operates cleanly in `twiml_only` mode).

### Terraform Secrets Bootstrap
Before running `terraform apply`, create and populate three AWS Secrets Manager secrets and pass their ARNs as variables (`twilio_auth_token_secret_arn`, `llm_api_key_secret_arn`, `operator_api_key_secret_arn`); Terraform manages the RDS `database_url` secret version directly.

## Cloud Blueprint

Production deployment manifests live in `infra/aws/terraform/` (multi-AZ VPC with per-AZ NAT gateways, ALB `idle_timeout=3600`, ECS Fargate autoscaling on normalized connections per running task, ElastiCache Valkey with Redis Pub/Sub cross-task ops fanout and handoff command dispatch, RDS PostgreSQL Multi-AZ, Lambda TwiML failover URL, Secrets Manager ARNs) plus `backend/Dockerfile`, `frontend/Dockerfile`, and `docker-compose.yml`.
