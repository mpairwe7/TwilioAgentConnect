"use client";

import { Fragment, memo, useEffect, useRef, useState } from "react";
import { CheckCircle2, ChevronDown, ChevronRight, Play, XCircle } from "lucide-react";
import { Badge } from "@/components/ui/Badge";
import type { EvalRunReport, EvalScenarioMeta, EvalScenarioResult } from "@/lib/types";

interface EvalLabProps {
  scenarios: EvalScenarioMeta[];
  runs: EvalRunReport[];
  running: boolean;
  loadingScenarios?: boolean;
  onRunSuite: () => void;
}

function ResultBadge({ result }: { result: EvalScenarioResult | undefined }) {
  if (!result) {
    return (
      <span className="text-[12px]" style={{ color: "var(--text-muted)" }}>
        Not run
      </span>
    );
  }
  if (result.passed) {
    return (
      <Badge tone="ok" className="px-2 py-0.5">
        <CheckCircle2 className="h-3.5 w-3.5" strokeWidth={1.6} aria-hidden="true" />
        PASS
      </Badge>
    );
  }
  return (
    <Badge tone="danger" className="px-2 py-0.5">
      <XCircle className="h-3.5 w-3.5" strokeWidth={1.6} aria-hidden="true" />
      FAIL
    </Badge>
  );
}

function ScenarioChecksList({
  scenario,
  result,
}: {
  scenario: EvalScenarioMeta;
  result: EvalScenarioResult | undefined;
}) {
  const checks = result?.checks ?? [];
  return (
    <ul className="space-y-1 text-[12px]">
      {checks.length > 0
        ? checks.map((chk) => (
            <li key={chk.name} className="font-mono-tech flex flex-wrap items-center gap-2">
              <span style={{ color: chk.passed ? "var(--ok)" : "var(--danger)" }}>
                [{chk.passed ? "PASS" : "FAIL"}]
              </span>
              <span>{chk.name}</span>
              {chk.detail && <span style={{ color: "var(--text-muted)" }}>— {chk.detail}</span>}
            </li>
          ))
        : scenario.expected_assertions.map((a) => (
            <li key={a} style={{ color: "var(--text-secondary)" }}>
              • {a}
            </li>
          ))}
    </ul>
  );
}

export const EvalLab = memo(function EvalLab({
  scenarios,
  runs,
  running,
  loadingScenarios = false,
  onRunSuite,
}: EvalLabProps) {
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const prevRunningRef = useRef(running);

  useEffect(() => {
    if (prevRunningRef.current && !running) {
      setSelectedRunId(null);
    }
    prevRunningRef.current = running;
  }, [running]);

  const activeRun =
    (selectedRunId ? runs.find((r) => r.run_id === selectedRunId) : undefined) ?? runs[0] ?? null;

  return (
    <main
      id="main-content"
      tabIndex={-1}
      className="@container min-h-0 flex-1 overflow-y-auto p-4 sm:p-5"
    >
      <div className="mx-auto max-w-6xl space-y-5">
        <div className="ops-card flex flex-wrap items-center justify-between gap-4 p-4">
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
            className="ops-transition ops-touch-target ops-btn-primary ops-no-print inline-flex min-h-9 items-center gap-1.5 rounded-[6px] px-3.5 text-[13px] font-medium disabled:cursor-not-allowed disabled:opacity-55"
          >
            <Play className="h-4 w-4" strokeWidth={1.6} aria-hidden="true" />
            <span>{running ? "Running suite…" : "Run Full Eval Suite"}</span>
          </button>
        </div>

        {activeRun && (
          <div className="ops-card space-y-2 p-4">
            <p className="font-mono-tech text-[11px]" style={{ color: "var(--text-muted)" }}>
              Showing run {activeRun.run_id}
            </p>
            <dl className="grid grid-cols-2 gap-3 @lg:grid-cols-4">
              <div>
                <dt className="text-[11px] font-medium" style={{ color: "var(--text-muted)" }}>
                  Pass rate
                </dt>
                <dd
                  className="font-mono-tech text-[20px] font-semibold"
                  style={{
                    color: activeRun.passed === activeRun.total ? "var(--ok)" : "var(--danger)",
                  }}
                >
                  {activeRun.pass_rate}%
                </dd>
              </div>
              <div>
                <dt className="text-[11px] font-medium" style={{ color: "var(--text-muted)" }}>
                  Scenarios
                </dt>
                <dd className="font-mono-tech text-[20px] font-semibold">
                  {activeRun.passed}/{activeRun.total}
                </dd>
              </div>
              <div>
                <dt className="text-[11px] font-medium" style={{ color: "var(--text-muted)" }}>
                  p50 TTFT
                </dt>
                <dd className="font-mono-tech text-[20px] font-semibold">
                  {activeRun.p50_ttft_ms !== null ? `${activeRun.p50_ttft_ms} ms` : "—"}
                </dd>
              </div>
              <div>
                <dt className="text-[11px] font-medium" style={{ color: "var(--text-muted)" }}>
                  p95 TTFT
                </dt>
                <dd className="font-mono-tech text-[20px] font-semibold">
                  {activeRun.p95_ttft_ms !== null ? `${activeRun.p95_ttft_ms} ms` : "—"}
                </dd>
              </div>
            </dl>
          </div>
        )}

        {runs.length > 1 && (
          <div
            role="group"
            aria-label="Evaluation run history"
            className="flex flex-wrap items-center gap-2"
          >
            <span className="text-[12px] font-medium" style={{ color: "var(--text-secondary)" }}>
              Run history:
            </span>
            {runs.slice(0, 6).map((run) => {
              const active = activeRun?.run_id === run.run_id;
              return (
                <button
                  key={run.run_id}
                  type="button"
                  aria-pressed={active}
                  data-active={active}
                  onClick={() => setSelectedRunId(run.run_id)}
                  className="font-mono-tech ops-transition ops-chip-btn rounded-[5px] px-2 py-1 text-[11px]"
                >
                  {run.run_id} ({run.passed}/{run.total})
                </button>
              );
            })}
          </div>
        )}

        {loadingScenarios && scenarios.length === 0 ? (
          <div className="space-y-2.5" aria-busy="true" aria-label="Loading evaluation scenarios">
            {[0, 1, 2, 3].map((idx) => (
              <div key={idx} className="ops-card h-16 animate-pulse" />
            ))}
          </div>
        ) : scenarios.length === 0 ? (
          <div className="ops-card p-6 text-[13px]" style={{ color: "var(--text-secondary)" }}>
            No golden evaluation scenarios loaded yet. Confirm backend availability and click{" "}
            <strong>Run Full Eval Suite</strong>.
          </div>
        ) : (
          <>
            <div className="space-y-2.5 md:hidden" aria-label="Evaluation scenarios mobile list">
              {scenarios.map((scenario) => {
                const result = activeRun?.results.find(
                  (r) => r.scenario_id === scenario.scenario_id,
                );
                const expanded = expandedId === scenario.scenario_id;
                const panelId = `eval-mob-panel-${scenario.scenario_id}`;
                return (
                  <div key={`mob-${scenario.scenario_id}`} className="ops-card ops-virtual-item p-3">
                    <button
                      type="button"
                      aria-expanded={expanded}
                      aria-controls={panelId}
                      onClick={() => setExpandedId(expanded ? null : scenario.scenario_id)}
                      className="flex min-h-[44px] w-full items-start justify-between gap-2 text-left"
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5 text-[13px] font-semibold">
                          {expanded ? (
                            <ChevronDown className="h-4 w-4 shrink-0" strokeWidth={1.6} aria-hidden="true" />
                          ) : (
                            <ChevronRight className="h-4 w-4 shrink-0" strokeWidth={1.6} aria-hidden="true" />
                          )}
                          <span className="truncate">{scenario.title}</span>
                        </div>
                        <p className="mt-0.5 text-[12px]" style={{ color: "var(--text-secondary)" }}>
                          {scenario.category} · &le; {scenario.max_ttft_ms} ms
                          {result ? ` · Max ${result.max_ttft_ms} ms` : ""}
                        </p>
                      </div>
                      <ResultBadge result={result} />
                    </button>
                    {expanded && (
                      <div
                        id={panelId}
                        className="mt-2.5 border-t pt-2.5"
                        style={{ borderColor: "var(--border-rule)" }}
                      >
                        <p className="mb-2 text-[12px]" style={{ color: "var(--text-secondary)" }}>
                          {scenario.description}
                        </p>
                        <ScenarioChecksList scenario={scenario} result={result} />
                      </div>
                    )}
                  </div>
                );
              })}
            </div>

            <div className="ops-card hidden overflow-x-auto md:block">
              <table className="w-full border-collapse text-left text-[13px]">
                <thead>
                  <tr
                    className="ops-rail border-b text-[11px] font-semibold"
                    style={{ color: "var(--text-secondary)" }}
                  >
                    <th scope="col" className="px-4 py-2.5">
                      Scenario
                    </th>
                    <th scope="col" className="px-4 py-2.5">
                      Category
                    </th>
                    <th scope="col" className="px-4 py-2.5">
                      Budget
                    </th>
                    <th scope="col" className="px-4 py-2.5">
                      Max TTFT
                    </th>
                    <th scope="col" className="px-4 py-2.5">
                      Result
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-rule)]">
                  {scenarios.map((scenario) => {
                    const result = activeRun?.results.find(
                      (r) => r.scenario_id === scenario.scenario_id,
                    );
                    const expanded = expandedId === scenario.scenario_id;
                    const panelId = `eval-panel-${scenario.scenario_id}`;
                    return (
                      <Fragment key={scenario.scenario_id}>
                        <tr className="ops-row-btn ops-transition">
                          <td className="px-4 py-3">
                            <button
                              type="button"
                              aria-expanded={expanded}
                              aria-controls={panelId}
                              onClick={() => setExpandedId(expanded ? null : scenario.scenario_id)}
                              className="ops-touch-target flex items-start gap-2 text-left"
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
                          <td
                            className="px-4 py-3 text-[12px] whitespace-nowrap"
                            style={{ color: "var(--text-secondary)" }}
                          >
                            {scenario.category}
                          </td>
                          <td className="font-mono-tech px-4 py-3 text-[12px] whitespace-nowrap">
                            &le; {scenario.max_ttft_ms} ms
                          </td>
                          <td className="font-mono-tech px-4 py-3 text-[12px] whitespace-nowrap">
                            {result ? `${result.max_ttft_ms} ms` : "—"}
                          </td>
                          <td className="px-4 py-3 whitespace-nowrap">
                            <ResultBadge result={result} />
                          </td>
                        </tr>
                        {expanded && (
                          <tr id={panelId} className="ops-canvas">
                            <td colSpan={5} className="px-10 py-3">
                              <ScenarioChecksList scenario={scenario} result={result} />
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
    </main>
  );
});
