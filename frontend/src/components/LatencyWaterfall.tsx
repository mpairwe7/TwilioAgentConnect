"use client";

import type { TurnRecord } from "@/lib/types";

interface LatencyWaterfallProps {
  turns: TurnRecord[];
  budgetMs?: number;
  warnMs?: number;
}

export function LatencyWaterfall({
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
            <span className="inline-block h-2 w-2 rounded-[2px]" style={{ backgroundColor: "var(--accent)" }} />
            Guardrail
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="inline-block h-2 w-2 rounded-[2px]" style={{ backgroundColor: "var(--ok)" }} />
            LLM TTFT
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="inline-block h-2 w-2 rounded-[2px]" style={{ backgroundColor: "var(--warn)" }} />
            Tool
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
            const guardPct = Math.min(100, (latency.guardrail_ms / maxTotal) * 100);
            const ttftPct = Math.min(100 - guardPct, (latency.llm_ttft_ms / maxTotal) * 100);
            const toolPct = Math.min(
              100 - guardPct - ttftPct,
              (latency.tool_ms / maxTotal) * 100,
            );
            const budgetLeft = Math.min(100, (budgetMs / maxTotal) * 100);
            const warnLeft = Math.min(100, (warnMs / maxTotal) * 100);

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
                    {latency.guardrail_ms > 0 && (
                      <div
                        style={{
                          width: `${Math.max(guardPct, 0.8)}%`,
                          backgroundColor: "var(--accent)",
                        }}
                        title={`Guardrail: ${latency.guardrail_ms} ms`}
                      />
                    )}
                    {latency.llm_ttft_ms > 0 && (
                      <div
                        style={{
                          width: `${Math.max(ttftPct, 0.8)}%`,
                          backgroundColor: "var(--ok)",
                        }}
                        title={`LLM TTFT: ${latency.llm_ttft_ms} ms`}
                      />
                    )}
                    {latency.tool_ms > 0 && (
                      <div
                        style={{
                          width: `${Math.max(toolPct, 1.2)}%`,
                          backgroundColor: "var(--warn)",
                        }}
                        title={`Tool: ${latency.tool_ms} ms`}
                      />
                    )}
                  </div>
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
}
