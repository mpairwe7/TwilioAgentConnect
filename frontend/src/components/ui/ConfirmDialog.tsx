"use client";

import { useId, useRef } from "react";
import { AlertTriangle } from "lucide-react";
import { ModalDialog } from "@/components/ui/ModalDialog";

interface ConfirmDialogProps {
  open: boolean;
  title: string;
  description: string;
  consequence?: string;
  confirmLabel: string;
  cancelLabel?: string;
  tone?: "danger" | "primary";
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

export function ConfirmDialog({
  open,
  title,
  description,
  consequence,
  confirmLabel,
  cancelLabel = "Cancel",
  tone = "danger",
  busy = false,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  const titleId = useId();
  const descId = useId();
  const cancelBtnRef = useRef<HTMLButtonElement | null>(null);

  return (
    <ModalDialog
      open={open}
      role="alertdialog"
      labelledBy={titleId}
      describedBy={descId}
      busy={busy}
      initialFocusRef={cancelBtnRef}
      onClose={onCancel}
    >
      <div className="space-y-4">
        <div className="flex items-start gap-3">
          {tone === "danger" && (
            <span
              className="mt-0.5 inline-flex shrink-0 items-center justify-center rounded-[6px] border p-1.5"
              style={{
                backgroundColor: "var(--danger-tint)",
                borderColor: "var(--danger-border)",
                color: "var(--danger)",
              }}
              aria-hidden="true"
            >
              <AlertTriangle className="h-4 w-4" strokeWidth={1.6} />
            </span>
          )}
          <div className="min-w-0 space-y-1.5">
            <h2 id={titleId} className="text-[16px] font-semibold tracking-tight">
              {title}
            </h2>
            <p id={descId} className="text-[13px] leading-relaxed" style={{ color: "var(--text-secondary)" }}>
              {description}
            </p>
            {consequence && (
              <p
                className={`ops-alert rounded-[6px] ${
                  tone === "danger" ? "ops-alert-danger" : "ops-alert-accent"
                }`}
              >
                {consequence}
              </p>
            )}
          </div>
        </div>

        <div className="flex flex-wrap justify-end gap-2 pt-1">
          <button
            ref={cancelBtnRef}
            type="button"
            disabled={busy}
            onClick={onCancel}
            className="ops-transition ops-touch-target ops-btn-secondary rounded-[6px] px-3 py-1.5 text-[13px] font-medium disabled:opacity-50"
          >
            {cancelLabel}
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={onConfirm}
            className={`ops-transition ops-touch-target rounded-[6px] px-3 py-1.5 text-[13px] font-medium disabled:opacity-50 ${
              tone === "danger" ? "ops-btn-danger" : "ops-btn-primary"
            }`}
          >
            {busy ? "Working…" : confirmLabel}
          </button>
        </div>
      </div>
    </ModalDialog>
  );
}
