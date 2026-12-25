"use client";

import { memo, useState } from "react";
import { Check, CheckCircle2, Copy, ShieldAlert, UserCheck } from "lucide-react";
import { Badge, type BadgeTone } from "@/components/ui/Badge";
import { useClipboardFeedback } from "@/lib/useClipboardFeedback";
import type { HandoffRecord } from "@/lib/types";

interface HandoffDeskProps {
  handoffs: HandoffRecord[];
  busyId: string | null;
  onClaim: (handoffId: string, supervisorName: string) => void;
  onResolve: (handoffId: string) => void;
}

function statusTone(status: HandoffRecord["status"]): BadgeTone {
  if (status === "QUEUED") return "warn";
  if (status === "CLAIMED") return "accent";
  return "ok";
}

export const HandoffDesk = memo(function HandoffDesk({
  handoffs,
  busyId,
  onClaim,
  onResolve,
}: HandoffDeskProps) {
  const [selectedId, setSelectedId] = useState<string | null>(handoffs[0]?.handoff_id ?? null);
  const [supervisorName, setSupervisorName] = useState("Jordan Hayes");
  const active = handoffs.find((h) => h.handoff_id === selectedId) ?? handoffs[0] ?? null;
  const activeRoom =
    active?.status === "CLAIMED"
      ? active.conference_room ?? `aegis-handoff-${active.handoff_id}`
      : null;
  const { copiedId, copyError, copyAnnouncement, copy } = useClipboardFeedback(active?.handoff_id);

  const handleCopyRoom = async (room: string) => {
    await copy(
      room,
      room,
      `Conference room ${room}`,
      `Could not copy conference room ${room}. Clipboard access is unavailable.`,
    );
  };

  return (
    <div className="grid min-h-0 flex-1 grid-cols-1 lg:h-full lg:grid-cols-[320px_1fr]">
      <aside
        className="ops-rail flex max-h-[36dvh] flex-col overflow-y-auto border-b lg:h-full lg:max-h-none lg:border-r lg:border-b-0"
        aria-label="Escalation queue"
      >
        <div
          className="flex shrink-0 items-center justify-between border-b px-4 py-3"
          style={{ borderColor: "var(--border-rule)" }}
        >
          <h1 className="text-[15px] font-semibold tracking-tight">Handoff Queue</h1>
          <span className="font-mono-tech text-[11px]" style={{ color: "var(--text-secondary)" }}>
            {handoffs.length} total
          </span>
        </div>

        {handoffs.length === 0 ? (
          <div className="space-y-2 p-4">
            <UserCheck
              className="h-5 w-5"
              strokeWidth={1.5}
              style={{ color: "var(--text-muted)" }}
              aria-hidden="true"
            />
            <p className="text-[13px] font-medium">Queue is clear</p>
            <p className="text-[12px] leading-relaxed" style={{ color: "var(--text-secondary)" }}>
              High-value disputes (&gt;$2,500), 3x verification lockouts, and manual escalation
              requests appear here with full redacted context.
            </p>
          </div>
        ) : (
          <ul className="divide-y divide-[var(--border-rule)]">
            {handoffs.map((item) => {
              const selected = active?.handoff_id === item.handoff_id;
              return (
                <li key={item.handoff_id} className="ops-virtual-item">
                  <button
                    type="button"
                    aria-current={selected ? "true" : undefined}
                    data-active={selected}
                    onClick={() => setSelectedId(item.handoff_id)}
                    className="ops-transition ops-row-btn flex min-h-[44px] w-full flex-col gap-1.5 px-4 py-3 text-left"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-[13px] font-semibold">
                        {item.packet.customer_name}
                      </span>
                      <Badge tone={statusTone(item.status)}>{item.status}</Badge>
                    </div>
                    <div
                      className="flex items-center justify-between text-[11px]"
                      style={{ color: "var(--text-secondary)" }}
                    >
                      <span className="font-mono-tech">{item.handoff_id}</span>
                      <span>{item.reason_code.replaceAll("_", " ")}</span>
                    </div>
                    <span className="font-mono-tech text-[11px]" style={{ color: "var(--text-muted)" }}>
                      Risk {item.packet.risk_score}/100 · {item.packet.verification_status}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </aside>

      <main id="main-content" tabIndex={-1} className="@container min-h-0 p-4 sm:p-5 lg:h-full lg:overflow-y-auto">
        <div aria-live="polite" className="sr-only">
          {copyAnnouncement}
        </div>

        {!active ? (
          <div className="ops-card p-6">
            <p className="text-[13px]" style={{ color: "var(--text-secondary)" }}>
              Select an escalation from the queue or trigger a high-value dispute from the Call
              Simulator to inspect the specialist briefing packet.
            </p>
          </div>
        ) : (
          <div className="mx-auto max-w-4xl space-y-5">
            <div className="ops-card flex flex-wrap items-start justify-between gap-4 p-4">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-[18px] font-semibold tracking-tight">
                    {active.packet.customer_name}
                  </h2>
                  <Badge tone={statusTone(active.status)} className="px-2 py-0.5">
                    {active.status}
                  </Badge>
                  <Badge
                    tone={active.packet.verification_status === "VERIFIED" ? "ok" : "danger"}
                    mono
                    className="px-2 py-0.5"
                  >
                    {active.packet.verification_status}
                  </Badge>
                </div>
                <p className="font-mono-tech text-[12px]" style={{ color: "var(--text-secondary)" }}>
                  {active.handoff_id} · Call {active.call_sid} · {active.packet.caller_masked} · Risk{" "}
                  {active.packet.risk_score}/100
                </p>
                {active.claimed_by && (
                  <p className="text-[12px]" style={{ color: "var(--accent-text)" }}>
                    Claimed by {active.claimed_by}
                  </p>
                )}
                {activeRoom && (
                  <div className="min-w-0 space-y-1.5 pt-0.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <p
                        className="font-mono-tech min-w-0 break-all text-[12px]"
                        style={{ color: "var(--text-primary)" }}
                      >
                        Conference Room: {activeRoom}
                        {active.dial_status ? ` · ${active.dial_status}` : ""}
                      </p>
                      <button
                        type="button"
                        onClick={() => void handleCopyRoom(activeRoom)}
                        aria-label={`Copy conference room ${activeRoom}`}
                        className="ops-transition ops-touch-target ops-btn-secondary ops-no-print inline-flex items-center gap-1 rounded-[5px] px-2 py-0.5 text-[11px] font-medium"
                      >
                        {copiedId === activeRoom ? (
                          <Check className="h-3 w-3" strokeWidth={1.6} aria-hidden="true" />
                        ) : (
                          <Copy className="h-3 w-3" strokeWidth={1.5} aria-hidden="true" />
                        )}
                        <span>{copiedId === activeRoom ? "Copied" : "Copy Room"}</span>
                      </button>
                    </div>
                    {copyError && (
                      <div role="alert" className="ops-alert ops-alert-danger rounded-[6px]">
                        {copyError}
                      </div>
                    )}
                  </div>
                )}
              </div>

              <div className="ops-no-print flex flex-wrap items-center gap-2">
                {active.status === "QUEUED" && (
                  <>
                    <label className="sr-only" htmlFor="supervisor-name-input">
                      Supervisor name
                    </label>
                    <input
                      id="supervisor-name-input"
                      type="text"
                      value={supervisorName}
                      onChange={(e) => setSupervisorName(e.target.value)}
                      className="ops-input ops-touch-target min-h-9 rounded-[6px] px-2.5 py-1.5"
                    />
                    <button
                      type="button"
                      disabled={busyId === active.handoff_id}
                      onClick={() =>
                        onClaim(active.handoff_id, supervisorName.trim() || "On-Duty Lead")
                      }
                      className="ops-transition ops-touch-target ops-btn-primary inline-flex min-h-9 items-center gap-1.5 rounded-[6px] px-3 text-[13px] font-medium disabled:opacity-50"
                    >
                      <UserCheck className="h-4 w-4" strokeWidth={1.6} aria-hidden="true" />
                      Claim Handoff
                    </button>
                  </>
                )}
                {active.status !== "RESOLVED" && (
                  <button
                    type="button"
                    disabled={busyId === active.handoff_id}
                    onClick={() => onResolve(active.handoff_id)}
                    className="ops-transition ops-touch-target ops-btn-secondary inline-flex min-h-9 items-center gap-1.5 rounded-[6px] px-3 text-[13px] font-medium disabled:opacity-50"
                  >
                    <CheckCircle2 className="h-4 w-4" strokeWidth={1.6} aria-hidden="true" />
                    Resolve Escalation
                  </button>
                )}
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 @xl:grid-cols-2">
              <section className="ops-card space-y-2 p-4">
                <div className="flex items-center gap-1.5">
                  <ShieldAlert
                    className="h-4 w-4"
                    strokeWidth={1.6}
                    style={{ color: "var(--warn)" }}
                    aria-hidden="true"
                  />
                  <h3 className="text-[13px] font-semibold">Recommended Next Step</h3>
                </div>
                <p className="text-[13px] leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                  {active.packet.recommended_next_step}
                </p>
                <h3 className="pt-2 text-[13px] font-semibold">Conversation Memory Summary</h3>
                <p className="text-[13px] leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                  {active.packet.memory_summary}
                </p>
              </section>

              <section className="ops-card space-y-2 p-4">
                <h3 className="text-[13px] font-semibold">Executed Actions</h3>
                {active.packet.executed_actions.length === 0 ? (
                  <p className="text-[12px]" style={{ color: "var(--text-muted)" }}>
                    No account mutations executed prior to escalation.
                  </p>
                ) : (
                  <ul className="space-y-1.5">
                    {active.packet.executed_actions.map((act, idx) => (
                      <li
                        key={`${act}-${idx}`}
                        className="font-mono-tech ops-rail rounded-[5px] border px-2.5 py-1 text-[12px]"
                      >
                        {act}
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </div>

            <section className="ops-card p-4">
              <h3 className="pb-2 text-[13px] font-semibold">Redacted HandoffData Payload</h3>
              <pre
                tabIndex={0}
                aria-label="Redacted handoff payload JSON"
                className="font-mono-tech ops-canvas overflow-x-auto rounded-[6px] border p-3 text-[11px] leading-relaxed"
                style={{ borderColor: "var(--border-rule)", color: "var(--text-secondary)" }}
              >
                {JSON.stringify(active.packet, null, 2)}
              </pre>
            </section>
          </div>
        )}
      </main>
    </div>
  );
});
