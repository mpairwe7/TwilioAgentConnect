"use client";

import { memo } from "react";
import { AlertOctagon, Clock, Scissors, ShieldX, Wrench } from "lucide-react";
import type { TurnRecord } from "@/lib/types";

interface TranscriptStreamProps {
  turns: TurnRecord[];
  budgetMs?: number;
  warnMs?: number;
}

export const TranscriptStream = memo(function TranscriptStream({
  turns,
  budgetMs = 500,
  warnMs = 700,
}: TranscriptStreamProps) {
  if (turns.length === 0) {
    return (
      <div className="p-4 text-[13px]" style={{ color: "var(--text-secondary)" }}>
        Waiting for the first ConversationRelay utterance.
      </div>
    );
  }

  return (
    <div className="space-y-3 p-4" aria-label="Call transcript">
      <div className="flex items-center justify-between">
        <h2 className="text-[13px] font-semibold tracking-tight">Transcript</h2>
        <span className="font-mono-tech text-[11px]" style={{ color: "var(--text-muted)" }}>
          {turns.length} entries
        </span>
      </div>

      <ol className="space-y-2.5">
        {turns.map((turn) => {
          const isUser = turn.role === "user";
          return (
            <li
              key={turn.id}
              className="rounded-[6px] border px-3 py-2.5"
              style={{
                backgroundColor: isUser ? "var(--bg-rail)" : "var(--bg-surface)",
                borderColor: turn.interrupted ? "var(--warn-border)" : "var(--border-rule)",
              }}
            >
              <div className="flex flex-wrap items-center justify-between gap-2 pb-1">
                <div className="flex items-center gap-2">
                  <span className="text-[12px] font-semibold">
                    {isUser ? "Caller" : "Aegis Agent"}
                  </span>
                  <span
                    className="font-mono-tech text-[11px]"
                    style={{ color: "var(--text-muted)" }}
                  >
                    turn #{turn.turn_id}
                  </span>
                </div>
                {turn.latency && turn.role === "assistant" && (
                  <span
                    className="font-mono-tech text-[11px]"
                    style={{
                      color:
                        turn.latency.llm_ttft_ms <= budgetMs
                          ? "var(--ok)"
                          : turn.latency.llm_ttft_ms <= warnMs
                            ? "var(--warn)"
                            : "var(--danger)",
                    }}
                  >
                    TTFT {Math.round(turn.latency.llm_ttft_ms)} ms · Total{" "}
                    {Math.round(turn.latency.total_ms)} ms
                  </span>
                )}
              </div>

              <p className="max-w-[72ch] text-[13px] leading-relaxed">{turn.content}</p>

              {turn.interrupted && (
                <div
                  className="mt-2 flex flex-wrap items-center gap-1.5 rounded-[5px] border px-2 py-1 text-[11px] font-medium"
                  style={{
                    backgroundColor: "var(--warn-tint)",
                    borderColor: "var(--warn-border)",
                    color: "var(--warn)",
                  }}
                >
                  <Scissors className="h-3 w-3" strokeWidth={1.6} aria-hidden="true" />
                  <span>Barge-in cut — truncated to exact heard utterance</span>
                </div>
              )}

              {turn.tool_events.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {turn.tool_events.map((tool, idx) => {
                    const denied =
                      tool.policy_code === "POLICY_DENIED" ||
                      tool.policy_code === "ESCALATION_REQUIRED";
                    const failed = !tool.ok || tool.timed_out;
                    const style: React.CSSProperties =
                      denied || failed
                        ? {
                            backgroundColor: "var(--danger-tint)",
                            borderColor: "var(--danger-border)",
                            color: "var(--danger)",
                          }
                        : tool.filler_emitted
                          ? {
                              backgroundColor: "var(--warn-tint)",
                              borderColor: "var(--warn-border)",
                              color: "var(--warn)",
                            }
                          : {
                              backgroundColor: "var(--ok-tint)",
                              borderColor: "var(--ok-border)",
                              color: "var(--ok)",
                            };
                    return (
                      <span
                        key={`${tool.tool_name}-${idx}`}
                        className="font-mono-tech inline-flex items-center gap-1 rounded-[4px] border px-2 py-0.5 text-[11px]"
                        style={style}
                      >
                        {denied ? (
                          <ShieldX className="h-3 w-3" strokeWidth={1.6} aria-hidden="true" />
                        ) : failed ? (
                          <AlertOctagon className="h-3 w-3" strokeWidth={1.6} aria-hidden="true" />
                        ) : tool.filler_emitted ? (
                          <Clock className="h-3 w-3" strokeWidth={1.6} aria-hidden="true" />
                        ) : (
                          <Wrench className="h-3 w-3" strokeWidth={1.6} aria-hidden="true" />
                        )}
                        {tool.tool_name} · {tool.policy_code} · {Math.round(tool.duration_ms)} ms
                        {tool.filler_emitted ? " · filler" : ""}
                      </span>
                    );
                  })}
                </div>
              )}
            </li>
          );
        })}
      </ol>
    </div>
  );
});
