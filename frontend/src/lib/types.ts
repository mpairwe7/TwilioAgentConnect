export type CallStatus = "LIVE" | "HANDOFF" | "CLOSED";

export type CallStage =
  | "GREETING"
  | "DISCLOSURE_REQUIRED"
  | "UNVERIFIED"
  | "VERIFYING"
  | "VERIFIED"
  | "HANDOFF_REQUESTED"
  | "HANDOFF_IN_PROGRESS"
  | "CLOSED";

export interface GuardrailState {
  stage: CallStage;
  disclosure_spoken: boolean;
  disclosure_acknowledged: boolean;
  identity_verified: boolean;
  verification_method: string | null;
  failed_verification_attempts: number;
  max_verification_attempts: number;
  risk_score: number;
  handoff_reason: string | null;
  pii_redaction_count: number;
  active_locks: string[];
}

export interface LatencyMetrics {
  guardrail_ms: number;
  llm_ttft_ms: number;
  tool_ms: number;
  total_ms: number;
  filler_emitted: boolean;
}

export interface ToolEvent {
  execution_id?: string;
  tool_name: string;
  ok: boolean;
  mutated?: boolean;
  policy_code: string;
  duration_ms: number;
  filler_emitted: boolean;
  timed_out: boolean;
}

export interface TurnRecord {
  id: number;
  turn_id: number;
  role: "user" | "assistant";
  content: string;
  interrupted: boolean;
  utterance_until_interrupt: string | null;
  latency: LatencyMetrics | null;
  tool_events: ToolEvent[];
  created_at: string;
}

export interface AuditEvent {
  id: number;
  call_sid: string;
  event_type: string;
  severity: "INFO" | "WARN" | "ERROR";
  summary: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface RelayWireFrame {
  id?: number;
  direction: "inbound" | "outbound";
  frame_type: string;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface MemoryEntry {
  memory_id: string;
  customer_id: string | null;
  caller_masked: string;
  channel: string;
  summary: string;
  tags: string[];
  created_at: string;
}

export interface CallSummary {
  call_sid: string;
  session_id: string;
  caller_masked: string;
  customer_id: string | null;
  customer_name: string | null;
  stage: CallStage;
  status: CallStatus;
  guardrail: GuardrailState;
  avg_ttft_ms: number | null;
  last_ttft_ms: number | null;
  started_at: string;
  updated_at: string;
  ended_at: string | null;
}

export interface ComplianceCheck {
  id: string;
  label: string;
  passed: boolean;
  detail: string;
}

export interface RiskSignal {
  code: string;
  label: string;
  severity: "INFO" | "WARN" | "HIGH";
}

export interface CallIntelligence {
  summary: string;
  compliance_score: number;
  compliance_checks: ComplianceCheck[];
  risk_signals: RiskSignal[];
  caller_sentiment: "URGENT" | "CONCERNED" | "CALM";
  resolution_outcome:
    | "WARM_HANDOFF_QUEUED"
    | "HANDOFF_INCOMPLETE"
    | "CONTAINED_AUTOMATED"
    | "IN_PROGRESS"
    | "DISCONNECTED_RECOVERABLE"
    | "DISCONNECTED_UNRESOLVED"
    | "CLOSED_UNRESOLVED";
  key_metrics: {
    turn_count: number;
    avg_ttft_ms: number | null;
    p95_ttft_ms: number | null;
    pii_redactions: number;
    policy_blocks: number;
    barge_ins: number;
    failovers: number;
  };
}

export interface TwimlPreview {
  twiml: string;
  websocket_url: string;
  handoff_webhook_url: string;
  tac_mode: string;
  tac_sdk_version: string;
  stt_provider: string;
  stt_fallback_provider: string;
  tts_provider: string;
  tts_voice: string;
  tts_fallback_provider?: string;
  tts_fallback_voice?: string;
  languages: string[];
}

export interface CallDetail extends CallSummary {
  turns: TurnRecord[];
  audit_events: AuditEvent[];
  wire_frames: RelayWireFrame[];
  memory_entries: MemoryEntry[];
  intelligence?: CallIntelligence;
}

export interface HandoffPacket {
  handoff_id: string;
  call_sid: string;
  reason_code: string;
  urgency: string;
  caller_masked: string;
  customer_name: string;
  verification_status: string;
  risk_score: number;
  memory_summary: string;
  executed_actions: string[];
  recent_turns: Array<{ role: string; content: string }>;
  recommended_next_step: string;
  created_at: string;
}

export interface HandoffRecord {
  handoff_id: string;
  call_sid: string;
  reason_code: string;
  urgency: string;
  status: "QUEUED" | "CLAIMED" | "RESOLVED";
  claimed_by: string | null;
  conference_room?: string;
  dial_status?: string;
  packet: HandoffPacket;
  created_at: string;
  updated_at: string;
}

export interface SystemStatus {
  service: string;
  region: string;
  tac_sdk_version: string;
  tac_mode: string;
  twilio_configured: boolean;
  stt_provider: string;
  stt_fallback_provider: string;
  tts_provider: string;
  tts_voice: string;
  llm_provider: string;
  hot_state_backend: string;
  durable_backend: string;
  active_calls: number;
  total_calls: number;
  queued_handoffs: number;
  handoff_total?: number;
  pii_redactions_total?: number;
  policy_denials_total?: number;
  provider_failovers_total?: number;
  barge_ins_total?: number;
  sla_compliance_pct?: number | null;
  draining: boolean;
  p50_ttft_ms: number | null;
  p95_ttft_ms: number | null;
  ttft_budget_ms: number;
  ttft_warn_ms: number;
  tool_filler_delay_ms: number;
  tool_timeout_ms: number;
}

export interface EvalScenarioMeta {
  scenario_id: string;
  title: string;
  category: string;
  description: string;
  expected_assertions: string[];
  max_ttft_ms: number;
}

export interface EvalScenarioCheck {
  name: string;
  passed: boolean;
  detail: string;
}

export interface EvalScenarioResult {
  scenario_id: string;
  title: string;
  category: string;
  passed: boolean;
  checks: EvalScenarioCheck[];
  ttft_samples_ms: number[];
  max_ttft_ms: number;
  error: string | null;
}

export interface EvalRunReport {
  run_id: string;
  passed: number;
  total: number;
  pass_rate: number;
  p50_ttft_ms: number | null;
  p95_ttft_ms: number | null;
  results: EvalScenarioResult[];
  created_at: string;
}

export interface OpsEvent {
  type: string;
  timestamp: string;
  payload: Record<string, unknown>;
}
