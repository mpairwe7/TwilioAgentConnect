"use client";

import { useEffect, useRef, type ReactNode, type RefObject } from "react";

interface ModalDialogProps {
  open: boolean;
  role: "dialog" | "alertdialog";
  labelledBy: string;
  describedBy?: string;
  busy?: boolean;
  initialFocusRef: RefObject<HTMLElement | null>;
  onClose: () => void;
  children: ReactNode;
}

export function ModalDialog({
  open,
  role,
  labelledBy,
  describedBy,
  busy = false,
  initialFocusRef,
  onClose,
  children,
}: ModalDialogProps) {
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const pointerDownOnBackdropRef = useRef(false);

  useEffect(() => {
    if (!open) return;
    const dialog = dialogRef.current;
    if (!dialog) return;

    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    if (!dialog.hasAttribute("open")) {
      if (typeof dialog.showModal === "function") {
        dialog.showModal();
      } else {
        dialog.setAttribute("open", "");
      }
    }
    initialFocusRef.current?.focus();

    return () => {
      if (dialog.hasAttribute("open")) {
        if (typeof dialog.close === "function") {
          dialog.close();
        } else {
          dialog.removeAttribute("open");
        }
      }
      if (opener?.isConnected) {
        opener.focus();
      }
    };
  }, [initialFocusRef, open]);

  if (!open) return null;

  return (
    <dialog
      ref={dialogRef}
      role={role}
      aria-modal="true"
      aria-busy={busy || undefined}
      aria-labelledby={labelledBy}
      aria-describedby={describedBy}
      className="ops-dialog"
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onClose();
      }}
      onKeyDown={(event) => {
        if (
          event.key === "Escape" &&
          !event.defaultPrevented &&
          !event.nativeEvent.isComposing &&
          typeof dialogRef.current?.showModal !== "function" &&
          !busy
        ) {
          event.preventDefault();
          onClose();
        }
      }}
      onPointerDown={(event) => {
        pointerDownOnBackdropRef.current = event.target === dialogRef.current;
      }}
      onClick={(event) => {
        const clickedBackdrop =
          pointerDownOnBackdropRef.current && event.target === dialogRef.current;
        pointerDownOnBackdropRef.current = false;
        if (clickedBackdrop && !busy) onClose();
      }}
    >
      <div className="max-h-[calc(100dvh-2rem)] overflow-y-auto p-5">{children}</div>
    </dialog>
  );
}
