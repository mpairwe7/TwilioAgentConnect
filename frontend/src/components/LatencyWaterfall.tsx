"use client";

import { memo } from "react";
import type { TurnRecord } from "@/lib/types";

interface LatencyWaterfallProps {
  turns: TurnRecord[];
  budgetMs?: number;
  warnMs?: number;
}

export const LatencyWaterfall = memo(function LatencyWaterfall({
  turns,
  budgetMs = 500,
  warnMs = 700,
}: LatencyWaterfallProps) {
  const samples = turns.filter((t) => t.role === "assistant" && t.latency !== null);
  const maxTotal = Math.max(warnMs + 150, ...samples.map((s) => s.latency?.total_ms ?? 0));

  return (
    <section
      className="@container ops-surface border-t px-4 py-3"
      aria-label="Turn latency waterfall"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 pb-2">
        <h2 className="text-[13px] font-semibold tracking-tight">Per-Turn Latency Waterfall</h2>
        <div
          className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px]"
          style={{ color: "var(--text-secondary)" }}
        >
          <span className="inline-flex items-center gap-1">
            <span
              className="wf-seg-guardrail inline-block h-2 w-2 rounded-[2px]"
              style={{ backgroundColor: "var(--accent)" }}
            />
            Guardrail
          </span>
          <span className="inline-flex items-center gap-1">
            <span
              className="wf-seg-tool inline-block h-2 w-2 rounded-[2px]"
              style={{ backgroundColor: "var(--warn)" }}
            />
            Tool
          </span>
          <span className="inline-flex items-center gap-1">
            <span
              className="wf-seg-stream inline-block h-2 w-2 rounded-[2px]"
              style={{ backgroundColor: "var(--ok)" }}
            />
            Stream
          </span>
          <span className="inline-flex items-center gap-1">
            <span
              className="inline-block h-3 w-0.5"
              style={{ backgroundColor: "var(--text-primary)" }}
            />
            TTFT pin
          </span>
          <span className="font-mono-tech">
            Target {budgetMs} ms / Warn {warnMs} ms
          </span>
        </div>
      </div>

      {samples.length === 0 ? (
        <p className="text-[12px]" style={{ color: "var(--text-muted)" }}>
          No completed assistant turns recorded yet.
        </p>
      ) : (
        <div className="space-y-2.5">
          {samples.map((turn) => {
            const latency = turn.latency;
            if (!latency) return null;
            const guardMs = Math.max(0, latency.guardrail_ms);
            const toolMs = Math.max(0, latency.tool_ms);
            const streamMs = Math.max(0, latency.total_ms - guardMs - toolMs);
            const guardPct = Math.min(100, (guardMs / maxTotal) * 100);
            const toolPct = Math.min(100 - guardPct, (toolMs / maxTotal) * 100);
            const streamPct = Math.min(100 - guardPct - toolPct, (streamMs / maxTotal) * 100);
            const ttftLeft = Math.min(99, Math.max(1, (latency.llm_ttft_ms / maxTotal) * 100));
            const budgetLeft = Math.min(99, (budgetMs / maxTotal) * 100);
            const warnLeft = Math.min(99, (warnMs / maxTotal) * 100);
            const summaryLabel = `Guardrail ${guardMs.toFixed(1)} ms, Tool ${Math.round(toolMs)} ms, Stream ${streamMs.toFixed(1)} ms, TTFT ${Math.round(latency.llm_ttft_ms)} ms, Total ${Math.round(latency.total_ms)} ms`;

            return (
              <div key={`wf-${turn.id}`} className="ops-virtual-item space-y-1">
                <div className="flex flex-col gap-1 text-[11px] @sm:grid @sm:grid-cols-[72px_1fr_84px] @sm:items-center @sm:gap-3">
                  <div className="flex items-center justify-between gap-2 @sm:contents">
                    <span className="font-mono-tech" style={{ color: "var(--text-secondary)" }}>
                      Turn #{turn.turn_id}
                    </span>
                    <span
                      className="font-mono-tech font-medium @sm:order-3 @sm:text-right"
                      style={{
                        color:
                          latency.llm_ttft_ms <= budgetMs
                            ? "var(--ok)"
                            : latency.llm_ttft_ms <= warnMs
                              ? "var(--warn)"
                              : "var(--danger)",
                      }}
                    >
                      {Math.round(latency.total_ms)} ms
                    </span>
                  </div>
                  <div
                    role="img"
                    aria-label={`Turn ${turn.turn_id} latency: ${summaryLabel}`}
                    className="ops-rail relative h-4 overflow-hidden rounded-[4px] border @sm:order-2"
                  >
                    <div className="flex h-full w-full">
                      {guardMs > 0 && (
                        <div
                          className="wf-seg-guardrail"
                          style={{
                            width: `${Math.max(guardPct, 0.8)}%`,
                            backgroundColor: "var(--accent)",
                          }}
                          title={`Guardrail: ${guardMs} ms`}
                        />
                      )}
                      {toolMs > 0 && (
                        <div
                          className="wf-seg-tool"
                          style={{
                            width: `${Math.max(toolPct, 1.2)}%`,
                            backgroundColor: "var(--warn)",
                          }}
                          title={`Tool: ${toolMs} ms`}
                        />
                      )}
                      {streamMs > 0 && (
                        <div
                          className="wf-seg-stream"
                          style={{
                            width: `${Math.max(streamPct, 0.8)}%`,
                            backgroundColor: "var(--ok)",
                          }}
                          title={`Stream: ${streamMs.toFixed(1)} ms`}
                        />
                      )}
                    </div>
                    <div
                      data-testid="ttft-marker"
                      aria-label={`Cumulative TTFT ${Math.round(latency.llm_ttft_ms)} ms`}
                      className="wf-marker pointer-events-none absolute top-0 bottom-0 w-0.5"
                      style={{ left: `${ttftLeft}%`, backgroundColor: "var(--text-primary)" }}
                      title={`Cumulative TTFT: ${latency.llm_ttft_ms} ms`}
                    />
                    <div
                      className="pointer-events-none absolute top-0 bottom-0 w-px"
                      style={{ left: `${budgetLeft}%`, backgroundColor: "var(--ok)" }}
                      aria-hidden="true"
                    />
                    <div
                      className="pointer-events-none absolute top-0 bottom-0 w-px"
                      style={{ left: `${warnLeft}%`, backgroundColor: "var(--danger)" }}
                      aria-hidden="true"
                    />
                  </div>
                </div>
                <p
                  className="font-mono-tech text-[11px] @sm:pl-[84px]"
                  style={{ color: "var(--text-muted)" }}
                >
                  G {guardMs.toFixed(1)} · T {Math.round(toolMs)} · S {streamMs.toFixed(1)} · TTFT{" "}
                  {Math.round(latency.llm_ttft_ms)} ms
                </p>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
});
