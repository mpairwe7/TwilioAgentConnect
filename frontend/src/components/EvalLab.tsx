"use client";

import { Fragment, useState } from "react";
import { CheckCircle2, ChevronDown, ChevronRight, Play, XCircle } from "lucide-react";
import type { EvalRunReport, EvalScenarioMeta } from "@/lib/types";

interface EvalLabProps {
  scenarios: EvalScenarioMeta[];
  runs: EvalRunReport[];
  running: boolean;
  onRunSuite: () => void;
}

export function EvalLab({ scenarios, runs, running, onRunSuite }: EvalLabProps) {
  const [selectedRunId, setSelectedRunId] = useState<string | null>(runs[0]?.run_id ?? null);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const activeRun =
    runs.find((r) => r.run_id === selectedRunId) ?? runs[0] ?? null;

  return (
    <main className="mx-auto max-w-6xl space-y-5 p-5">
      <div
        className="flex flex-wrap items-center justify-between gap-4 rounded-[8px] border p-4"
        style={{
          backgroundColor: "var(--bg-surface)",
          borderColor: "var(--border-rule)",
        }}
      >
        <div>
          <h1 className="text-[18px] font-semibold tracking-tight">Golden Evaluation Lab</h1>
          <p className="mt-0.5 text-[13px]" style={{ color: "var(--text-secondary)" }}>
            Executes fixed ConversationRelay WebSocket test calls against the live ASGI runtime.
          </p>
        </div>

        <button
          type="button"
          disabled={running}
          onClick={onRunSuite}
          className="ops-transition inline-flex h-9 items-center gap-1.5 rounded-[6px] px-3.5 text-[13px] font-medium text-white disabled:cursor-not-allowed disabled:opacity-55"
          style={{ backgroundColor: "var(--accent)" }}
        >
          <Play className="h-4 w-4" strokeWidth={1.6} aria-hidden="true" />
          <span>{running ? "Running suite…" : "Run Full Eval Suite"}</span>
        </button>
      </div>

      {activeRun && (
        <div
          className="grid grid-cols-2 gap-3 rounded-[8px] border p-4 sm:grid-cols-4"
          style={{
            backgroundColor: "var(--bg-surface)",
            borderColor: "var(--border-rule)",
          }}
        >
          <div>
            <p className="text-[11px] font-medium" style={{ color: "var(--text-muted)" }}>
              Pass rate
            </p>
            <p
              className="font-mono-tech text-[20px] font-semibold"
              style={{
                color:
                  activeRun.passed === activeRun.total ? "var(--ok)" : "var(--danger)",
              }}
            >
              {activeRun.pass_rate}%
            </p>
          </div>
          <div>
            <p className="text-[11px] font-medium" style={{ color: "var(--text-muted)" }}>
              Scenarios
            </p>
            <p className="font-mono-tech text-[20px] font-semibold">
              {activeRun.passed}/{activeRun.total}
            </p>
          </div>
          <div>
            <p className="text-[11px] font-medium" style={{ color: "var(--text-muted)" }}>
              p50 TTFT
            </p>
            <p className="font-mono-tech text-[20px] font-semibold">
              {activeRun.p50_ttft_ms !== null ? `${activeRun.p50_ttft_ms} ms` : "—"}
            </p>
          </div>
          <div>
            <p className="text-[11px] font-medium" style={{ color: "var(--text-muted)" }}>
              p95 TTFT
            </p>
            <p className="font-mono-tech text-[20px] font-semibold">
              {activeRun.p95_ttft_ms !== null ? `${activeRun.p95_ttft_ms} ms` : "—"}
            </p>
          </div>
        </div>
      )}

      {runs.length > 1 && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[12px] font-medium" style={{ color: "var(--text-secondary)" }}>
            Run history:
          </span>
          {runs.slice(0, 6).map((run) => {
            const active = activeRun?.run_id === run.run_id;
            return (
              <button
                key={run.run_id}
                type="button"
                onClick={() => setSelectedRunId(run.run_id)}
                className="font-mono-tech ops-transition rounded-[5px] border px-2 py-1 text-[11px]"
                style={{
                  backgroundColor: active ? "var(--accent-tint)" : "var(--bg-surface)",
                  borderColor: active ? "var(--accent)" : "var(--border-rule)",
                  color: active ? "var(--accent-text)" : "var(--text-secondary)",
                }}
              >
                {run.run_id} ({run.passed}/{run.total})
              </button>
            );
          })}
        </div>
      )}

      <div
        className="overflow-x-auto rounded-[8px] border"
        style={{
          backgroundColor: "var(--bg-surface)",
          borderColor: "var(--border-rule)",
        }}
      >
        <table className="w-full border-collapse text-left text-[13px]">
          <thead>
            <tr
              className="border-b text-[11px] font-semibold"
              style={{
                backgroundColor: "var(--bg-rail)",
                borderColor: "var(--border-rule)",
                color: "var(--text-secondary)",
              }}
            >
              <th className="px-4 py-2.5">Scenario</th>
              <th className="px-4 py-2.5">Category</th>
              <th className="px-4 py-2.5">Budget</th>
              <th className="px-4 py-2.5">Max TTFT</th>
              <th className="px-4 py-2.5">Result</th>
            </tr>
          </thead>
          <tbody className="divide-y" style={{ borderColor: "var(--border-rule)" }}>
            {scenarios.map((scenario) => {
              const result = activeRun?.results.find(
                (r) => r.scenario_id === scenario.scenario_id,
              );
              const expanded = expandedId === scenario.scenario_id;
              return (
                <Fragment key={scenario.scenario_id}>
                  <tr>
                    <td className="px-4 py-3">
                      <button
                        type="button"
                        onClick={() =>
                          setExpandedId(expanded ? null : scenario.scenario_id)
                        }
                        className="flex items-start gap-2 text-left"
                      >
                        {expanded ? (
                          <ChevronDown className="mt-0.5 h-4 w-4 shrink-0" strokeWidth={1.6} aria-hidden="true" />
                        ) : (
                          <ChevronRight className="mt-0.5 h-4 w-4 shrink-0" strokeWidth={1.6} aria-hidden="true" />
                        )}
                        <div>
                          <div className="font-semibold">{scenario.title}</div>
                          <div className="text-[12px]" style={{ color: "var(--text-secondary)" }}>
                            {scenario.description}
                          </div>
                        </div>
                      </button>
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap text-[12px]" style={{ color: "var(--text-secondary)" }}>
                      {scenario.category}
                    </td>
                    <td className="font-mono-tech px-4 py-3 whitespace-nowrap text-[12px]">
                      &le; {scenario.max_ttft_ms} ms
                    </td>
                    <td className="font-mono-tech px-4 py-3 whitespace-nowrap text-[12px]">
                      {result ? `${result.max_ttft_ms} ms` : "—"}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      {!result ? (
                        <span className="text-[12px]" style={{ color: "var(--text-muted)" }}>
                          Not run
                        </span>
                      ) : result.passed ? (
                        <span
                          className="inline-flex items-center gap-1 rounded-[4px] border px-2 py-0.5 text-[11px] font-semibold"
                          style={{
                            backgroundColor: "var(--ok-tint)",
                            borderColor: "var(--ok-border)",
                            color: "var(--ok)",
                          }}
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" strokeWidth={1.6} aria-hidden="true" />
                          PASS
                        </span>
                      ) : (
                        <span
                          className="inline-flex items-center gap-1 rounded-[4px] border px-2 py-0.5 text-[11px] font-semibold"
                          style={{
                            backgroundColor: "var(--danger-tint)",
                            borderColor: "var(--danger-border)",
                            color: "var(--danger)",
                          }}
                        >
                          <XCircle className="h-3.5 w-3.5" strokeWidth={1.6} aria-hidden="true" />
                          FAIL
                        </span>
                      )}
                    </td>
                  </tr>
                  {expanded && (
                    <tr
                      key={`${scenario.scenario_id}-details`}
                      style={{ backgroundColor: "var(--bg-canvas)" }}
                    >
                      <td colSpan={5} className="px-10 py-3">
                        <ul className="space-y-1 text-[12px]">
                          {(result?.checks ?? []).length > 0
                            ? result!.checks.map((chk) => (
                                <li
                                  key={chk.name}
                                  className="font-mono-tech flex flex-wrap items-center gap-2"
                                >
                                  <span
                                    style={{
                                      color: chk.passed ? "var(--ok)" : "var(--danger)",
                                    }}
                                  >
                                    [{chk.passed ? "PASS" : "FAIL"}]
                                  </span>
                                  <span>{chk.name}</span>
                                  {chk.detail && (
                                    <span style={{ color: "var(--text-muted)" }}>
                                      — {chk.detail}
                                    </span>
                                  )}
                                </li>
                              ))
                            : scenario.expected_assertions.map((a) => (
                                <li key={a} style={{ color: "var(--text-secondary)" }}>
                                  • {a}
                                </li>
                              ))}
                        </ul>
                      </td>
                    </tr>
                  )}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
    </main>
  );
}
