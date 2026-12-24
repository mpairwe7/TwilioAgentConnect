import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { CallSimulator } from "@/components/CallSimulator";
import { GuardrailStepper } from "@/components/GuardrailStepper";
import { HandoffDesk } from "@/components/HandoffDesk";
import { LatencyWaterfall } from "@/components/LatencyWaterfall";
import type { CallDetail, HandoffRecord } from "@/lib/types";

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
  audit_events: [],
  wire_frames: [],
  memory_entries: [],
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
});
