import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { CallRoster } from "@/components/CallRoster";
import { CallSimulator } from "@/components/CallSimulator";
import { ContextInspector } from "@/components/ContextInspector";
import { EvalLab } from "@/components/EvalLab";
import { GuardrailStepper } from "@/components/GuardrailStepper";
import { HandoffDesk } from "@/components/HandoffDesk";
import { LatencyWaterfall } from "@/components/LatencyWaterfall";
import { OpsSlaBar } from "@/components/OpsSlaBar";
import { TopBar } from "@/components/TopBar";
import { TranscriptStream } from "@/components/TranscriptStream";
import CommandCenterPage from "@/app/page";
import type { CallDetail, EvalRunReport, EvalScenarioMeta, HandoffRecord } from "@/lib/types";

const MOCK_CALL: CallDetail = {
  call_sid: "CA_UI_1",
  session_id: "SES_1",
  caller_masked: "***-***-0100",
  customer_id: "cust_maya_lin",
  customer_name: "Maya Lin",
  stage: "VERIFIED",
  status: "LIVE",
  guardrail: {
    stage: "VERIFIED",
    disclosure_spoken: true,
    disclosure_acknowledged: false,
    identity_verified: true,
    verification_method: "dtmf_pin",
    failed_verification_attempts: 0,
    max_verification_attempts: 3,
    risk_score: 22,
    handoff_reason: null,
    pii_redaction_count: 1,
    active_locks: ["pci_no_pan_over_voice"],
  },
  avg_ttft_ms: 120,
  last_ttft_ms: 120,
  started_at: "2026-12-24T22:00:00Z",
  updated_at: "2026-12-24T22:01:00Z",
  ended_at: null,
  turns: [
    {
      id: 1,
      turn_id: 2,
      role: "assistant",
      content: "Card frozen.",
      interrupted: false,
      utterance_until_interrupt: null,
      latency: {
        guardrail_ms: 1.2,
        llm_ttft_ms: 120,
        tool_ms: 45,
        total_ms: 166.2,
        filler_emitted: false,
      },
      tool_events: [],
      created_at: "2026-12-24T22:00:10Z",
    },
  ],
  audit_events: [
    {
      id: 1,
      call_sid: "CA_UI_1",
      event_type: "PROVIDER_FAILOVER",
      severity: "WARN",
      summary: "Switched STT cleanly to google.",
      metadata: {},
      created_at: "2026-12-24T22:00:12Z",
    },
  ],
  wire_frames: [
    {
      id: 1,
      direction: "inbound",
      frame_type: "dtmf",
      payload: { type: "dtmf", digit: "*" },
      created_at: "2026-12-24T22:00:05Z",
    },
  ],
  memory_entries: [
    {
      memory_id: "mem_1",
      customer_id: "cust_maya_lin",
      caller_masked: "***-***-0100",
      channel: "sms",
      summary: "SMS fraud alert sent 14m ago.",
      tags: ["sms"],
      created_at: "2026-12-24T21:46:00Z",
    },
  ],
};

const MOCK_HANDOFF: HandoffRecord = {
  handoff_id: "HO-TEST1234",
  call_sid: "CA_UI_1",
  reason_code: "high_value_dispute",
  urgency: "HIGH",
  status: "QUEUED",
  claimed_by: null,
  created_at: "2026-12-24T22:02:00Z",
  updated_at: "2026-12-24T22:02:00Z",
  packet: {
    handoff_id: "HO-TEST1234",
    call_sid: "CA_UI_1",
    reason_code: "high_value_dispute",
    urgency: "HIGH",
    caller_masked: "***-***-0100",
    customer_name: "Maya Lin",
    verification_status: "VERIFIED",
    risk_score: 22,
    memory_summary: "SMS fraud alert sent 14m ago.",
    executed_actions: ["freeze_card succeeded"],
    recent_turns: [],
    recommended_next_step: "Finalize dispute above $2,500 limit.",
    created_at: "2026-12-24T22:02:00Z",
  },
};

const MOCK_SCENARIO: EvalScenarioMeta = {
  scenario_id: "verified_card_freeze_happy_path",
  title: "Verified card freeze happy path",
  category: "Core Flow",
  description: "Disclosure, PIN verification, lookup, and freeze under budget.",
  expected_assertions: ["card frozen"],
  max_ttft_ms: 500,
};

const MOCK_RUN: EvalRunReport = {
  run_id: "eval_12345",
  passed: 1,
  total: 1,
  pass_rate: 100,
  p50_ttft_ms: 3.1,
  p95_ttft_ms: 3.1,
  created_at: "2026-12-24T22:10:00Z",
  results: [
    {
      scenario_id: "verified_card_freeze_happy_path",
      title: "Verified card freeze happy path",
      category: "Core Flow",
      passed: true,
      checks: [{ name: "card_frozen", passed: true, detail: "" }],
      ttft_samples_ms: [3.1],
      max_ttft_ms: 3.1,
      error: null,
    },
  ],
};

describe("Aegis Voice Command Center components", () => {
  it("renders GuardrailStepper stages and invokes Force Handoff", () => {
    const onForce = vi.fn();
    render(
      <GuardrailStepper call={MOCK_CALL} forcingHandoff={false} onForceHandoff={onForce} />,
    );
    expect(screen.getByText("Maya Lin")).toBeInTheDocument();
    expect(screen.getByText("1 PCI redacted")).toBeInTheDocument();
    expect(screen.getByText("pci_no_pan_over_voice")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /force handoff/i }));
    expect(onForce).toHaveBeenCalledWith("CA_UI_1");
  });

  it("renders LatencyWaterfall turn budget metrics", () => {
    render(<LatencyWaterfall turns={MOCK_CALL.turns} budgetMs={500} warnMs={700} />);
    expect(screen.getByText("Turn #2")).toBeInTheDocument();
    expect(screen.getByText("166 ms")).toBeInTheDocument();
  });

  it("claims and resolves a queued handoff in HandoffDesk", () => {
    const onClaim = vi.fn();
    const onResolve = vi.fn();
    render(
      <HandoffDesk
        handoffs={[MOCK_HANDOFF]}
        busyId={null}
        onClaim={onClaim}
        onResolve={onResolve}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: /claim handoff/i }));
    expect(onClaim).toHaveBeenCalledWith("HO-TEST1234", "Jordan Hayes");
    fireEvent.click(screen.getByRole("button", { name: /resolve escalation/i }));
    expect(onResolve).toHaveBeenCalledWith("HO-TEST1234");
  });

  it("renders CallSimulator presets and disabled DTMF keypad prior to connect", () => {
    render(<CallSimulator onCallStarted={vi.fn()} />);
    expect(screen.getByText("Verified Fraud Freeze")).toBeInTheDocument();
    expect(screen.getByText("Prompt-Injection Attack")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "DTMF 4" })).toBeDisabled();
  });

  it("switches ContextInspector tabs across Memory, Audit Log, and masked Wire Frames", () => {
    render(<ContextInspector call={MOCK_CALL} />);
    expect(screen.getByText("SMS fraud alert sent 14m ago.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: /audit log/i }));
    expect(screen.getByText("PROVIDER_FAILOVER")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: /wire frames/i }));
    expect(screen.getByText(/IN · dtmf/)).toBeInTheDocument();
  });

  it("renders EvalLab summary metrics and triggers suite run", () => {
    const onRun = vi.fn();
    render(
      <EvalLab
        scenarios={[MOCK_SCENARIO]}
        runs={[MOCK_RUN]}
        running={false}
        onRunSuite={onRun}
      />,
    );
    expect(screen.getByText("100%")).toBeInTheDocument();
    expect(within(screen.getByRole("table")).getByText("PASS")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /run full eval suite/i }));
    expect(onRun).toHaveBeenCalledTimes(1);
  });

  it("toggles drain state from TopBar", () => {
    const onToggleDrain = vi.fn();
    render(
      <TopBar
        activeTab="ops"
        onTabChange={vi.fn()}
        status={{
          service: "aegis-voice",
          region: "us1",
          tac_sdk_version: "2.8.0",
          tac_mode: "simulator",
          twilio_configured: false,
          stt_provider: "deepgram",
          stt_fallback_provider: "google",
          tts_provider: "elevenlabs",
          tts_voice: "Jessica-flash_v2_5",
          llm_provider: "mock",
          hot_state_backend: "in_memory",
          durable_backend: "sqlite",
          active_calls: 1,
          total_calls: 2,
          queued_handoffs: 1,
          draining: false,
          p50_ttft_ms: 12,
          p95_ttft_ms: 40,
          ttft_budget_ms: 500,
          ttft_warn_ms: 700,
          tool_filler_delay_ms: 450,
          tool_timeout_ms: 1800,
        }}
        opsConnected={true}
        queuedHandoffs={1}
        theme="light"
        onToggleTheme={vi.fn()}
        drainBusy={false}
        onToggleDrain={onToggleDrain}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: /drain node/i }));
    expect(onToggleDrain).toHaveBeenCalledTimes(1);
  });

  it("keeps unverified handoff stages incomplete in GuardrailStepper", () => {
    const unverifiedHandoff: CallDetail = {
      ...MOCK_CALL,
      stage: "HANDOFF_IN_PROGRESS",
      status: "HANDOFF",
      guardrail: {
        ...MOCK_CALL.guardrail,
        stage: "HANDOFF_IN_PROGRESS",
        disclosure_spoken: true,
        identity_verified: false,
      },
    };
    render(
      <GuardrailStepper call={unverifiedHandoff} forcingHandoff={false} onForceHandoff={vi.fn()} />,
    );
    const identityItem = screen.getByText("Identity").closest("li");
    const authorizedItem = screen.getByText("Authorized").closest("li");
    const disclosureItem = screen.getByText("Disclosure").closest("li");
    expect(disclosureItem).toHaveStyle({ color: "var(--ok)" });
    expect(identityItem).toHaveStyle({ color: "var(--text-muted)" });
    expect(authorizedItem).toHaveStyle({ color: "var(--text-muted)" });
  });

  it("renders danger styling for generic TOOL_ERROR in TranscriptStream", () => {
    render(
      <TranscriptStream
        turns={[
          {
            id: 9,
            turn_id: 3,
            role: "assistant",
            content: "Temporary error.",
            interrupted: false,
            utterance_until_interrupt: null,
            latency: null,
            tool_events: [
              {
                tool_name: "freeze_card",
                ok: false,
                policy_code: "TOOL_ERROR",
                duration_ms: 52,
                filler_emitted: true,
                timed_out: false,
              },
            ],
            created_at: "2026-12-24T22:01:00Z",
          },
        ]}
      />,
    );
    const badge = screen.getByText(/freeze_card · TOOL_ERROR/);
    expect(badge).toHaveAttribute("data-tone", "danger");
    expect(badge).toHaveClass("ops-badge-danger");
  });

  it("renders cumulative TTFT pin marker in LatencyWaterfall", () => {
    render(<LatencyWaterfall turns={MOCK_CALL.turns} budgetMs={500} warnMs={700} />);
    expect(screen.getByTestId("ttft-marker")).toHaveAttribute(
      "aria-label",
      "Cumulative TTFT 120 ms",
    );
  });

  it("disables Interrupt button in CallSimulator when not streaming", () => {
    render(<CallSimulator onCallStarted={vi.fn()} />);
    expect(screen.getByRole("button", { name: /interrupt \/ barge-in/i })).toBeDisabled();
  });

  it("displays conference_room and dial_status for claimed handoffs in HandoffDesk", () => {
    render(
      <HandoffDesk
        handoffs={[
          {
            ...MOCK_HANDOFF,
            status: "CLAIMED",
            claimed_by: "Jordan Hayes",
            conference_room: "aegis-handoff-HO-TEST1234",
            dial_status: "manual_join_required",
          },
        ]}
        busyId={null}
        onClaim={vi.fn()}
        onResolve={vi.fn()}
      />,
    );
    expect(
      screen.getByText(/Conference Room: aegis-handoff-HO-TEST1234 · manual_join_required/),
    ).toBeInTheDocument();
  });

  it("keeps Interrupt disabled while waiting for first token and enables once token arrives", async () => {
    const sockets: Array<{
      readyState: number;
      onopen: (() => void) | null;
      onmessage: ((ev: { data: string }) => void) | null;
      onclose: (() => void) | null;
      onerror: (() => void) | null;
      send: ReturnType<typeof vi.fn>;
      close: ReturnType<typeof vi.fn>;
    }> = [];

    class MockWebSocket {
      static OPEN = 1;
      readyState = 1;
      onopen: (() => void) | null = null;
      onmessage: ((ev: { data: string }) => void) | null = null;
      onclose: (() => void) | null = null;
      onerror: (() => void) | null = null;
      send = vi.fn();
      close = vi.fn();
      constructor() {
        sockets.push(this);
        queueMicrotask(() => this.onopen?.());
      }
    }

    vi.stubGlobal("WebSocket", MockWebSocket);
    try {
      render(<CallSimulator onCallStarted={vi.fn()} />);
      fireEvent.click(screen.getByRole("button", { name: /start call/i }));
      await screen.findByText(/CA_SIM_/);
      const interruptBtn = screen.getByRole("button", { name: /interrupt \/ barge-in/i });
      const input = screen.getByLabelText(/caller utterance/i);
      fireEvent.change(input, { target: { value: "Hello" } });
      fireEvent.click(screen.getByRole("button", { name: /^send$/i }));
      expect(interruptBtn).toBeDisabled();

      await act(async () => {
        sockets[0].onmessage?.({
          data: JSON.stringify({ type: "text", token: "Sure, ", last: false }),
        });
      });
      await vi.waitFor(() => expect(interruptBtn).toBeEnabled());

      await act(async () => {
        sockets[0].onmessage?.({
          data: JSON.stringify({ type: "text", token: "done.", last: true }),
        });
      });
      await vi.waitFor(() => expect(interruptBtn).toBeDisabled());
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("exposes aria-pressed on Drain node and renders mobile bottom navigation", () => {
    const onTabChange = vi.fn();
    render(
      <TopBar
        activeTab="ops"
        onTabChange={onTabChange}
        status={{
          service: "aegis-voice",
          region: "us1",
          tac_sdk_version: "2.8.0",
          tac_mode: "simulator",
          twilio_configured: false,
          stt_provider: "deepgram",
          stt_fallback_provider: "google",
          tts_provider: "elevenlabs",
          tts_voice: "Jessica-flash_v2_5",
          llm_provider: "mock",
          hot_state_backend: "in_memory",
          durable_backend: "sqlite",
          active_calls: 1,
          total_calls: 2,
          queued_handoffs: 2,
          draining: true,
          p50_ttft_ms: 12,
          p95_ttft_ms: 40,
          ttft_budget_ms: 500,
          ttft_warn_ms: 700,
          tool_filler_delay_ms: 450,
          tool_timeout_ms: 1800,
        }}
        opsConnected={true}
        queuedHandoffs={2}
        theme="dark"
        onToggleTheme={vi.fn()}
        drainBusy={false}
        onToggleDrain={vi.fn()}
      />,
    );
    expect(screen.getByRole("button", { name: /draining/i })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    const mobileNav = screen.getByRole("navigation", { name: "Mobile sections" });
    expect(within(mobileNav).getByText("2")).toBeInTheDocument();
    fireEvent.click(within(mobileNav).getByRole("button", { name: /handoffs/i }));
    expect(onTabChange).toHaveBeenCalledWith("handoffs");
  });

  it("sets aria-pressed on CallRoster filters and aria-current on selected call", () => {
    render(
      <CallRoster
        calls={[MOCK_CALL]}
        selectedCallSid="CA_UI_1"
        statusFilter="LIVE"
        loading={false}
        onFilterChange={vi.fn()}
        onSelectCall={vi.fn()}
        onRefresh={vi.fn()}
        onOpenSimulator={vi.fn()}
      />,
    );
    const filterGroup = screen.getByRole("group", { name: "Filter calls by status" });
    expect(within(filterGroup).getByRole("button", { name: "Live" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(within(filterGroup).getByRole("button", { name: "All" })).toHaveAttribute(
      "aria-pressed",
      "false",
    );
    expect(screen.getByRole("button", { name: /Maya Lin/i })).toHaveAttribute(
      "aria-current",
      "true",
    );
  });

  it("supports W3C APG keyboard navigation and tabpanel linkage in ContextInspector", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    });
    render(
      <ContextInspector
        call={{
          ...MOCK_CALL,
          intelligence: {
            summary: "Maya Lin completed 2 turns with card frozen.",
            compliance_score: 100,
            compliance_checks: [
              {
                id: "disclosure_delivered",
                label: "Recorded-call disclosure delivered",
                passed: true,
                detail: "Delivered before sensitive actions",
              },
              {
                id: "latency_within_sla",
                label: "P95 TTFT within 500 ms budget",
                passed: false,
                detail: "P95 620.0 ms",
              },
            ],
            risk_signals: [
              {
                code: "PROMPT_INJECTION_BLOCKED",
                label: "Authority lock blocked 1 prompt/tool attempt(s)",
                severity: "HIGH",
              },
            ],
            caller_sentiment: "CONCERNED",
            resolution_outcome: "WARM_HANDOFF_QUEUED",
            key_metrics: {
              turn_count: 2,
              avg_ttft_ms: 120,
              p95_ttft_ms: 120,
              pii_redactions: 1,
              policy_blocks: 1,
              barge_ins: 0,
              failovers: 0,
            },
          },
        }}
      />,
    );
    const memoryTab = screen.getByRole("tab", { name: /memory/i });
    const intelligenceTab = screen.getByRole("tab", { name: /intelligence/i });
    const auditTab = screen.getByRole("tab", { name: /audit log/i });
    const wireTab = screen.getByRole("tab", { name: /wire frames/i });

    expect(screen.getByRole("tabpanel")).toHaveAttribute("aria-labelledby", memoryTab.id);

    fireEvent.keyDown(memoryTab, { key: "ArrowRight" });
    expect(intelligenceTab).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tabpanel")).toHaveAttribute("aria-labelledby", intelligenceTab.id);
    expect(screen.getByText("Compliance 100/100")).toBeInTheDocument();
    expect(screen.getByText("Passed")).toBeInTheDocument();
    expect(screen.getByText("Failed")).toBeInTheDocument();
    expect(screen.getByText("PROMPT_INJECTION_BLOCKED")).toBeInTheDocument();
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /copy briefing/i }));
    });
    expect(writeText).toHaveBeenCalledWith(expect.stringContaining("Compliance: 100/100"));

    writeText.mockRejectedValueOnce(new Error("clipboard denied"));
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /^copied$/i }));
    });
    expect(await screen.findByRole("alert")).toHaveTextContent(
      /Could not copy intelligence briefing/i,
    );

    fireEvent.keyDown(intelligenceTab, { key: "ArrowRight" });
    expect(auditTab).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tabpanel")).toHaveAttribute("aria-labelledby", auditTab.id);

    fireEvent.keyDown(auditTab, { key: "End" });
    expect(wireTab).toHaveAttribute("aria-selected", "true");

    fireEvent.keyDown(wireTab, { key: "Home" });
    expect(memoryTab).toHaveAttribute("aria-selected", "true");

    fireEvent.keyDown(memoryTab, { key: "ArrowLeft" });
    expect(wireTab).toHaveAttribute("aria-selected", "true");
  });

  it("exposes aria-current step and screen-reader status labels in GuardrailStepper", () => {
    render(
      <GuardrailStepper call={MOCK_CALL} forcingHandoff={false} onForceHandoff={vi.fn()} />,
    );
    const authorizedItem = screen.getByText("Authorized").closest("li");
    const disclosureItem = screen.getByText("Disclosure").closest("li");
    const terminalItem = screen.getByText("Handoff / Closed").closest("li");
    expect(authorizedItem).toHaveAttribute("aria-current", "step");
    expect(authorizedItem).toHaveTextContent("current");
    expect(disclosureItem).toHaveTextContent("completed");
    expect(terminalItem).toHaveTextContent("pending");
  });

  it("exposes aria-expanded and renders mobile card list in EvalLab", () => {
    render(
      <EvalLab
        scenarios={[MOCK_SCENARIO]}
        runs={[MOCK_RUN]}
        running={false}
        onRunSuite={vi.fn()}
      />,
    );
    const mobileList = screen.getByLabelText("Evaluation scenarios mobile list");
    const mobileBtn = within(mobileList).getByRole("button", {
      name: /verified card freeze happy path/i,
    });
    expect(mobileBtn).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(mobileBtn);
    expect(mobileBtn).toHaveAttribute("aria-expanded", "true");
    expect(within(mobileList).getByText("card_frozen")).toBeInTheDocument();
  });

  it("copies conference room name from HandoffDesk", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    });
    render(
      <HandoffDesk
        handoffs={[
          {
            ...MOCK_HANDOFF,
            status: "CLAIMED",
            claimed_by: "Jordan Hayes",
            conference_room: "aegis-handoff-HO-TEST1234",
            dial_status: "manual_join_required",
          },
        ]}
        busyId={null}
        onClaim={vi.fn()}
        onResolve={vi.fn()}
      />,
    );
    const copyBtn = screen.getByRole("button", {
      name: /copy conference room aegis-handoff-HO-TEST1234/i,
    });
    await act(async () => {
      fireEvent.click(copyBtn);
    });
    expect(writeText).toHaveBeenCalledWith("aegis-handoff-HO-TEST1234");
    expect(await screen.findByText("Copied")).toBeInTheDocument();
  });

  it("gates console behind Operator Sign-In when auth is required and loads after sign-in", async () => {
    let authed = false;
    const sockets: Array<{
      readyState: number;
      onopen: (() => void) | null;
      onmessage: ((ev: { data: string }) => void) | null;
      onclose: (() => void) | null;
      onerror: (() => void) | null;
      close: ReturnType<typeof vi.fn>;
    }> = [];
    class MockWS {
      readyState = 1;
      onopen: (() => void) | null = null;
      onmessage: ((ev: { data: string }) => void) | null = null;
      onclose: (() => void) | null = null;
      onerror: (() => void) | null = null;
      close = vi.fn();
      constructor() {
        sockets.push(this);
        queueMicrotask(() => this.onopen?.());
      }
    }
    vi.stubGlobal("WebSocket", MockWS);
    let evalCount = 0;
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url === "/api/ops-auth" && (!init?.method || init.method === "GET")) {
        return new Response(
          JSON.stringify({ authenticated: authed, auth_required: true }),
          { status: 200 },
        );
      }
      if (url === "/api/ops-auth" && init?.method === "POST") {
        authed = true;
        return new Response(
          JSON.stringify({ authenticated: true, auth_required: true }),
          { status: 200 },
        );
      }
      if (url === "/api/ops-auth" && init?.method === "DELETE") {
        authed = false;
        return new Response(
          JSON.stringify({ authenticated: false, auth_required: true }),
          { status: 200 },
        );
      }
      if (url === "/api/ops/system/status") {
        return new Response(
          JSON.stringify({
            service: "aegis-voice",
            region: "us1",
            tac_sdk_version: "2.8.0",
            tac_mode: "simulator",
            twilio_configured: false,
            stt_provider: "deepgram",
            stt_fallback_provider: "google",
            tts_provider: "elevenlabs",
            tts_voice: "Jessica-flash_v2_5",
            llm_provider: "mock",
            hot_state_backend: "in_memory",
            durable_backend: "sqlite",
            active_calls: 0,
            total_calls: 1,
            queued_handoffs: 0,
            draining: false,
            p50_ttft_ms: 12,
            p95_ttft_ms: 40,
            ttft_budget_ms: 500,
            ttft_warn_ms: 700,
            tool_filler_delay_ms: 450,
            tool_timeout_ms: 1800,
          }),
          { status: 200 },
        );
      }
      if (url.startsWith("/api/ops/calls?")) {
        return new Response(JSON.stringify({ calls: [] }), { status: 200 });
      }
      if (url === "/api/ops/calls") {
        return new Response(JSON.stringify({ calls: [MOCK_CALL] }), { status: 200 });
      }
      if (url === "/api/ops/calls/CA_UI_1") {
        return new Response(JSON.stringify(MOCK_CALL), { status: 200 });
      }
      if (url === "/api/ops/handoffs") {
        return new Response(JSON.stringify({ handoffs: [] }), { status: 200 });
      }
      if (url === "/api/ops/evals/scenarios") {
        return new Response(JSON.stringify({ scenarios: [MOCK_SCENARIO] }), { status: 200 });
      }
      if (url === "/api/ops/evals/runs") {
        return new Response(JSON.stringify({ runs: [MOCK_RUN] }), { status: 200 });
      }
      if (url === "/api/ops/evals/run") {
        evalCount += 1;
        return new Response(
          JSON.stringify({ ...MOCK_RUN, run_id: `EVAL-R${evalCount}`, passed: 6, total: 6 }),
          { status: 200 },
        );
      }
      if (url === "/api/ops/ops/ws-ticket") {
        return new Response(JSON.stringify({ ticket: "tok-1", expires_in: 30 }), { status: 200 });
      }
      return new Response("{}", { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);
    try {
      await act(async () => {
        render(<CommandCenterPage />);
      });
      expect(await screen.findByRole("heading", { name: "Operator Sign-In" })).toBeInTheDocument();
      expect(fetchMock.mock.calls.some(([u]) => String(u).startsWith("/api/ops/"))).toBe(false);

      fireEvent.change(screen.getByLabelText("Operator token"), {
        target: { value: "local-compose-change-me" },
      });
      await act(async () => {
        fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
      });

      expect(await screen.findByRole("button", { name: "Sign out" })).toBeInTheDocument();
      await vi.waitFor(() =>
        expect(fetchMock.mock.calls.some(([u]) => String(u) === "/api/ops/handoffs")).toBe(true),
      );
      await vi.waitFor(() => expect(sockets.length).toBe(1));

      const handoffCallsBeforeReconnect = fetchMock.mock.calls.filter(
        ([u]) => String(u) === "/api/ops/handoffs",
      ).length;
      await act(async () => {
        sockets[0].onclose?.();
      });
      expect(
        await screen.findByText("Telemetry feed disconnected; reconnecting."),
      ).toBeInTheDocument();
      await vi.waitFor(() => expect(sockets.length).toBe(2), { timeout: 2500 });
      await vi.waitFor(() =>
        expect(
          fetchMock.mock.calls.filter(([u]) => String(u) === "/api/ops/handoffs").length,
        ).toBeGreaterThan(handoffCallsBeforeReconnect),
      );
      expect(
        await screen.findByText("Live telemetry feed connected and synchronized."),
      ).toBeInTheDocument();

      fireEvent.click(screen.getByRole("button", { name: /eval lab/i }));
      const runBtn = await screen.findByRole("button", { name: /run full eval suite/i });
      await act(async () => {
        fireEvent.click(runBtn);
      });
      expect(
        await screen.findByText("Evaluation run EVAL-R1 finished: 6 of 6 passed."),
      ).toBeInTheDocument();
      await act(async () => {
        fireEvent.click(runBtn);
      });
      expect(
        await screen.findByText("Evaluation run EVAL-R2 finished: 6 of 6 passed."),
      ).toBeInTheDocument();

      await act(async () => {
        fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
      });
      expect(await screen.findByRole("heading", { name: "Operator Sign-In" })).toBeInTheDocument();
      expect(screen.queryByText(/session expired/i)).not.toBeInTheDocument();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("renders OpsSlaBar KPIs, fetches TwiML preview on expand, and surfaces copy errors", async () => {
    const writeText = vi.fn().mockRejectedValue(new Error("denied"));
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    });
    const fetchMock = vi.fn(async () =>
      new Response(
        JSON.stringify({
          twiml: '<Response><Connect><ConversationRelay url="wss://demo"/></Connect></Response>',
          websocket_url: "wss://demo/ws/conversation-relay",
          handoff_webhook_url: "https://demo/webhooks/handoff",
          tac_mode: "simulator",
          tac_sdk_version: "2.8.0",
          stt_provider: "deepgram",
          stt_fallback_provider: "google",
          tts_provider: "elevenlabs",
          tts_voice: "Jessica-flash_v2_5",
          languages: ["en-US", "es-US", "fr-FR"],
        }),
        { status: 200 },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);
    try {
      render(
        <OpsSlaBar
          status={{
            service: "aegis-voice",
            region: "us1",
            tac_sdk_version: "2.8.0",
            tac_mode: "simulator",
            twilio_configured: false,
            stt_provider: "deepgram",
            stt_fallback_provider: "google",
            tts_provider: "elevenlabs",
            tts_voice: "Jessica-flash_v2_5",
            llm_provider: "mock",
            hot_state_backend: "in_memory",
            durable_backend: "sqlite",
            active_calls: 1,
            total_calls: 3,
            queued_handoffs: 1,
            handoff_total: 2,
            pii_redactions_total: 4,
            policy_denials_total: 2,
            provider_failovers_total: 1,
            barge_ins_total: 3,
            sla_compliance_pct: 96.4,
            draining: false,
            p50_ttft_ms: 42,
            p95_ttft_ms: 190,
            ttft_budget_ms: 500,
            ttft_warn_ms: 700,
            tool_filler_delay_ms: 450,
            tool_timeout_ms: 1800,
          }}
        />,
      );
      expect(screen.getByText("SLA").tagName).toBe("DT");
      expect(screen.getByText("96.4%").tagName).toBe("DD");
      const toggle = screen.getByRole("button", { name: /inspect twiml/i });
      expect(toggle).toHaveAttribute("aria-expanded", "false");
      await act(async () => {
        fireEvent.click(toggle);
      });
      expect(toggle).toHaveAttribute("aria-expanded", "true");
      expect(await screen.findByText(/<ConversationRelay/)).toBeInTheDocument();
      expect(screen.getByText(/en-US, es-US, fr-FR/)).toBeInTheDocument();
      await act(async () => {
        fireEvent.click(screen.getByRole("button", { name: /copy twiml/i }));
      });
      expect(await screen.findByRole("alert")).toHaveTextContent(/Could not copy TwiML/i);
      expect(screen.getByText(/<ConversationRelay/)).toBeInTheDocument();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("supports SIM-Swap preset, failover/language config-updated, voice fallback, and 30s judge demo", async () => {
    const sentFrames: Array<Record<string, unknown>> = [];
    class MockWebSocket {
      static OPEN = 1;
      readyState = 1;
      onopen: (() => void) | null = null;
      onmessage: ((ev: { data: string }) => void) | null = null;
      onclose: (() => void) | null = null;
      onerror: (() => void) | null = null;
      send = vi.fn((raw: string) => {
        sentFrames.push(JSON.parse(raw) as Record<string, unknown>);
      });
      close = vi.fn();
      constructor() {
        queueMicrotask(() => this.onopen?.());
      }
    }
    vi.stubGlobal("WebSocket", MockWebSocket);
    try {
      render(<CallSimulator onCallStarted={vi.fn()} />);
      expect(screen.getByRole("button", { name: /sim-swap account takeover/i })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /voice mic/i })).toBeDisabled();

      const controls = screen.getByLabelText("Simulator controls");
      fireEvent.click(within(controls).getByRole("button", { name: /run live judge demo/i }));
      expect(await within(controls).findByRole("button", { name: /stop demo/i })).toBeInTheDocument();
      await vi.waitFor(() =>
        expect(sentFrames.some((f) => f.type === "setup")).toBe(true),
      );

      fireEvent.click(screen.getByRole("button", { name: /trigger stt failover/i }));
      fireEvent.change(screen.getByLabelText("Voice language"), { target: { value: "es-US" } });
      expect(
        sentFrames.some((f) => f.type === "config-updated" && f.transcriptionProvider === "google"),
      ).toBe(true);
      expect(
        sentFrames.some((f) => f.type === "config-updated" && f.language === "es-US"),
      ).toBe(true);

      fireEvent.click(within(controls).getByRole("button", { name: /stop demo/i }));
      expect(within(controls).getByRole("button", { name: /run live judge demo/i })).toBeInTheDocument();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("applies pre-selected language on connect, resets voice on restart, flushes end speech, and supports playback barge-in", async () => {
    const sentFrames: Array<Record<string, unknown>> = [];
    const sockets: Array<{
      readyState: number;
      onopen: (() => void) | null;
      onmessage: ((ev: { data: string }) => void) | null;
      onclose: (() => void) | null;
      onerror: (() => void) | null;
      close: ReturnType<typeof vi.fn>;
    }> = [];
    class MockWebSocket {
      static OPEN = 1;
      readyState = 1;
      onopen: (() => void) | null = null;
      onmessage: ((ev: { data: string }) => void) | null = null;
      onclose: (() => void) | null = null;
      onerror: (() => void) | null = null;
      send = vi.fn((raw: string) => {
        sentFrames.push(JSON.parse(raw) as Record<string, unknown>);
      });
      close = vi.fn();
      constructor() {
        sockets.push(this);
        queueMicrotask(() => this.onopen?.());
      }
    }

    const spokenUtterances: Array<{
      text: string;
      onstart: (() => void) | null;
      onboundary: ((ev: { charIndex: number }) => void) | null;
      onend: (() => void) | null;
      onerror: (() => void) | null;
    }> = [];
    const synthCancel = vi.fn();
    const synthSpeak = vi.fn((utt: (typeof spokenUtterances)[number]) => {
      spokenUtterances.push(utt);
    });
    class MockUtterance {
      text: string;
      lang = "en-US";
      rate = 1;
      onstart: (() => void) | null = null;
      onboundary: ((ev: { charIndex: number }) => void) | null = null;
      onend: (() => void) | null = null;
      onerror: (() => void) | null = null;
      constructor(text: string) {
        this.text = text;
      }
    }

    const recognitions: Array<{
      stop: ReturnType<typeof vi.fn>;
      onresult: ((ev: unknown) => void) | null;
    }> = [];
    class MockSpeechRecognition {
      lang = "en-US";
      continuous = true;
      interimResults = true;
      onresult: ((ev: unknown) => void) | null = null;
      onspeechstart: (() => void) | null = null;
      onerror: (() => void) | null = null;
      onend: (() => void) | null = null;
      start = vi.fn();
      stop = vi.fn();
      constructor() {
        recognitions.push(this);
      }
    }

    vi.stubGlobal("WebSocket", MockWebSocket);
    vi.stubGlobal("SpeechSynthesisUtterance", MockUtterance);
    Object.defineProperty(window, "speechSynthesis", {
      value: { speak: synthSpeak, cancel: synthCancel },
      configurable: true,
    });
    Object.defineProperty(window, "SpeechRecognition", {
      value: MockSpeechRecognition,
      configurable: true,
    });

    try {
      render(<CallSimulator onCallStarted={vi.fn()} />);
      fireEvent.change(screen.getByLabelText("Voice language"), { target: { value: "es-US" } });
      fireEvent.click(screen.getByRole("button", { name: /^start call$/i }));

      await vi.waitFor(() =>
        expect(
          sentFrames.some((f) => f.type === "config-updated" && f.language === "es-US"),
        ).toBe(true),
      );

      fireEvent.click(screen.getByRole("button", { name: /speak responses/i }));
      fireEvent.click(screen.getByRole("button", { name: /voice mic/i }));
      const firstRec = recognitions[0];
      expect(firstRec).toBeDefined();

      await act(async () => {
        sockets[0].onmessage?.({
          data: JSON.stringify({
            type: "text",
            token: "First sentence. Second sentence here",
            last: true,
          }),
        });
      });
      expect(spokenUtterances.length).toBe(2);

      await act(async () => {
        spokenUtterances[0].onstart?.();
        spokenUtterances[0].onend?.();
        spokenUtterances[1].onstart?.();
      });

      await act(async () => {
        fireEvent.click(screen.getByRole("button", { name: /interrupt \/ barge-in/i }));
      });
      expect(
        sentFrames.some(
          (f) => f.type === "interrupt" && f.utteranceUntilInterrupt === "First sentence.",
        ),
      ).toBe(true);

      await act(async () => {
        sockets[0].onmessage?.({
          data: JSON.stringify({
            type: "text",
            token: "Unplayed final clause. ",
            last: false,
          }),
        });
      });
      const beforeEmptyInterrupt = sentFrames.filter((f) => f.type === "interrupt").length;
      const latestUtt = spokenUtterances[spokenUtterances.length - 1];
      await act(async () => {
        latestUtt.onstart?.();
      });
      await act(async () => {
        fireEvent.click(screen.getByRole("button", { name: /interrupt \/ barge-in/i }));
      });
      const interruptFrames = sentFrames.filter((f) => f.type === "interrupt");
      expect(interruptFrames.length).toBe(beforeEmptyInterrupt + 1);
      expect(interruptFrames[interruptFrames.length - 1].utteranceUntilInterrupt).toBe("");

      const speakCountBeforeEnd = spokenUtterances.length;
      await act(async () => {
        sockets[0].onmessage?.({
          data: JSON.stringify({
            type: "text",
            token: "Transferring you now.",
            last: false,
          }),
        });
        sockets[0].onmessage?.({
          data: JSON.stringify({
            type: "end",
            handoffData: "{}",
          }),
        });
      });
      expect(spokenUtterances.length).toBe(speakCountBeforeEnd + 1);
      expect(spokenUtterances[spokenUtterances.length - 1].text).toBe("Transferring you now.");

      const cancelsBeforeRestart = synthCancel.mock.calls.length;
      fireEvent.click(screen.getByRole("button", { name: /restart call/i }));
      expect(firstRec?.stop).toHaveBeenCalled();
      expect(synthCancel.mock.calls.length).toBeGreaterThan(cancelsBeforeRestart);

      await act(async () => {
        await Promise.resolve();
      });
      await act(async () => {
        sockets[1].onmessage?.({
          data: JSON.stringify({
            type: "text",
            token: "Old turn sentence. ",
            last: false,
          }),
        });
      });
      const oldUtt = spokenUtterances[spokenUtterances.length - 1];
      await act(async () => {
        oldUtt.onstart?.();
        fireEvent.change(screen.getByLabelText("Caller utterance"), {
          target: { value: "New turn prompt" },
        });
        fireEvent.click(screen.getByRole("button", { name: /^send$/i }));
      });
      await act(async () => {
        oldUtt.onend?.();
      });
      await act(async () => {
        sockets[1].onmessage?.({
          data: JSON.stringify({
            type: "text",
            token: "New turn reply. ",
            last: false,
          }),
        });
      });
      const newUtt = spokenUtterances[spokenUtterances.length - 1];
      await act(async () => {
        newUtt.onstart?.();
      });
      await act(async () => {
        fireEvent.click(screen.getByRole("button", { name: /interrupt \/ barge-in/i }));
      });
      const finalInterrupt = sentFrames
        .filter((f) => f.type === "interrupt")
        .slice(-1)[0];
      expect(finalInterrupt.utteranceUntilInterrupt).toBe("");
    } finally {
      delete (window as unknown as Record<string, unknown>).SpeechRecognition;
      vi.unstubAllGlobals();
    }
  });

  it("confirms Drain node and Force Handoff via alertdialog, supports shortcuts dialog, and handles call detail errors without empty flash", async () => {
    const drainCalls: boolean[] = [];
    const handoffCalls: string[] = [];
    let failSecondDetail = true;
    const secondCall: CallDetail = {
      ...MOCK_CALL,
      call_sid: "CA_UI_2",
      customer_name: "David Chen",
    };

    class MockWS {
      readyState = 1;
      onopen: (() => void) | null = null;
      onmessage: ((ev: { data: string }) => void) | null = null;
      onclose: (() => void) | null = null;
      onerror: (() => void) | null = null;
      close = vi.fn();
      constructor() {
        queueMicrotask(() => this.onopen?.());
      }
    }
    vi.stubGlobal("WebSocket", MockWS);
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url === "/api/ops-auth") {
        return new Response(JSON.stringify({ authenticated: true, auth_required: false }), { status: 200 });
      }
      if (url === "/api/ops/system/status") {
        return new Response(
          JSON.stringify({
            service: "aegis-voice",
            region: "us1",
            tac_sdk_version: "2.8.0",
            tac_mode: "simulator",
            twilio_configured: false,
            stt_provider: "deepgram",
            stt_fallback_provider: "google",
            tts_provider: "elevenlabs",
            tts_voice: "Jessica-flash_v2_5",
            llm_provider: "mock",
            hot_state_backend: "in_memory",
            durable_backend: "sqlite",
            active_calls: 2,
            total_calls: 2,
            queued_handoffs: 0,
            draining: false,
            p50_ttft_ms: 12,
            p95_ttft_ms: 40,
            ttft_budget_ms: 500,
            ttft_warn_ms: 700,
            tool_filler_delay_ms: 450,
            tool_timeout_ms: 1800,
          }),
          { status: 200 },
        );
      }
      if (url === "/api/ops/calls") {
        return new Response(JSON.stringify({ calls: [MOCK_CALL, secondCall] }), { status: 200 });
      }
      if (url === "/api/ops/calls/CA_UI_1") {
        return new Response(JSON.stringify(MOCK_CALL), { status: 200 });
      }
      if (url === "/api/ops/calls/CA_UI_2") {
        if (failSecondDetail) {
          failSecondDetail = false;
          return new Response("boom", { status: 500 });
        }
        return new Response(JSON.stringify(secondCall), { status: 200 });
      }
      if (url === "/api/ops/calls/CA_UI_1/force-handoff") {
        handoffCalls.push("CA_UI_1");
        return new Response(JSON.stringify({ call_sid: "CA_UI_1", handoff_triggered: true }), { status: 200 });
      }
      if (url === "/api/ops/admin/drain" && init?.method === "POST") {
        const body = JSON.parse(String(init.body)) as { draining: boolean };
        drainCalls.push(body.draining);
        return new Response(JSON.stringify({ draining: body.draining, active_calls: 2 }), { status: 200 });
      }
      if (url === "/api/ops/handoffs") return new Response(JSON.stringify({ handoffs: [] }), { status: 200 });
      if (url === "/api/ops/evals/scenarios") return new Response(JSON.stringify({ scenarios: [MOCK_SCENARIO] }), { status: 200 });
      if (url === "/api/ops/evals/runs") return new Response(JSON.stringify({ runs: [MOCK_RUN] }), { status: 200 });
      if (url === "/api/ops/ops/ws-ticket") return new Response(JSON.stringify({ ticket: "tok-1", expires_in: 30 }), { status: 200 });
      return new Response("{}", { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);

    try {
      await act(async () => {
        render(<CommandCenterPage />);
      });
      await screen.findByRole("heading", { name: "Maya Lin" });

      const drainBtn = screen.getByRole("button", { name: /drain node/i });
      drainBtn.focus();
      fireEvent.click(drainBtn);
      const drainDialog = await screen.findByRole("alertdialog", { name: "Drain this voice node?" });
      expect(within(drainDialog).getByRole("button", { name: "Cancel" })).toHaveFocus();
      fireEvent.keyDown(window, { key: "?" });
      expect(screen.queryByRole("dialog", { name: /keyboard shortcuts/i })).not.toBeInTheDocument();
      fireEvent.pointerDown(within(drainDialog).getByText("Drain this voice node?"));
      fireEvent.click(drainDialog);
      expect(screen.getByRole("alertdialog", { name: "Drain this voice node?" })).toBeInTheDocument();
      fireEvent.click(within(drainDialog).getByRole("button", { name: "Cancel" }));
      expect(drainCalls).toEqual([]);
      expect(drainBtn).toHaveFocus();

      fireEvent.click(drainBtn);
      await act(async () => {
        fireEvent.click(screen.getByRole("button", { name: "Confirm Drain" }));
      });
      expect(drainCalls).toEqual([true]);

      await act(async () => {
        fireEvent.click(screen.getByRole("button", { name: /draining \(503\)/i }));
      });
      expect(drainCalls).toEqual([true, false]);

      fireEvent.click(screen.getByRole("button", { name: /force handoff/i }));
      const hoDialog = await screen.findByRole("alertdialog", { name: "Force warm handoff?" });
      expect(hoDialog).toHaveTextContent(/Maya Lin \(CA_UI_1\)/);
      await act(async () => {
        fireEvent.click(within(hoDialog).getByRole("button", { name: "Confirm Handoff" }));
      });
      expect(handoffCalls).toEqual(["CA_UI_1"]);

      const simInput = screen.getByLabelText(/caller utterance/i);
      fireEvent.keyDown(simInput, { key: "?" });
      expect(screen.queryByRole("dialog", { name: /keyboard shortcuts/i })).not.toBeInTheDocument();

      fireEvent.keyDown(window, { key: "?" });
      const shortcuts = await screen.findByRole("dialog", { name: /keyboard shortcuts/i });
      expect(shortcuts).toHaveTextContent("Alt + 1");
      fireEvent.keyDown(shortcuts, { key: "Escape" });
      expect(screen.queryByRole("dialog", { name: /keyboard shortcuts/i })).not.toBeInTheDocument();

      await act(async () => {
        fireEvent.click(screen.getByRole("button", { name: /David Chen/i }));
      });
      expect(screen.queryByText("Ready for Live Voice Telemetry")).not.toBeInTheDocument();
      const errAlert = await screen.findByRole("alert");
      expect(errAlert).toHaveTextContent(/Failed to Load Call Telemetry/i);
      await act(async () => {
        fireEvent.click(within(errAlert).getByRole("button", { name: "Retry" }));
      });
      expect(await screen.findByRole("heading", { name: "David Chen" })).toBeInTheDocument();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("shows clipboard failure alert and focusable pre in HandoffDesk, mobile views and log semantics in CallSimulator, breakdown in LatencyWaterfall, and skeleton in EvalLab", async () => {
    const writeText = vi.fn().mockRejectedValue(new Error("denied"));
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    });
    render(
      <HandoffDesk
        handoffs={[
          {
            ...MOCK_HANDOFF,
            status: "CLAIMED",
            claimed_by: "Jordan Hayes",
            conference_room: "aegis-handoff-HO-TEST1234",
          },
        ]}
        busyId={null}
        onClaim={vi.fn()}
        onResolve={vi.fn()}
      />,
    );
    expect(screen.getByLabelText("Redacted handoff payload JSON")).toHaveAttribute("tabindex", "0");
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /copy conference room/i }));
    });
    expect(await screen.findByRole("alert")).toHaveTextContent(/Could not copy conference room/i);

    render(<CallSimulator onCallStarted={vi.fn()} />);
    const mobList = screen.getByRole("tablist", { name: "Simulator mobile views" });
    const convBtn = within(mobList).getByRole("tab", { name: "Conversation" });
    fireEvent.click(convBtn);
    expect(convBtn).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("log", { name: "Simulated conversation transcript" })).toBeInTheDocument();
    expect(
      screen.getByRole("button", {
        name: /Send prompt: My card is 4111 1111 1111 1111 and CVV 739/i,
      }),
    ).toHaveAttribute(
      "title",
      "My card is 4111 1111 1111 1111 and CVV 739, connect me to a human agent.",
    );

    render(<LatencyWaterfall turns={MOCK_CALL.turns} budgetMs={500} warnMs={700} />);
    expect(
      screen.getByRole("img", { name: /Turn 2 latency: Guardrail 1\.2 ms, Tool 45 ms/i }),
    ).toBeInTheDocument();
    expect(screen.getByText(/G 1\.2 · T 45 · S 120\.0 · TTFT 120 ms/)).toBeInTheDocument();

    const { rerender } = render(
      <EvalLab
        scenarios={[]}
        runs={[MOCK_RUN]}
        running={true}
        loadingScenarios={true}
        onRunSuite={vi.fn()}
      />,
    );
    expect(screen.getByLabelText("Loading evaluation scenarios")).toHaveAttribute("aria-busy", "true");
    expect(screen.getByText("Pass rate").tagName).toBe("DT");
    const newRun: EvalRunReport = { ...MOCK_RUN, run_id: "eval_new_999" };
    rerender(
      <EvalLab
        scenarios={[MOCK_SCENARIO]}
        runs={[newRun, MOCK_RUN]}
        running={false}
        loadingScenarios={false}
        onRunSuite={vi.fn()}
      />,
    );
    expect(screen.getByText("Showing run eval_new_999")).toBeInTheDocument();
  });
});
