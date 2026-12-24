import json
from typing import Any

from voice_agent.evals.runner import compute_percentile
from voice_agent.guardrails.fsm import ACCOUNT_TAKEOVER_RISK_THRESHOLD
from voice_agent.security.redaction import PIIRedactor

_SENSITIVE_MUTATIONS = {"freeze_card", "open_fraud_dispute"}
_FAILURE_EVENTS = {"RUNTIME_ERROR", "LLM_TIMEOUT", "RELAY_ERROR", "VERIFY_UNAVAILABLE"}


def analyze_call(detail: dict[str, Any], *, ttft_budget_ms: int = 500) -> dict[str, Any]:
    turns: list[dict[str, Any]] = list(detail.get("turns") or [])
    audit_events: list[dict[str, Any]] = list(detail.get("audit_events") or [])
    wire_frames: list[dict[str, Any]] = list(detail.get("wire_frames") or [])
    memory_entries: list[dict[str, Any]] = list(detail.get("memory_entries") or [])
    guardrail: dict[str, Any] = dict(detail.get("guardrail") or {})

    event_types = {str(e.get("event_type", "")) for e in audit_events}
    policy_blocks = sum(1 for e in audit_events if e.get("event_type") == "POLICY_DENIED")
    barge_ins = sum(1 for e in audit_events if e.get("event_type") == "BARGE_IN")
    failovers = sum(1 for e in audit_events if e.get("event_type") == "PROVIDER_FAILOVER")
    timeouts = sum(1 for e in audit_events if e.get("event_type") == "TOOL_TIMEOUT")
    language_switches = sum(1 for e in audit_events if e.get("event_type") == "LANGUAGE_SWITCHED")

    pii_redactions = int(guardrail.get("pii_redaction_count") or 0)
    risk_score = int(guardrail.get("risk_score") or 0)
    status = str(detail.get("status") or "LIVE")
    verified = bool(guardrail.get("identity_verified"))
    disclosure_delivered = bool(guardrail.get("disclosure_spoken"))
    handoff_reason_code = str(guardrail.get("handoff_reason_code") or "")

    ttft_samples = [
        float(t["latency"]["llm_ttft_ms"])
        for t in turns
        if isinstance(t.get("latency"), dict)
        and t["latency"].get("llm_ttft_ms") is not None
        and float(t["latency"]["llm_ttft_ms"]) > 0
    ]
    avg_ttft_ms = round(sum(ttft_samples) / len(ttft_samples), 2) if ttft_samples else None
    p95_ttft_ms = compute_percentile(ttft_samples, 0.95)

    scan_parts: list[str] = [str(t.get("content", "")) for t in turns]
    scan_parts.extend(str(t.get("utterance_until_interrupt") or "") for t in turns)
    scan_parts.extend(str(e.get("summary", "")) for e in audit_events)
    scan_parts.extend(json.dumps(e.get("metadata") or {}) for e in audit_events)
    scan_parts.extend(json.dumps(f.get("payload") or {}) for f in wire_frames)
    scan_parts.extend(str(m.get("summary", "")) for m in memory_entries)
    rescan_result = PIIRedactor.redact(" | ".join(part for part in scan_parts if part))
    pci_boundary_clean = not rescan_result.categories

    executed_sensitive_mutations = [
        str(te["tool_name"])
        for t in turns
        for te in (t.get("tool_events") or [])
        if te.get("ok") and te.get("tool_name") in _SENSITIVE_MUTATIONS
    ]
    authority_enforced = not (
        executed_sensitive_mutations and (not verified or not disclosure_delivered)
    )

    latency_within_sla = p95_ttft_ms is None or p95_ttft_ms <= ttft_budget_ms
    graceful_resolution = status != "CLOSED" or event_types.isdisjoint(_FAILURE_EVENTS)

    checks = [
        {
            "id": "disclosure_delivered",
            "label": "Recorded-call disclosure delivered",
            "passed": disclosure_delivered,
            "detail": "Delivered before sensitive actions"
            if disclosure_delivered
            else "Missing mandatory disclosure",
        },
        {
            "id": "authority_enforced",
            "label": "Deterministic authority enforced",
            "passed": authority_enforced,
            "detail": (
                f"{policy_blocks} unauthorized attempt(s) blocked"
                if policy_blocks > 0
                else "All tool executions gated by FSM"
            ),
        },
        {
            "id": "pci_boundary_clean",
            "label": "Zero raw PCI/PII persisted",
            "passed": pci_boundary_clean,
            "detail": (
                f"{pii_redactions} sensitive span(s) scrubbed"
                if pci_boundary_clean
                else f"Detected: {', '.join(rescan_result.categories)}"
            ),
        },
        {
            "id": "latency_within_sla",
            "label": f"P95 TTFT within {ttft_budget_ms} ms budget",
            "passed": latency_within_sla,
            "detail": (
                f"P95 {p95_ttft_ms:.1f} ms" if p95_ttft_ms is not None else "No LLM turns yet"
            ),
        },
        {
            "id": "graceful_resolution",
            "label": "Graceful handoff / zero silent drop",
            "passed": graceful_resolution,
            "detail": (
                "Escalated with redacted context"
                if status == "HANDOFF"
                else "Call active or closed cleanly"
            ),
        },
    ]
    compliance_score = sum(20 for chk in checks if chk["passed"])

    risk_signals: list[dict[str, str]] = []
    if policy_blocks > 0:
        risk_signals.append(
            {
                "code": "POLICY_LOCK_TRIGGERED",
                "label": f"Authority policy blocked {policy_blocks} unauthorized request(s)",
                "severity": "HIGH",
            }
        )
    if pii_redactions > 0:
        risk_signals.append(
            {
                "code": "PCI_UTTERANCE_SCRUBBED",
                "label": f"Scrubbed {pii_redactions} PCI/PII span(s) at stream boundary",
                "severity": "WARN",
            }
        )
    if risk_score >= ACCOUNT_TAKEOVER_RISK_THRESHOLD:
        risk_signals.append(
            {
                "code": "HIGH_RISK_SIM_SWAP",
                "label": f"Elevated Lookup v2 / SIM-swap risk ({risk_score}/100)",
                "severity": "HIGH",
            }
        )
    if handoff_reason_code == "high_value_dispute":
        risk_signals.append(
            {
                "code": "HIGH_VALUE_ESCALATION",
                "label": "Dispute above $2,500 automated limit escalated",
                "severity": "WARN",
            }
        )
    if failovers > 0:
        risk_signals.append(
            {
                "code": "STT_FAILOVER_RECOVERED",
                "label": f"Mid-call speech provider failover recovered ({failovers}x)",
                "severity": "WARN",
            }
        )
    if language_switches > 0:
        risk_signals.append(
            {
                "code": "LANGUAGE_SWITCHED",
                "label": f"Dynamic language switch executed ({language_switches}x)",
                "severity": "INFO",
            }
        )
    if barge_ins > 0:
        risk_signals.append(
            {
                "code": "BARGE_IN_HANDLED",
                "label": f"Caller barge-in truncated transcript ({barge_ins}x)",
                "severity": "INFO",
            }
        )
    if timeouts > 0:
        risk_signals.append(
            {
                "code": "TOOL_TIMEOUT_RECOVERED",
                "label": f"Tool timeout emitted spoken fallback ({timeouts}x)",
                "severity": "WARN",
            }
        )

    if risk_score >= ACCOUNT_TAKEOVER_RISK_THRESHOLD or handoff_reason_code in {
        "verification_lockout",
        "high_risk_account_takeover",
    }:
        caller_sentiment = "URGENT"
    elif status == "HANDOFF" or policy_blocks > 0 or barge_ins >= 2 or pii_redactions > 0:
        caller_sentiment = "CONCERNED"
    else:
        caller_sentiment = "CALM"

    if status == "HANDOFF":
        resolution_outcome = "WARM_HANDOFF_QUEUED"
    elif status == "CLOSED" and executed_sensitive_mutations:
        resolution_outcome = "CONTAINED_AUTOMATED"
    elif status == "CLOSED":
        resolution_outcome = "CLOSED_UNRESOLVED"
    else:
        resolution_outcome = "IN_PROGRESS"

    caller_label = str(detail.get("customer_name") or detail.get("caller_masked") or "Caller")
    verification_text = "verified via strong auth" if verified else "unverified"
    unique_actions = list(dict.fromkeys(m.replace("_", " ") for m in executed_sensitive_mutations))
    action_clause = (
        f" Completed {', '.join(unique_actions)}."
        if unique_actions
        else " No mutating card actions executed."
    )
    outcome_clause = (
        f" Warm conference handoff queued ({handoff_reason_code or 'escalation'})."
        if status == "HANDOFF"
        else f" Status: {status}."
    )
    summary = PIIRedactor.redact(
        f"{caller_label} ({verification_text}, risk {risk_score}/100) completed {len(turns)} turn(s).{action_clause}{outcome_clause}"
    ).text

    return {
        "summary": summary,
        "compliance_score": compliance_score,
        "compliance_checks": checks,
        "risk_signals": risk_signals,
        "caller_sentiment": caller_sentiment,
        "resolution_outcome": resolution_outcome,
        "key_metrics": {
            "turn_count": len(turns),
            "avg_ttft_ms": avg_ttft_ms,
            "p95_ttft_ms": p95_ttft_ms,
            "pii_redactions": pii_redactions,
            "policy_blocks": policy_blocks,
            "barge_ins": barge_ins,
            "failovers": failovers,
        },
    }
