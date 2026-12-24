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
  const maxTotal = Math.max(
    warnMs + 150,
    ...samples.map((s) => s.latency?.total_ms ?? 0),
  );

  return (
    <section
      className="border-t px-4 py-3"
      style={{
        backgroundColor: "var(--bg-surface)",
        borderColor: "var(--border-rule)",
      }}
      aria-label="Turn latency waterfall"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 pb-2">
        <h2 className="text-[13px] font-semibold tracking-tight">Per-Turn Latency Waterfall</h2>
        <div
          className="flex items-center gap-3 text-[11px]"
          style={{ color: "var(--text-secondary)" }}
        >
          <span className="inline-flex items-center gap-1">
            <span className="wf-seg-guardrail inline-block h-2 w-2 rounded-[2px]" style={{ backgroundColor: "var(--accent)" }} />
            Guardrail
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="wf-seg-tool inline-block h-2 w-2 rounded-[2px]" style={{ backgroundColor: "var(--warn)" }} />
            Tool
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="wf-seg-stream inline-block h-2 w-2 rounded-[2px]" style={{ backgroundColor: "var(--ok)" }} />
            Stream
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="inline-block h-3 w-0.5" style={{ backgroundColor: "var(--text-primary)" }} />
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
        <div className="space-y-2">
          {samples.map((turn) => {
            const latency = turn.latency!;
            const guardMs = Math.max(0, latency.guardrail_ms);
            const toolMs = Math.max(0, latency.tool_ms);
            const streamMs = Math.max(0, latency.total_ms - guardMs - toolMs);
            const guardPct = Math.min(100, (guardMs / maxTotal) * 100);
            const toolPct = Math.min(100 - guardPct, (toolMs / maxTotal) * 100);
            const streamPct = Math.min(100 - guardPct - toolPct, (streamMs / maxTotal) * 100);
            const ttftLeft = Math.min(99, Math.max(1, (latency.llm_ttft_ms / maxTotal) * 100));
            const budgetLeft = Math.min(99, (budgetMs / maxTotal) * 100);
            const warnLeft = Math.min(99, (warnMs / maxTotal) * 100);

            return (
              <div
                key={`wf-${turn.id}`}
                className="grid grid-cols-[72px_1fr_92px] items-center gap-3 text-[11px]"
              >
                <span className="font-mono-tech" style={{ color: "var(--text-secondary)" }}>
                  Turn #{turn.turn_id}
                </span>
                <div
                  className="relative h-4 overflow-hidden rounded-[4px] border"
                  style={{
                    backgroundColor: "var(--bg-rail)",
                    borderColor: "var(--border-rule)",
                  }}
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
                <span
                  className="font-mono-tech text-right font-medium"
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
            );
          })}
        </div>
      )}
    </section>
  );
});
