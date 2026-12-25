"use client";

import { memo, useState } from "react";
import { Check, ChevronDown, ChevronRight, Code2, Copy } from "lucide-react";
import { api } from "@/lib/api";
import { useClipboardFeedback } from "@/lib/useClipboardFeedback";
import type { SystemStatus, TwimlPreview } from "@/lib/types";

interface OpsSlaBarProps {
  status: SystemStatus | null;
}

export const OpsSlaBar = memo(function OpsSlaBar({ status }: OpsSlaBarProps) {
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [preview, setPreview] = useState<TwimlPreview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { copiedId, copyError, copyAnnouncement, copy } = useClipboardFeedback(String(open));
  const copied = copiedId === "twiml";

  const loadPreview = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getTwimlPreview();
      setPreview(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load TwiML preview.");
    } finally {
      setLoading(false);
    }
  };

  const handleToggle = () => {
    const next = !open;
    setOpen(next);
    if (next && !preview && !loading) {
      void loadPreview();
    }
  };

  const handleCopy = async () => {
    if (!preview) return;
    await copy(
      "twiml",
      preview.twiml,
      "ConversationRelay TwiML",
      "Could not copy TwiML. Copy the XML manually from the preview below.",
    );
  };

  const budget = status?.ttft_budget_ms ?? 500;
  const p50 = status?.p50_ttft_ms;
  const p95 = status?.p95_ttft_ms;
  const slaPct = status?.sla_compliance_pct;
  const slaColor =
    slaPct === null || slaPct === undefined
      ? "var(--text-muted)"
      : slaPct >= 95
        ? "var(--ok)"
        : slaPct >= 80
          ? "var(--warn)"
          : "var(--danger)";

  return (
    <section
      aria-label="Operations SLA and TwiML inspector"
      className="ops-surface shrink-0 border-b"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-2">
        <dl className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px]">
          <div className="font-mono-tech flex items-center gap-1" style={{ color: "var(--text-secondary)" }}>
            <dt>P50</dt>
            <dd className="font-semibold" style={{ color: "var(--text-primary)" }}>
              {p50 !== null && p50 !== undefined ? `${Math.round(p50)} ms` : "—"}
            </dd>
          </div>
          <div className="font-mono-tech flex items-center gap-1" style={{ color: "var(--text-secondary)" }}>
            <dt>P95</dt>
            <dd className="font-semibold" style={{ color: "var(--text-primary)" }}>
              {p95 !== null && p95 !== undefined ? `${Math.round(p95)} ms` : "—"} / {budget} ms
            </dd>
          </div>
          <div className="font-mono-tech flex items-center gap-1" style={{ color: slaColor }}>
            <dt>SLA</dt>
            <dd className="font-semibold">
              {slaPct !== null && slaPct !== undefined ? `${slaPct.toFixed(1)}%` : "—"}
            </dd>
          </div>
          <div className="font-mono-tech flex items-center gap-1" style={{ color: "var(--text-secondary)" }}>
            <dt>Blocks</dt>
            <dd className="font-semibold" style={{ color: "var(--danger)" }}>
              {status?.policy_denials_total ?? 0}
            </dd>
          </div>
          <div className="font-mono-tech flex items-center gap-1" style={{ color: "var(--text-secondary)" }}>
            <dt>PII scrubbed</dt>
            <dd className="font-semibold" style={{ color: "var(--warn)" }}>
              {status?.pii_redactions_total ?? 0}
            </dd>
          </div>
          <div className="font-mono-tech flex items-center gap-1" style={{ color: "var(--text-secondary)" }}>
            <dt>Failovers</dt>
            <dd className="font-semibold" style={{ color: "var(--text-primary)" }}>
              {status?.provider_failovers_total ?? 0}
            </dd>
          </div>
          <div className="font-mono-tech flex items-center gap-1" style={{ color: "var(--text-secondary)" }}>
            <dt>Barge-ins</dt>
            <dd className="font-semibold" style={{ color: "var(--text-primary)" }}>
              {status?.barge_ins_total ?? 0}
            </dd>
          </div>
        </dl>

        <button
          type="button"
          aria-expanded={open}
          aria-controls="twiml-preview-panel"
          onClick={handleToggle}
          className="ops-transition ops-touch-target ops-btn-secondary ops-no-print inline-flex items-center gap-1.5 rounded-[6px] px-2.5 py-1 text-[12px] font-medium"
        >
          <Code2 className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
          <span>Inspect TwiML</span>
          {open ? (
            <ChevronDown className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
          ) : (
            <ChevronRight className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
          )}
        </button>
      </div>

      <div aria-live="polite" className="sr-only">
        {copyAnnouncement}
      </div>

      {open && (
        <div
          id="twiml-preview-panel"
          className="ops-rail max-h-[40dvh] space-y-2.5 overflow-y-auto border-t px-4 py-3"
        >
          {loading ? (
            <p className="text-[12px]" style={{ color: "var(--text-secondary)" }}>
              Loading generated ConversationRelay TwiML…
            </p>
          ) : error ? (
            <div className="flex flex-wrap items-center gap-2 text-[12px]">
              <span style={{ color: "var(--danger)" }}>{error}</span>
              <button
                type="button"
                onClick={() => void loadPreview()}
                className="ops-transition ops-touch-target ops-btn-secondary ops-no-print rounded-[5px] px-2 py-0.5 text-[11px] font-medium"
              >
                Retry
              </button>
            </div>
          ) : preview ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                <div
                  className="font-mono-tech flex flex-wrap items-center gap-2"
                  style={{ color: "var(--text-secondary)" }}
                >
                  <span>
                    TAC {preview.tac_sdk_version} ({preview.tac_mode})
                  </span>
                  <span aria-hidden="true">·</span>
                  <span>
                    STT {preview.stt_provider} → {preview.stt_fallback_provider}
                  </span>
                  <span aria-hidden="true">·</span>
                  <span>Languages: {preview.languages.join(", ")}</span>
                </div>
                <button
                  type="button"
                  onClick={() => void handleCopy()}
                  className="ops-transition ops-touch-target ops-btn-secondary ops-no-print inline-flex items-center gap-1 rounded-[5px] px-2 py-0.5 text-[11px] font-medium"
                >
                  {copied ? (
                    <Check className="h-3 w-3" strokeWidth={1.6} aria-hidden="true" />
                  ) : (
                    <Copy className="h-3 w-3" strokeWidth={1.5} aria-hidden="true" />
                  )}
                  <span>{copied ? "Copied" : "Copy TwiML"}</span>
                </button>
              </div>
              {copyError && (
                <div role="alert" className="ops-alert ops-alert-danger rounded-[6px]">
                  {copyError}
                </div>
              )}
              <pre
                tabIndex={0}
                aria-label="ConversationRelay TwiML XML"
                className="font-mono-tech ops-surface max-h-56 overflow-auto rounded-[6px] border p-3 text-[11px] leading-relaxed"
              >
                {preview.twiml}
              </pre>
            </>
          ) : null}
        </div>
      )}
    </section>
  );
});
