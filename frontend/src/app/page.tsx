"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle, PhoneCall } from "lucide-react";
import { CallRoster } from "@/components/CallRoster";
import { CallSimulator } from "@/components/CallSimulator";
import { ContextInspector } from "@/components/ContextInspector";
import { EvalLab } from "@/components/EvalLab";
import { GuardrailStepper } from "@/components/GuardrailStepper";
import { HandoffDesk } from "@/components/HandoffDesk";
import { LatencyWaterfall } from "@/components/LatencyWaterfall";
import { TopBar, type ActiveTab } from "@/components/TopBar";
import { TranscriptStream } from "@/components/TranscriptStream";
import { api, useOpsStream } from "@/lib/api";
import type {
  CallDetail,
  CallSummary,
  EvalRunReport,
  EvalScenarioMeta,
  HandoffRecord,
  OpsEvent,
  SystemStatus,
} from "@/lib/types";

const TAB_ORDER: ActiveTab[] = ["ops", "handoffs", "simulator", "evals"];

export default function CommandCenterPage() {
  const [activeTab, setActiveTab] = useState<ActiveTab>("ops");
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [calls, setCalls] = useState<CallSummary[]>([]);
  const [statusFilter, setStatusFilter] = useState<"ALL" | "LIVE" | "HANDOFF" | "CLOSED">("ALL");
  const [selectedCallSid, setSelectedCallSid] = useState<string | null>(null);
  const [selectedDetail, setSelectedDetail] = useState<CallDetail | null>(null);
  const [handoffs, setHandoffs] = useState<HandoffRecord[]>([]);
  const [scenarios, setScenarios] = useState<EvalScenarioMeta[]>([]);
  const [evalRuns, setEvalRuns] = useState<EvalRunReport[]>([]);

  const [loadingCalls, setLoadingCalls] = useState(true);
  const [forcingHandoff, setForcingHandoff] = useState(false);
  const [busyHandoffId, setBusyHandoffId] = useState<string | null>(null);
  const [evalRunning, setEvalRunning] = useState(false);
  const [drainBusy, setDrainBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [announcement, setAnnouncement] = useState("");

  const refreshTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const dirtyCallSidsRef = useRef<Set<string>>(new Set());
  const detailRequestSeqRef = useRef(0);
  const selectedCallRef = useRef<string | null>(null);
  selectedCallRef.current = selectedCallSid;

  useEffect(() => {
    const current = document.documentElement.dataset.theme;
    if (current === "dark" || current === "light") {
      setTheme(current);
    }
  }, []);

  const handleToggleTheme = useCallback(() => {
    setTheme((prev) => {
      const next = prev === "light" ? "dark" : "light";
      document.documentElement.dataset.theme = next;
      try {
        localStorage.setItem("aegis-theme", next);
      } catch {
        // Storage may be blocked in restricted browser contexts.
      }
      return next;
    });
  }, []);

  useEffect(() => {
    const handleShortcut = (event: KeyboardEvent) => {
      if (!event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
      const target = event.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable)
      ) {
        return;
      }
      const match = /^Digit([1-4])$/.exec(event.code);
      if (!match) return;
      const idx = Number(match[1]) - 1;
      event.preventDefault();
      setActiveTab(TAB_ORDER[idx]);
    };
    window.addEventListener("keydown", handleShortcut);
    return () => window.removeEventListener("keydown", handleShortcut);
  }, []);

  useEffect(() => {
    api
      .listEvalScenarios()
      .then((res) => setScenarios(res.scenarios))
      .catch(() => {});
    return () => {
      if (refreshTimerRef.current) clearTimeout(refreshTimerRef.current);
    };
  }, []);

  const refreshAll = useCallback(async () => {
    try {
      const [sys, callRes, hoRes, runRes] = await Promise.all([
        api.getStatus(),
        api.listCalls(statusFilter),
        api.listHandoffs(),
        api.listEvalRuns(),
      ]);
      setStatus(sys);
      setCalls(callRes.calls);
      setHandoffs(hoRes.handoffs);
      setEvalRuns(runRes.runs);
      setError(null);
      if (!selectedCallRef.current && callRes.calls.length > 0) {
        setSelectedCallSid(callRes.calls[0].call_sid);
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? `Backend unreachable (${err.message}). Start uvicorn on port 8000.`
          : "Backend unreachable.",
      );
    } finally {
      setLoadingCalls(false);
    }
  }, [statusFilter]);

  const refreshCallDetail = useCallback(async (callSid: string | null) => {
    if (callSid && callSid !== selectedCallRef.current) {
      return;
    }
    const seq = ++detailRequestSeqRef.current;
    if (!callSid) {
      setSelectedDetail(null);
      return;
    }
    try {
      const detail = await api.getCallDetail(callSid);
      if (seq === detailRequestSeqRef.current && selectedCallRef.current === callSid) {
        setSelectedDetail(detail);
      }
    } catch {
      if (seq === detailRequestSeqRef.current && selectedCallRef.current === callSid) {
        setSelectedDetail(null);
      }
    }
  }, []);

  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  useEffect(() => {
    setSelectedDetail(null);
    void refreshCallDetail(selectedCallSid);
  }, [selectedCallSid, refreshCallDetail]);

  const handleOpsEvent = useCallback(
    (event: OpsEvent) => {
      const eventSid = String(event.payload.call_sid ?? "");
      if (eventSid) {
        dirtyCallSidsRef.current.add(eventSid);
      }
      if (refreshTimerRef.current) return;
      refreshTimerRef.current = setTimeout(() => {
        refreshTimerRef.current = null;
        const dirty = new Set(dirtyCallSidsRef.current);
        dirtyCallSidsRef.current.clear();
        void refreshAll();
        const activeSid = selectedCallRef.current;
        if (activeSid && dirty.has(activeSid)) {
          void refreshCallDetail(activeSid);
        }
      }, 250);
    },
    [refreshAll, refreshCallDetail],
  );

  const { connected: opsConnected } = useOpsStream(handleOpsEvent);
  const prevConnectedRef = useRef<boolean | null>(null);

  useEffect(() => {
    if (prevConnectedRef.current !== null && prevConnectedRef.current !== opsConnected) {
      setAnnouncement(
        opsConnected ? "Live telemetry feed connected." : "Telemetry feed disconnected; reconnecting.",
      );
    }
    prevConnectedRef.current = opsConnected;
  }, [opsConnected]);

  const handleForceHandoff = async (callSid: string) => {
    setForcingHandoff(true);
    try {
      await api.forceHandoff(callSid);
      setAnnouncement(`Warm handoff triggered for ${callSid}.`);
      await refreshAll();
      await refreshCallDetail(callSid);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to force handoff.");
    } finally {
      setForcingHandoff(false);
    }
  };

  const handleClaimHandoff = async (handoffId: string, supervisorName: string) => {
    setBusyHandoffId(handoffId);
    try {
      const claimed = await api.claimHandoff(handoffId, supervisorName);
      setHandoffs((prev) =>
        prev.map((item) => (item.handoff_id === handoffId ? { ...item, ...claimed } : item)),
      );
      setAnnouncement(`Handoff ${handoffId} claimed by ${supervisorName}.`);
      await refreshAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to claim handoff.");
    } finally {
      setBusyHandoffId(null);
    }
  };

  const handleResolveHandoff = async (handoffId: string) => {
    setBusyHandoffId(handoffId);
    try {
      await api.resolveHandoff(handoffId);
      setAnnouncement(`Handoff ${handoffId} resolved.`);
      await refreshAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to resolve handoff.");
    } finally {
      setBusyHandoffId(null);
    }
  };

  const handleRunEvalSuite = async () => {
    setEvalRunning(true);
    try {
      const report = await api.runEvalSuite();
      setAnnouncement(`Evaluation suite finished: ${report.passed} of ${report.total} passed.`);
      await refreshAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Evaluation run failed.");
    } finally {
      setEvalRunning(false);
    }
  };

  const handleToggleDrain = async () => {
    if (!status) return;
    setDrainBusy(true);
    try {
      const res = await api.setDrain(!status.draining);
      setStatus((prev) => (prev ? { ...prev, draining: res.draining } : prev));
      setAnnouncement(res.draining ? "Node entered drain mode." : "Node resumed accepting calls.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to toggle drain state.");
    } finally {
      setDrainBusy(false);
    }
  };

  const handleRefreshAll = useCallback(() => {
    void refreshAll();
  }, [refreshAll]);

  const handleOpenSimulator = useCallback(() => {
    setActiveTab("simulator");
  }, []);

  const handleSimulatorCallStarted = useCallback(
    (sid: string) => {
      setSelectedCallSid(sid);
      void refreshAll();
    },
    [refreshAll],
  );

  const queuedHandoffs = handoffs.filter((h) => h.status === "QUEUED").length;
  const visibleDetail =
    selectedDetail && selectedDetail.call_sid === selectedCallSid ? selectedDetail : null;

  return (
    <div className="min-h-dvh pb-20 md:pb-0" style={{ backgroundColor: "var(--bg-canvas)" }}>
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>

      <div aria-live="polite" aria-atomic="true" className="sr-only">
        {announcement}
      </div>

      <TopBar
        activeTab={activeTab}
        onTabChange={setActiveTab}
        status={status}
        opsConnected={opsConnected}
        queuedHandoffs={queuedHandoffs}
        theme={theme}
        onToggleTheme={handleToggleTheme}
        drainBusy={drainBusy}
        onToggleDrain={() => void handleToggleDrain()}
      />

      {error && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-2 text-[12px]"
          style={{
            backgroundColor: "var(--danger-tint)",
            borderColor: "var(--danger-border)",
            color: "var(--danger)",
          }}
        >
          <span className="inline-flex items-center gap-1.5 font-medium">
            <AlertTriangle className="h-4 w-4 shrink-0" strokeWidth={1.6} aria-hidden="true" />
            {error}
          </span>
          <button
            type="button"
            onClick={() => void refreshAll()}
            className="ops-transition ops-touch-target ops-btn-danger rounded-[5px] px-2.5 py-1 text-[11px] font-medium"
          >
            Retry
          </button>
        </div>
      )}

      {activeTab === "ops" && (
        <div className="flex flex-col lg:flex-row">
          <CallRoster
            calls={calls}
            selectedCallSid={selectedCallSid}
            statusFilter={statusFilter}
            loading={loadingCalls}
            budgetMs={status?.ttft_budget_ms ?? 500}
            warnMs={status?.ttft_warn_ms ?? 700}
            onFilterChange={setStatusFilter}
            onSelectCall={setSelectedCallSid}
            onRefresh={handleRefreshAll}
            onOpenSimulator={handleOpenSimulator}
          />

          <main id="main-content" tabIndex={-1} className="flex min-w-0 flex-1 flex-col xl:flex-row">
            {visibleDetail ? (
              <>
                <div className="flex min-w-0 flex-1 flex-col lg:h-[calc(100dvh-52px)] lg:overflow-y-auto">
                  <GuardrailStepper
                    call={visibleDetail}
                    forcingHandoff={forcingHandoff}
                    onForceHandoff={(sid) => void handleForceHandoff(sid)}
                  />
                  <div className="flex-1">
                    <TranscriptStream
                      turns={visibleDetail.turns}
                      budgetMs={status?.ttft_budget_ms ?? 500}
                      warnMs={status?.ttft_warn_ms ?? 700}
                    />
                  </div>
                  <LatencyWaterfall
                    turns={visibleDetail.turns}
                    budgetMs={status?.ttft_budget_ms ?? 500}
                    warnMs={status?.ttft_warn_ms ?? 700}
                  />
                </div>
                <ContextInspector call={visibleDetail} />
              </>
            ) : (
              <div className="flex flex-1 items-center justify-center p-6 sm:p-8">
                <div
                  className="max-w-md space-y-3 rounded-[8px] border p-6"
                  style={{
                    backgroundColor: "var(--bg-surface)",
                    borderColor: "var(--border-rule)",
                  }}
                >
                  <PhoneCall
                    className="h-5 w-5"
                    strokeWidth={1.5}
                    style={{ color: "var(--accent-text)" }}
                    aria-hidden="true"
                  />
                  <h1 className="text-[16px] font-semibold tracking-tight">
                    Ready for Live Voice Telemetry
                  </h1>
                  <p className="text-[13px] leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                    Select a call from the roster, or launch a live ConversationRelay session in the
                    Call Simulator to watch deterministic guardrails, barge-in cuts, spoken fillers,
                    and TTFT waterfalls stream in real time.
                  </p>
                  <div className="flex flex-wrap gap-2 pt-1">
                    <button
                      type="button"
                      onClick={() => setActiveTab("simulator")}
                      className="ops-transition ops-touch-target ops-btn-primary rounded-[6px] px-3 py-1.5 text-[13px] font-medium"
                    >
                      Open Call Simulator
                    </button>
                    <button
                      type="button"
                      onClick={() => setActiveTab("evals")}
                      className="ops-transition ops-touch-target ops-btn-secondary rounded-[6px] px-3 py-1.5 text-[13px] font-medium"
                    >
                      Run Golden Evals
                    </button>
                  </div>
                </div>
              </div>
            )}
          </main>
        </div>
      )}

      {activeTab === "handoffs" && (
        <HandoffDesk
          handoffs={handoffs}
          busyId={busyHandoffId}
          onClaim={(id, name) => void handleClaimHandoff(id, name)}
          onResolve={(id) => void handleResolveHandoff(id)}
        />
      )}

      <main
        id={activeTab === "simulator" ? "main-content" : undefined}
        tabIndex={activeTab === "simulator" ? -1 : undefined}
        hidden={activeTab !== "simulator"}
      >
        <CallSimulator onCallStarted={handleSimulatorCallStarted} />
      </main>

      {activeTab === "evals" && (
        <EvalLab
          scenarios={scenarios}
          runs={evalRuns}
          running={evalRunning}
          onRunSuite={() => void handleRunEvalSuite()}
        />
      )}
    </div>
  );
}
