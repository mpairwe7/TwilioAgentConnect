# Aegis Voice — Product Truth

## Product
**Aegis Voice** is a high-stakes voice AI concierge and live supervisor operations platform for **Card Fraud & Emergency Account Recovery**, built on Twilio Agent Connect (TAC) and ConversationRelay WebSockets.

## Users & Jobs
1. **Cardholder (Caller):** Reports suspicious charges, verifies identity securely via DTMF PIN or OTP, inspects recent transactions, freezes a compromised card, opens a fraud dispute, requests a replacement, or seamlessly transfers to a human specialist without repeating context.
2. **Fraud Operations Supervisor:** Monitors live AI calls in real time, inspects deterministic guardrail locks and per-turn latency waterfalls (`<500 ms` TTFT target), reviews redacted Conversation Memory and immutable audit trails, claims escalated warm handoffs, and triggers one-click takeover.
3. **Platform / AI Reliability Engineer:** Runs deterministic ConversationRelay simulations (DTMF, barge-in, prompt injection, slow CRM timeouts), executes golden regression eval suites, and controls graceful node draining prior to deploys.

## Non-Negotiable Constraints
- The LLM never authorizes sensitive actions; deterministic server code enforces disclosure, verification, amount thresholds (`>$2,500` auto-escalates), and PCI boundaries.
- Sensitive payment data (PAN, CVV, SSN) is masked before entering LLM context, Conversation Memory, durable logs, ops telemetry, or handoff packets.
- No call is ever silently hung up on failure, lockout, or drain timeout; callers always receive a warm conference handoff with structured context.
- Local development and CI run completely without Docker or external API keys via swappable adapters that preserve production interfaces.
