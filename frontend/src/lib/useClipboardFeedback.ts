"use client";

import { useCallback, useEffect, useRef, useState } from "react";

export function useClipboardFeedback(resetKey?: string | null) {
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [copyError, setCopyError] = useState<string | null>(null);
  const [copyAnnouncement, setCopyAnnouncement] = useState("");
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(
    () => () => {
      if (timerRef.current) clearTimeout(timerRef.current);
    },
    [],
  );

  useEffect(() => {
    setCopyError(null);
    setCopiedId(null);
    setCopyAnnouncement("");
  }, [resetKey]);

  const copy = useCallback(async (id: string, text: string, label: string, errorMessage: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopyError(null);
      setCopiedId(id);
      setCopyAnnouncement(`${label} copied.`);
      if (timerRef.current) clearTimeout(timerRef.current);
      timerRef.current = setTimeout(() => setCopiedId(null), 1500);
    } catch {
      setCopiedId(null);
      setCopyError(errorMessage);
      setCopyAnnouncement(errorMessage);
    }
  }, []);

  return { copiedId, copyError, copyAnnouncement, copy };
}
