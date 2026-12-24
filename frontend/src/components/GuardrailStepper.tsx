"use client";

import { AlertTriangle, CheckCircle2, CircleDot, Lock, PhoneForwarded, ShieldAlert } from "lucide-react";
import type { CallDetail } from "@/lib/types";

interface GuardrailStepperProps {
  call: CallDetail;
  forcingHandoff: boolean;
  onForceHandoff: (callSid: string) => void;
}

const STAGES: Array<{ id: string; label: string }> = [
  { id: "disclosure", label: "Disclosure" },
  { id: "identity", label: "Identity" },
  { id: "authorized", label: "Authorized" },
  { id: "terminal", label: "Handoff / Closed" },
];

function resolveStageIndex(call: CallDetail): number {
  const stage = call.guardrail.stage;
  if (stage === "HANDOFF_REQUESTED" || stage === "HANDOFF_IN_PROGRESS" || stage === "CLOSED") {
    return 3;
  }
  if (call.guardrail.identity_verified || stage === "VERIFIED") return 2;
  if (call.guardrail.disclosure_spoken || stage === "UNVERIFIED" || stage === "VERIFYING") return 1;
  return 0;
}

export function GuardrailStepper({
  call,
  forcingHandoff,
  onForceHandoff,
}: GuardrailStepperProps) {
  const activeIdx = resolveStageIndex(call);
  const { guardrail } = call;
  const highRisk = guardrail.risk_score >= 85;

  return (
    <section
      className="@container border-b px-4 py-3"
      style={{
        backgroundColor: "var(--bg-surface)",
        borderColor: "var(--border-rule)",
      }}
      aria-label="Deterministic guardrail state"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-[16px] font-semibold tracking-tight">
              {call.customer_name ?? "Unidentified Caller"}
            </h1>
            <span
              className="font-mono-tech rounded-[4px] border px-1.5 py-0.5 text-[11px]"
              style={{
                backgroundColor: "var(--bg-rail)",
                borderColor: "var(--border-rule)",
                color: "var(--text-secondary)",
              }}
            >
              {call.caller_masked}
            </span>
            <span
              className="font-mono-tech rounded-[4px] border px-1.5 py-0.5 text-[11px]"
              style={{
                backgroundColor: "var(--bg-rail)",
                borderColor: "var(--border-rule)",
                color: "var(--text-muted)",
              }}
            >
              {call.call_sid}
            </span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span
            className="font-mono-tech inline-flex items-center gap-1 rounded-[5px] border px-2 py-1 text-[11px] font-medium"
            style={{
              backgroundColor: highRisk ? "var(--danger-tint)" : "var(--bg-rail)",
              borderColor: highRisk ? "var(--danger-border)" : "var(--border-rule)",
              color: highRisk ? "var(--danger)" : "var(--text-secondary)",
            }}
          >
            {highRisk ? (
              <ShieldAlert className="h-3.5 w-3.5" strokeWidth={1.6} aria-hidden="true" />
            ) : null}
            Risk {guardrail.risk_score}/100
          </span>

          <span
            className="font-mono-tech inline-flex items-center gap-1 rounded-[5px] border px-2 py-1 text-[11px] font-medium"
            style={{
              backgroundColor:
                guardrail.pii_redaction_count > 0 ? "var(--warn-tint)" : "var(--bg-rail)",
              borderColor:
                guardrail.pii_redaction_count > 0 ? "var(--warn-border)" : "var(--border-rule)",
              color:
                guardrail.pii_redaction_count > 0 ? "var(--warn)" : "var(--text-secondary)",
            }}
          >
            {guardrail.pii_redaction_count > 0 ? (
              <AlertTriangle className="h-3.5 w-3.5" strokeWidth={1.6} aria-hidden="true" />
            ) : null}
            {guardrail.pii_redaction_count} PCI redacted
          </span>

          {call.status === "LIVE" && (
            <button
              type="button"
              disabled={forcingHandoff}
              onClick={() => onForceHandoff(call.call_sid)}
              className="ops-transition ops-touch-target ops-btn-primary inline-flex items-center gap-1.5 rounded-[6px] px-2.5 py-1 text-[12px] font-medium disabled:cursor-not-allowed disabled:opacity-50"
            >
              <PhoneForwarded className="h-3.5 w-3.5" strokeWidth={1.6} aria-hidden="true" />
              <span>{forcingHandoff ? "Transferring…" : "Force Handoff"}</span>
            </button>
          )}
        </div>
      </div>

      <ol className="mt-3 grid grid-cols-2 gap-2 @2xl:grid-cols-4" aria-label="Guardrail stages">
        {STAGES.map((step, idx) => {
          const completed =
            (idx === 0 && guardrail.disclosure_spoken && activeIdx > 0) ||
            (idx === 1 && guardrail.identity_verified) ||
            (idx === 2 && guardrail.identity_verified && activeIdx === 3);
          const current = idx === activeIdx;
          const stateLabel = current ? "current" : completed ? "completed" : "pending";
          const borderColor = current
            ? "var(--accent)"
            : completed
              ? "var(--ok-border)"
              : "var(--border-rule)";
          const bgColor = current
            ? "var(--accent-tint)"
            : completed
              ? "var(--ok-tint)"
              : "var(--bg-rail)";
          const textColor = current
            ? "var(--accent-text)"
            : completed
              ? "var(--ok)"
              : "var(--text-muted)";

          return (
            <li
              key={step.id}
              aria-current={current ? "step" : undefined}
              className="flex items-center gap-2 rounded-[6px] border px-2.5 py-1.5 text-[12px] font-medium"
              style={{
                backgroundColor: bgColor,
                borderColor,
                color: textColor,
              }}
            >
              {completed ? (
                <CheckCircle2 className="h-3.5 w-3.5 shrink-0" strokeWidth={1.7} aria-hidden="true" />
              ) : current ? (
                <CircleDot className="h-3.5 w-3.5 shrink-0" strokeWidth={1.7} aria-hidden="true" />
              ) : (
                <Lock className="h-3.5 w-3.5 shrink-0" strokeWidth={1.5} aria-hidden="true" />
              )}
              <span className="truncate">{step.label}</span>
              <span className="sr-only"> — {stateLabel}</span>
            </li>
          );
        })}
      </ol>

      {guardrail.active_locks.length > 0 && (
        <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
          <span className="text-[11px] font-medium" style={{ color: "var(--text-muted)" }}>
            Authority locks:
          </span>
          {guardrail.active_locks.map((lock) => (
            <span
              key={lock}
              className="font-mono-tech rounded-[4px] border px-1.5 py-0.5 text-[11px]"
              style={{
                backgroundColor: "var(--bg-rail)",
                borderColor: "var(--border-rule)",
                color: "var(--text-secondary)",
              }}
            >
              {lock}
            </span>
          ))}
        </div>
      )}
    </section>
  );
}
