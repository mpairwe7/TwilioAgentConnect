"use client";

import { memo } from "react";
import { PhoneIncoming, RefreshCw } from "lucide-react";
import { Badge, type BadgeTone } from "@/components/ui/Badge";
import type { CallSummary } from "@/lib/types";

interface CallRosterProps {
  calls: CallSummary[];
  selectedCallSid: string | null;
  statusFilter: "ALL" | "LIVE" | "HANDOFF" | "CLOSED";
  loading: boolean;
  budgetMs?: number;
  warnMs?: number;
  onFilterChange: (filter: "ALL" | "LIVE" | "HANDOFF" | "CLOSED") => void;
  onSelectCall: (callSid: string) => void;
  onRefresh: () => void;
  onOpenSimulator: () => void;
}

const FILTERS: Array<"ALL" | "LIVE" | "HANDOFF" | "CLOSED"> = [
  "ALL",
  "LIVE",
  "HANDOFF",
  "CLOSED",
];

function statusTone(status: string): BadgeTone {
  if (status === "LIVE") return "ok";
  if (status === "HANDOFF") return "warn";
  return "neutral";
}

function ttftColor(ms: number | null, budgetMs: number, warnMs: number): string {
  if (ms === null) return "var(--text-muted)";
  if (ms <= budgetMs) return "var(--ok)";
  if (ms <= warnMs) return "var(--warn)";
  return "var(--danger)";
}

export const CallRoster = memo(function CallRoster({
  calls,
  selectedCallSid,
  statusFilter,
  loading,
  budgetMs = 500,
  warnMs = 700,
  onFilterChange,
  onSelectCall,
  onRefresh,
  onOpenSimulator,
}: CallRosterProps) {
  return (
    <aside
      className="ops-rail flex w-full shrink-0 flex-col border-b lg:h-full lg:min-h-0 lg:w-[280px] lg:border-r lg:border-b-0"
      aria-label="Call roster"
    >
      <div className="flex items-center justify-between px-3 pt-3 pb-2">
        <h2 className="text-[13px] font-semibold tracking-tight">Calls</h2>
        <button
          type="button"
          onClick={onRefresh}
          aria-label="Refresh call roster"
          className="ops-transition ops-touch-target ops-btn-secondary ops-no-print inline-flex min-h-8 min-w-8 items-center justify-center rounded-[5px]"
          style={{ color: "var(--text-secondary)" }}
        >
          <RefreshCw className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
        </button>
      </div>

      <div
        role="group"
        aria-label="Filter calls by status"
        className="flex flex-wrap gap-1 px-3 pb-2.5"
      >
        {FILTERS.map((filter) => {
          const active = statusFilter === filter;
          return (
            <button
              key={filter}
              type="button"
              aria-pressed={active}
              data-active={active}
              onClick={() => onFilterChange(filter)}
              className="ops-transition ops-chip-btn rounded-[5px] px-2 py-0.5 text-[11px] font-medium"
            >
              {filter === "ALL" ? "All" : filter.charAt(0) + filter.slice(1).toLowerCase()}
            </button>
          );
        })}
      </div>

      <div
        className="max-h-[38dvh] flex-1 overflow-y-auto border-t lg:max-h-none"
        style={{ borderColor: "var(--border-rule)" }}
      >
        {loading ? (
          <div className="space-y-2 p-3" aria-busy="true" aria-label="Loading calls">
            {[0, 1, 2].map((key) => (
              <div
                key={key}
                className="ops-surface h-16 animate-pulse rounded-[6px] border"
              />
            ))}
          </div>
        ) : calls.length === 0 ? (
          <div className="flex flex-col items-start gap-2.5 p-4">
            <PhoneIncoming
              className="h-5 w-5"
              strokeWidth={1.5}
              style={{ color: "var(--text-muted)" }}
              aria-hidden="true"
            />
            <p className="text-[13px] font-medium">No calls in this view</p>
            <p className="text-[12px] leading-relaxed" style={{ color: "var(--text-secondary)" }}>
              Start a simulated ConversationRelay call to inspect live guardrails, barge-ins, and
              per-turn latency.
            </p>
            <button
              type="button"
              onClick={onOpenSimulator}
              className="ops-transition ops-touch-target ops-btn-primary ops-no-print rounded-[6px] px-2.5 py-1.5 text-[12px] font-medium"
            >
              Open Call Simulator
            </button>
          </div>
        ) : (
          <ul className="divide-y divide-[var(--border-rule)]">
            {calls.map((call) => {
              const selected = call.call_sid === selectedCallSid;
              return (
                <li key={call.call_sid} className="ops-virtual-item">
                  <button
                    type="button"
                    aria-current={selected ? "true" : undefined}
                    data-active={selected}
                    onClick={() => onSelectCall(call.call_sid)}
                    className="ops-transition ops-row-btn flex min-h-[44px] w-full flex-col gap-1.5 px-3 py-2.5 text-left"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-[13px] font-semibold">
                        {call.customer_name ?? call.caller_masked}
                      </span>
                      <Badge tone={statusTone(call.status)} className="shrink-0 tracking-wide">
                        {call.status}
                      </Badge>
                    </div>
                    <div
                      className="flex items-center justify-between gap-2 text-[11px]"
                      style={{ color: "var(--text-secondary)" }}
                    >
                      <span className="font-mono-tech truncate">{call.call_sid}</span>
                      <span
                        className="font-mono-tech shrink-0 font-medium"
                        style={{ color: ttftColor(call.last_ttft_ms, budgetMs, warnMs) }}
                      >
                        {call.last_ttft_ms !== null ? `${Math.round(call.last_ttft_ms)} ms` : "—"}
                      </span>
                    </div>
                    <div className="flex items-center justify-between text-[11px]">
                      <span style={{ color: "var(--text-muted)" }}>
                        {call.stage.replaceAll("_", " ")}
                      </span>
                      {call.guardrail.pii_redaction_count > 0 && (
                        <span className="font-mono-tech" style={{ color: "var(--warn)" }}>
                          {call.guardrail.pii_redaction_count} redacted
                        </span>
                      )}
                    </div>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </aside>
  );
});
