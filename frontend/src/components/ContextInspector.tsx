"use client";

import { memo, useRef, useState } from "react";
import { Check, CheckCircle2, Copy, Database, History, Radio, ShieldCheck, XCircle } from "lucide-react";
import { Badge, type BadgeTone } from "@/components/ui/Badge";
import { useClipboardFeedback } from "@/lib/useClipboardFeedback";
import type { CallDetail } from "@/lib/types";

type InspectorTab = "memory" | "intelligence" | "audit" | "wire";

interface ContextInspectorProps {
  call: CallDetail;
}

const INSPECTOR_TABS: InspectorTab[] = ["memory", "intelligence", "audit", "wire"];

function severityTone(severity: string): BadgeTone {
  if (severity === "ERROR" || severity === "HIGH") return "danger";
  if (severity === "WARN") return "warn";
  return "neutral";
}

export const ContextInspector = memo(function ContextInspector({ call }: ContextInspectorProps) {
  const [tab, setTab] = useState<InspectorTab>("memory");
  const { copiedId, copyError, copyAnnouncement, copy } = useClipboardFeedback(
    `${call.call_sid}:${tab}`,
  );
  const tabRefs = useRef<Record<InspectorTab, HTMLButtonElement | null>>({
    memory: null,
    intelligence: null,
    audit: null,
    wire: null,
  });

  const handleCopy = async (id: string, frameType: string, payload: Record<string, unknown>) => {
    await copy(
      id,
      JSON.stringify(payload, null, 2),
      `${frameType} frame JSON`,
      `Could not copy ${frameType} frame JSON. Clipboard access is unavailable.`,
    );
  };

  const handleCopyBriefing = async () => {
    const intel = call.intelligence;
    if (!intel) return;
    const text = [
      `Call: ${call.call_sid} (${call.customer_name ?? call.caller_masked})`,
      `Compliance: ${intel.compliance_score}/100 | Sentiment: ${intel.caller_sentiment} | Outcome: ${intel.resolution_outcome}`,
      `Summary: ${intel.summary}`,
      `Signals: ${intel.risk_signals.map((s) => s.code).join(", ") || "None"}`,
    ].join("\n");
    await copy(
      "briefing",
      text,
      "Intelligence briefing",
      "Could not copy intelligence briefing. Clipboard access is unavailable.",
    );
  };

  const handleTabKeyDown = (event: React.KeyboardEvent<HTMLButtonElement>, current: InspectorTab) => {
    const idx = INSPECTOR_TABS.indexOf(current);
    let nextIdx = -1;
    if (event.key === "ArrowRight") nextIdx = (idx + 1) % INSPECTOR_TABS.length;
    else if (event.key === "ArrowLeft") nextIdx = (idx - 1 + INSPECTOR_TABS.length) % INSPECTOR_TABS.length;
    else if (event.key === "Home") nextIdx = 0;
    else if (event.key === "End") nextIdx = INSPECTOR_TABS.length - 1;
    if (nextIdx >= 0) {
      event.preventDefault();
      const nextTab = INSPECTOR_TABS[nextIdx];
      setTab(nextTab);
      tabRefs.current[nextTab]?.focus();
    }
  };

  return (
    <aside
      className="ops-surface flex w-full shrink-0 flex-col border-t lg:max-h-[38dvh] lg:min-h-0 xl:h-full xl:max-h-none xl:w-[424px] xl:border-t-0 xl:border-l"
      aria-label="Context inspector"
    >
      <div
        className="ops-rail flex shrink-0 items-center gap-1 overflow-x-auto border-b px-2 py-2"
        role="tablist"
        aria-label="Inspector views"
      >
        {(
          [
            { id: "memory", label: "Memory", icon: Database, count: call.memory_entries.length },
            {
              id: "intelligence",
              label: "Intelligence",
              icon: ShieldCheck,
              count: call.intelligence ? `${call.intelligence.compliance_score}` : "—",
            },
            { id: "audit", label: "Audit Log", icon: History, count: call.audit_events.length },
            { id: "wire", label: "Wire Frames", icon: Radio, count: call.wire_frames.length },
          ] as const
        ).map((item) => {
          const Icon = item.icon;
          const active = tab === item.id;
          return (
            <button
              key={item.id}
              ref={(el) => {
                tabRefs.current[item.id] = el;
              }}
              id={`inspector-tab-${item.id}`}
              type="button"
              role="tab"
              tabIndex={active ? 0 : -1}
              aria-selected={active}
              aria-controls={`inspector-panel-${item.id}`}
              data-active={active}
              onClick={() => setTab(item.id)}
              onKeyDown={(e) => handleTabKeyDown(e, item.id)}
              className="ops-transition ops-touch-target ops-tab-btn flex shrink-0 items-center justify-center gap-1 rounded-[5px] px-1.5 py-1 text-[11px] font-medium whitespace-nowrap"
            >
              <Icon className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
              <span>{item.label}</span>
              <span className="font-mono-tech text-[11px]" style={{ color: "var(--text-muted)" }}>
                {item.count}
                {item.id === "intelligence" && call.intelligence ? (
                  <span className="sr-only"> out of 100</span>
                ) : null}
              </span>
            </button>
          );
        })}
      </div>

      <div aria-live="polite" className="sr-only">
        {copyAnnouncement}
      </div>

      {copyError && (
        <div
          role="alert"
          className="ops-alert ops-alert-danger rounded-none border-x-0 border-t-0"
        >
          {copyError}
        </div>
      )}

      <div
        id={`inspector-panel-${tab}`}
        role="tabpanel"
        aria-labelledby={`inspector-tab-${tab}`}
        tabIndex={0}
        className="flex-1 overflow-y-auto p-3"
      >
        {tab === "memory" && (
          <div className="space-y-2.5">
            {call.memory_entries.length === 0 ? (
              <p className="text-[12px]" style={{ color: "var(--text-muted)" }}>
                No cross-channel observations stored for this caller yet.
              </p>
            ) : (
              call.memory_entries.map((entry) => (
                <div
                  key={entry.memory_id}
                  className="ops-canvas ops-virtual-item rounded-[6px] border p-2.5"
                  style={{ borderColor: "var(--border-rule)" }}
                >
                  <div className="flex items-center justify-between gap-2 pb-1">
                    <Badge tone="accent" mono className="uppercase">
                      {entry.channel}
                    </Badge>
                    <span
                      className="font-mono-tech text-[11px]"
                      style={{ color: "var(--text-muted)" }}
                    >
                      {entry.created_at.slice(11, 19)} UTC
                    </span>
                  </div>
                  <p className="text-[12px] leading-relaxed">{entry.summary}</p>
                </div>
              ))
            )}
          </div>
        )}

        {tab === "intelligence" && (
          <div className="space-y-3">
            {!call.intelligence ? (
              <p className="text-[12px]" style={{ color: "var(--text-muted)" }}>
                Conversation Intelligence scorecard will appear once telemetry loads.
              </p>
            ) : (
              <>
                <div
                  className="ops-canvas space-y-2 rounded-[6px] border p-3"
                  style={{ borderColor: "var(--border-rule)" }}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <Badge
                      tone={
                        call.intelligence.compliance_score >= 80
                          ? "ok"
                          : call.intelligence.compliance_score >= 60
                            ? "warn"
                            : "danger"
                      }
                      mono
                      className="px-2 py-0.5"
                    >
                      Compliance {call.intelligence.compliance_score}/100
                    </Badge>
                    <button
                      type="button"
                      onClick={() => void handleCopyBriefing()}
                      className="ops-transition ops-touch-target ops-btn-secondary ops-no-print inline-flex items-center gap-1 rounded-[4px] px-2 py-0.5 text-[11px] font-medium"
                    >
                      {copiedId === "briefing" ? (
                        <Check className="h-3 w-3" strokeWidth={1.6} aria-hidden="true" />
                      ) : (
                        <Copy className="h-3 w-3" strokeWidth={1.5} aria-hidden="true" />
                      )}
                      <span>{copiedId === "briefing" ? "Copied" : "Copy Briefing"}</span>
                    </button>
                  </div>
                  <div
                    className="font-mono-tech flex flex-wrap gap-2 text-[11px]"
                    style={{ color: "var(--text-secondary)" }}
                  >
                    <span>Sentiment: {call.intelligence.caller_sentiment}</span>
                    <span aria-hidden="true">·</span>
                    <span>{call.intelligence.resolution_outcome.replaceAll("_", " ")}</span>
                  </div>
                  <p className="text-[12px] leading-relaxed">{call.intelligence.summary}</p>
                </div>

                <div className="space-y-1.5">
                  <h3 className="text-[11px] font-semibold" style={{ color: "var(--text-secondary)" }}>
                    Compliance Checks
                  </h3>
                  <ul className="space-y-1.5">
                    {call.intelligence.compliance_checks.map((chk) => (
                      <li
                        key={chk.id}
                        className="ops-canvas ops-virtual-item flex items-start gap-2 rounded-[6px] border px-2.5 py-2 text-[12px]"
                        style={{ borderColor: "var(--border-rule)" }}
                      >
                        {chk.passed ? (
                          <CheckCircle2
                            className="mt-0.5 h-3.5 w-3.5 shrink-0"
                            strokeWidth={1.6}
                            style={{ color: "var(--ok)" }}
                            aria-hidden="true"
                          />
                        ) : (
                          <XCircle
                            className="mt-0.5 h-3.5 w-3.5 shrink-0"
                            strokeWidth={1.6}
                            style={{ color: "var(--danger)" }}
                            aria-hidden="true"
                          />
                        )}
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center justify-between gap-1.5">
                            <p className="font-medium leading-tight">{chk.label}</p>
                            <Badge tone={chk.passed ? "ok" : "danger"} mono>
                              {chk.passed ? "Passed" : "Failed"}
                            </Badge>
                          </div>
                          <p className="mt-0.5 text-[11px]" style={{ color: "var(--text-muted)" }}>
                            {chk.detail}
                          </p>
                        </div>
                      </li>
                    ))}
                  </ul>
                </div>

                {call.intelligence.risk_signals.length > 0 && (
                  <div className="space-y-1.5">
                    <h3 className="text-[11px] font-semibold" style={{ color: "var(--text-secondary)" }}>
                      Risk Signals
                    </h3>
                    <div className="space-y-1.5">
                      {call.intelligence.risk_signals.map((sig) => (
                        <div
                          key={sig.code}
                          className="ops-virtual-item rounded-[6px] border px-2.5 py-2 text-[11px]"
                          style={{
                            backgroundColor:
                              severityTone(sig.severity) === "danger"
                                ? "var(--danger-tint)"
                                : severityTone(sig.severity) === "warn"
                                  ? "var(--warn-tint)"
                                  : "var(--bg-rail)",
                            borderColor:
                              severityTone(sig.severity) === "danger"
                                ? "var(--danger-border)"
                                : severityTone(sig.severity) === "warn"
                                  ? "var(--warn-border)"
                                  : "var(--border-rule)",
                          }}
                        >
                          <Badge tone={severityTone(sig.severity)} mono>
                            {sig.code}
                          </Badge>
                          <p className="mt-1 leading-snug" style={{ color: "var(--text-primary)" }}>
                            {sig.label}
                          </p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </>
            )}
          </div>
        )}

        {tab === "audit" && (
          <div className="space-y-2">
            {call.audit_events.length === 0 ? (
              <p className="text-[12px]" style={{ color: "var(--text-muted)" }}>
                No immutable audit events recorded.
              </p>
            ) : (
              call.audit_events.map((evt) => (
                <div
                  key={evt.id}
                  className="ops-canvas ops-virtual-item rounded-[6px] border p-2.5"
                  style={{ borderColor: "var(--border-rule)" }}
                >
                  <div className="flex items-center justify-between gap-2 pb-1">
                    <Badge tone={severityTone(evt.severity)} mono>
                      {evt.event_type}
                    </Badge>
                    <span
                      className="font-mono-tech text-[11px]"
                      style={{ color: "var(--text-muted)" }}
                    >
                      {evt.created_at.slice(11, 19)}
                    </span>
                  </div>
                  <p className="text-[12px] leading-snug" style={{ color: "var(--text-secondary)" }}>
                    {evt.summary}
                  </p>
                </div>
              ))
            )}
          </div>
        )}

        {tab === "wire" && (
          <div className="space-y-2">
            {call.wire_frames.length === 0 ? (
              <p className="text-[12px]" style={{ color: "var(--text-muted)" }}>
                No ConversationRelay JSON frames captured yet.
              </p>
            ) : (
              call.wire_frames.map((frame, idx) => {
                const frameId = String(frame.id ?? idx);
                const inbound = frame.direction === "inbound";
                return (
                  <div
                    key={frameId}
                    className="ops-canvas ops-virtual-item rounded-[6px] border p-2"
                    style={{ borderColor: "var(--border-rule)" }}
                  >
                    <div className="flex items-center justify-between gap-2 pb-1">
                      <span
                        className="font-mono-tech text-[11px] font-semibold"
                        style={{ color: inbound ? "var(--accent-text)" : "var(--ok)" }}
                      >
                        {inbound ? "IN" : "OUT"} · {frame.frame_type}
                      </span>
                      <button
                        type="button"
                        onClick={() => handleCopy(frameId, frame.frame_type, frame.payload)}
                        aria-label={`Copy ${frame.frame_type} frame JSON`}
                        className="ops-transition ops-touch-target ops-btn-secondary ops-no-print inline-flex items-center gap-1 rounded-[4px] px-2 py-0.5 text-[11px]"
                        style={{ color: "var(--text-secondary)" }}
                      >
                        {copiedId === frameId ? (
                          <Check className="h-3 w-3" strokeWidth={1.6} aria-hidden="true" />
                        ) : (
                          <Copy className="h-3 w-3" strokeWidth={1.5} aria-hidden="true" />
                        )}
                        <span>{copiedId === frameId ? "Copied" : "Copy"}</span>
                      </button>
                    </div>
                    <pre
                      tabIndex={0}
                      aria-label={`${inbound ? "Inbound" : "Outbound"} ${frame.frame_type} frame JSON`}
                      className="font-mono-tech overflow-x-auto text-[11px] leading-snug"
                      style={{ color: "var(--text-secondary)" }}
                    >
                      {JSON.stringify(frame.payload, null, 2)}
                    </pre>
                  </div>
                );
              })
            )}
          </div>
        )}
      </div>
    </aside>
  );
});
