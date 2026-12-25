"use client";

import { useId, useRef } from "react";
import { X } from "lucide-react";
import { ModalDialog } from "@/components/ui/ModalDialog";
import type { SystemStatus } from "@/lib/types";

interface ShortcutsDialogProps {
  open: boolean;
  status: SystemStatus | null;
  onClose: () => void;
}

const SHORTCUTS = [
  { keys: "Alt + 1", action: "Switch to Live Operations" },
  { keys: "Alt + 2", action: "Switch to Handoff Queue" },
  { keys: "Alt + 3", action: "Switch to Call Simulator" },
  { keys: "Alt + 4", action: "Switch to Eval Lab" },
  { keys: "← / → / Home / End", action: "Navigate Context Inspector tabs" },
  { keys: "?", action: "Open keyboard shortcuts & runtime info" },
  { keys: "Esc", action: "Close active dialog" },
];

export function ShortcutsDialog({ open, status, onClose }: ShortcutsDialogProps) {
  const titleId = useId();
  const closeBtnRef = useRef<HTMLButtonElement | null>(null);

  return (
    <ModalDialog
      open={open}
      role="dialog"
      labelledBy={titleId}
      initialFocusRef={closeBtnRef}
      onClose={onClose}
    >
      <div className="space-y-4">
        <div className="flex items-center justify-between gap-3">
          <h2 id={titleId} className="text-[16px] font-semibold tracking-tight">
            Keyboard Shortcuts &amp; Runtime
          </h2>
          <button
            ref={closeBtnRef}
            type="button"
            onClick={onClose}
            aria-label="Close shortcuts dialog"
            className="ops-transition ops-touch-target ops-btn-secondary inline-flex min-h-8 min-w-8 items-center justify-center rounded-[6px]"
          >
            <X className="h-4 w-4" strokeWidth={1.6} aria-hidden="true" />
          </button>
        </div>

        <ul
          className="divide-y divide-[var(--border-rule)] rounded-[6px] border"
          style={{ borderColor: "var(--border-rule)" }}
        >
          {SHORTCUTS.map((item) => (
            <li key={item.keys} className="flex items-center justify-between gap-3 px-3 py-2 text-[12px]">
              <span style={{ color: "var(--text-secondary)" }}>{item.action}</span>
              <kbd
                className="font-mono-tech shrink-0 rounded-[4px] border px-1.5 py-0.5 text-[11px] font-medium"
                style={{
                  backgroundColor: "var(--bg-rail)",
                  borderColor: "var(--border-control)",
                  color: "var(--text-primary)",
                }}
              >
                {item.keys}
              </kbd>
            </li>
          ))}
        </ul>

        {status && (
          <dl
            className="ops-rail grid grid-cols-2 gap-x-4 gap-y-2 rounded-[6px] border p-3 text-[12px]"
          >
            <div>
              <dt style={{ color: "var(--text-muted)" }}>TAC Runtime</dt>
              <dd className="font-mono-tech font-medium">
                {status.tac_sdk_version} ({status.tac_mode === "live_tac" ? "Live" : "Simulator"})
              </dd>
            </div>
            <div>
              <dt style={{ color: "var(--text-muted)" }}>Region / LLM</dt>
              <dd className="font-mono-tech font-medium">
                {status.region} · {status.llm_provider}
              </dd>
            </div>
            <div>
              <dt style={{ color: "var(--text-muted)" }}>State Backends</dt>
              <dd className="font-mono-tech font-medium">
                {status.hot_state_backend} / {status.durable_backend}
              </dd>
            </div>
            <div>
              <dt style={{ color: "var(--text-muted)" }}>TTFT Budgets</dt>
              <dd className="font-mono-tech font-medium">
                {status.ttft_budget_ms} ms target / {status.ttft_warn_ms} ms warn
              </dd>
            </div>
          </dl>
        )}
      </div>
    </ModalDialog>
  );
}
