"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type {
  CallDetail,
  CallSummary,
  EvalRunReport,
  EvalScenarioMeta,
  HandoffRecord,
  OpsEvent,
  RelayWireFrame,
  SystemStatus,
  TwimlPreview,
} from "./types";

export function resolveApiBase(raw = process.env.NEXT_PUBLIC_API_URL): string {
  return raw?.trim().replace(/\/+$/, "") || "http://127.0.0.1:8000";
}

export const API_BASE = resolveApiBase();

export function toWsUrl(path: string, apiBase = API_BASE): string {
  const base = resolveApiBase(apiBase).replace(/^http(s?)(?=:\/\/)/i, "ws$1");
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return `${base}${normalizedPath}`;
}

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const proxyPath = `/api/ops${path.replace(/^\/api/, "")}`;
  const res = await fetch(proxyPath, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    const detail = await res.text().catch(() => res.statusText);
    throw new ApiError(res.status, `${res.status}: ${detail || res.statusText}`);
  }
  return (await res.json()) as T;
}

async function fetchAuthJson<T>(init?: RequestInit): Promise<T> {
  const res = await fetch("/api/ops-auth", {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    const detail = await res.text().catch(() => res.statusText);
    throw new ApiError(res.status, `${res.status}: ${detail || res.statusText}`);
  }
  return (await res.json()) as T;
}

export const api = {
  getOpsAuthStatus: () =>
    fetchAuthJson<{ authenticated: boolean; auth_required: boolean }>({ method: "GET" }),
  signInOps: (token: string) =>
    fetchAuthJson<{ authenticated: boolean; auth_required: boolean }>({
      method: "POST",
      body: JSON.stringify({ token }),
    }),
  signOutOps: () =>
    fetchAuthJson<{ authenticated: boolean; auth_required: boolean }>({ method: "DELETE" }),
  getStatus: () => fetchJson<SystemStatus>("/api/system/status"),
  getTwimlPreview: () => fetchJson<TwimlPreview>("/api/system/twiml-preview"),
  listCalls: (statusFilter?: string) => {
    const qs =
      statusFilter && statusFilter !== "ALL"
        ? `?status_filter=${encodeURIComponent(statusFilter)}`
        : "";
    return fetchJson<{ calls: CallSummary[] }>(`/api/calls${qs}`);
  },
  getCallDetail: (callSid: string) =>
    fetchJson<CallDetail>(`/api/calls/${encodeURIComponent(callSid)}`),
  forceHandoff: (callSid: string) =>
    fetchJson<{ call_sid: string; handoff_triggered: boolean }>(
      `/api/calls/${encodeURIComponent(callSid)}/force-handoff`,
      { method: "POST" },
    ),
  listHandoffs: () => fetchJson<{ handoffs: HandoffRecord[] }>("/api/handoffs"),
  claimHandoff: (handoffId: string, supervisorName: string) =>
    fetchJson<HandoffRecord>(`/api/handoffs/${encodeURIComponent(handoffId)}/claim`, {
      method: "POST",
      body: JSON.stringify({ supervisor_name: supervisorName }),
    }),
  resolveHandoff: (handoffId: string) =>
    fetchJson<HandoffRecord>(`/api/handoffs/${encodeURIComponent(handoffId)}/resolve`, {
      method: "POST",
    }),
  listEvalScenarios: () =>
    fetchJson<{ scenarios: EvalScenarioMeta[] }>("/api/evals/scenarios"),
  listEvalRuns: () => fetchJson<{ runs: EvalRunReport[] }>("/api/evals/runs"),
  runEvalSuite: () => fetchJson<EvalRunReport>("/api/evals/run", { method: "POST" }),
  setDrain: (draining: boolean) =>
    fetchJson<{ draining: boolean; active_calls: number }>("/api/admin/drain", {
      method: "POST",
      body: JSON.stringify({ draining }),
    }),
  createOpsWsTicket: () =>
    fetchJson<{ ticket: string; expires_in: number }>("/api/ops/ws-ticket", {
      method: "POST",
    }),
};

export function useOpsStream(
  onEvent: (event: OpsEvent) => void,
  options?: { enabled?: boolean; onAuthRequired?: () => void },
): {
  connected: boolean;
} {
  const enabled = options?.enabled ?? true;
  const [connected, setConnected] = useState(false);
  const onEventRef = useRef(onEvent);
  onEventRef.current = onEvent;
  const onAuthRequiredRef = useRef(options?.onAuthRequired);
  onAuthRequiredRef.current = options?.onAuthRequired;

  useEffect(() => {
    if (!enabled) {
      setConnected(false);
      return;
    }
    let active = true;
    let attempt = 0;
    let socket: WebSocket | null = null;
    let timer: ReturnType<typeof setTimeout> | null = null;

    const scheduleReconnect = () => {
      if (!active) return;
      setConnected(false);
      attempt += 1;
      const delay = Math.min(5000, 400 * 2 ** Math.min(attempt, 4));
      timer = setTimeout(() => {
        void connect();
      }, delay);
    };

    const connect = async () => {
      if (!active) return;
      let ticket = "";
      try {
        const res = await api.createOpsWsTicket();
        if (!active) return;
        ticket = res.ticket || "";
      } catch (err) {
        if (!active) return;
        if (err instanceof ApiError && err.status === 401) {
          setConnected(false);
          onAuthRequiredRef.current?.();
          return;
        }
        scheduleReconnect();
        return;
      }
      if (!ticket || !active) {
        scheduleReconnect();
        return;
      }
      socket = new WebSocket(toWsUrl(`/ws/ops?ticket=${encodeURIComponent(ticket)}`));
      socket.onopen = () => {
        if (!active) return;
        attempt = 0;
        setConnected(true);
      };
      socket.onmessage = (msg) => {
        if (!active) return;
        let parsed: OpsEvent;
        try {
          parsed = JSON.parse(String(msg.data)) as OpsEvent;
        } catch (err) {
          console.warn("Malformed /ws/ops frame ignored", err);
          return;
        }
        onEventRef.current(parsed);
      };
      socket.onclose = () => {
        scheduleReconnect();
      };
      socket.onerror = () => {
        socket?.close();
      };
    };

    void connect();
    return () => {
      active = false;
      if (timer) clearTimeout(timer);
      socket?.close();
    };
  }, [enabled]);

  return { connected };
}

export interface SimulatorMessage {
  id: string;
  role: "user" | "assistant" | "system";
  text: string;
  interrupted?: boolean;
  streaming?: boolean;
  handoffData?: string;
}

export interface StartCallConfig {
  fromNumber: string;
  customParameters?: Record<string, unknown>;
  initialLanguage?: string;
}

export function useRelaySimulator(
  onCallStarted?: (callSid: string) => void,
  options?: { onAssistantClause?: (clause: string) => void },
) {
  const socketRef = useRef<WebSocket | null>(null);
  const [connected, setConnected] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [canInterrupt, setCanInterrupt] = useState(false);
  const [callSid, setCallSid] = useState<string | null>(null);
  const [messages, setMessages] = useState<SimulatorMessage[]>([]);
  const [frames, setFrames] = useState<RelayWireFrame[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [handoffData, setHandoffData] = useState<string | null>(null);
  const assistantTextRef = useRef("");
  const spokenBufferRef = useRef("");
  const streamingRef = useRef(false);
  const canInterruptRef = useRef(false);
  const onAssistantClauseRef = useRef(options?.onAssistantClause);
  onAssistantClauseRef.current = options?.onAssistantClause;

  const updateStreaming = useCallback((value: boolean) => {
    streamingRef.current = value;
    setStreaming(value);
  }, []);

  const updateCanInterrupt = useCallback((value: boolean) => {
    canInterruptRef.current = value;
    setCanInterrupt(value);
  }, []);

  const pushFrame = useCallback(
    (direction: "inbound" | "outbound", frame_type: string, payload: Record<string, unknown>) => {
      setFrames((prev) => [
        ...prev.slice(-119),
        {
          direction,
          frame_type,
          payload,
          created_at: new Date().toISOString(),
        },
      ]);
    },
    [],
  );

  const disconnect = useCallback(() => {
    socketRef.current?.close();
    socketRef.current = null;
    assistantTextRef.current = "";
    spokenBufferRef.current = "";
    setConnected(false);
    updateStreaming(false);
    updateCanInterrupt(false);
  }, [updateCanInterrupt, updateStreaming]);

  useEffect(() => () => disconnect(), [disconnect]);

  const startCall = useCallback(
    (config: StartCallConfig) => {
      disconnect();
      setError(null);
      setMessages([]);
      setFrames([]);
      setHandoffData(null);
      assistantTextRef.current = "";
      spokenBufferRef.current = "";

      const sid = `CA_SIM_${Math.random().toString(16).slice(2, 10).toUpperCase()}`;
      const sessionId = `SES_${Math.random().toString(16).slice(2, 10).toUpperCase()}`;
      setCallSid(sid);

      const ws = new WebSocket(toWsUrl("/ws/conversation-relay"));
      socketRef.current = ws;

      ws.onopen = () => {
        if (socketRef.current !== ws) return;
        setConnected(true);
        const setupPayload: Record<string, unknown> = {
          type: "setup",
          sessionId,
          callSid: sid,
          accountSid: "AC_SIMULATOR",
          from: config.fromNumber,
          to: "+18005550199",
          customParameters: config.customParameters ?? {},
        };
        ws.send(JSON.stringify(setupPayload));
        pushFrame("outbound", "setup", setupPayload);
        if (config.initialLanguage && config.initialLanguage !== "en-US") {
          const langPayload: Record<string, unknown> = {
            type: "config-updated",
            language: config.initialLanguage,
          };
          ws.send(JSON.stringify(langPayload));
          pushFrame("outbound", "config-updated", langPayload);
          setMessages((prev) => [
            ...prev,
            {
              id: `cfg_${Date.now()}_${Math.random().toString(16).slice(2, 6)}`,
              role: "system",
              text: `Relay config-updated sent (language → ${config.initialLanguage}).`,
            },
          ]);
        }
        onCallStarted?.(sid);
      };

      ws.onmessage = (event) => {
        if (socketRef.current !== ws) return;
        let payload: Record<string, unknown>;
        try {
          payload = JSON.parse(String(event.data)) as Record<string, unknown>;
        } catch {
          setError("Received malformed JSON frame from ConversationRelay WebSocket.");
          return;
        }
        const type = String(payload.type ?? "unknown");
        pushFrame("inbound", type, payload);

        if (type === "text") {
          const token = String(payload.token ?? "");
          const last = Boolean(payload.last);
          updateStreaming(!last);
          if (token) {
            assistantTextRef.current += token;
            spokenBufferRef.current += token;
            while (true) {
              const clauseMatch = /^(.*?[.!?]\s+)/s.exec(spokenBufferRef.current);
              if (!clauseMatch) break;
              const clause = clauseMatch[1].trim();
              spokenBufferRef.current = spokenBufferRef.current.slice(clauseMatch[1].length);
              if (clause) onAssistantClauseRef.current?.(clause);
            }
            const textSnapshot = assistantTextRef.current;
            updateCanInterrupt(!last);
            setMessages((prev) => {
              const tail = prev[prev.length - 1];
              if (tail && tail.role === "assistant" && tail.streaming) {
                return [...prev.slice(0, -1), { ...tail, text: textSnapshot, streaming: !last }];
              }
              return [
                ...prev,
                {
                  id: `msg_${Date.now()}_${Math.random().toString(16).slice(2, 6)}`,
                  role: "assistant",
                  text: textSnapshot,
                  streaming: !last,
                },
              ];
            });
          } else if (last) {
            updateCanInterrupt(false);
            setMessages((prev) => {
              const tail = prev[prev.length - 1];
              if (tail && tail.role === "assistant" && tail.streaming) {
                return [...prev.slice(0, -1), { ...tail, streaming: false }];
              }
              return prev;
            });
          }
          if (last) {
            const remainder = spokenBufferRef.current.trim();
            if (remainder) {
              onAssistantClauseRef.current?.(remainder);
            }
            spokenBufferRef.current = "";
            assistantTextRef.current = "";
            updateCanInterrupt(false);
          }
        } else if (type === "language") {
          const langCode = String(
            payload.ttsLanguage ?? payload.transcriptionLanguage ?? payload.language ?? "",
          );
          setMessages((prev) => [
            ...prev,
            {
              id: `lang_${Date.now()}_${Math.random().toString(16).slice(2, 6)}`,
              role: "system",
              text: `Active relay language switched to ${langCode}.`,
            },
          ]);
        } else if (type === "end") {
          const remainder = spokenBufferRef.current.trim();
          if (remainder) {
            onAssistantClauseRef.current?.(remainder);
          }
          const rawHandoff = String(payload.handoffData ?? "{}");
          setHandoffData(rawHandoff);
          spokenBufferRef.current = "";
          assistantTextRef.current = "";
          updateStreaming(false);
          updateCanInterrupt(false);
          setMessages((prev) => [
            ...prev,
            {
              id: `end_${Date.now()}`,
              role: "system",
              text: "Warm handoff session ended and transferred with structured handoffData.",
              handoffData: rawHandoff,
            },
          ]);
        }
      };

      ws.onerror = () => {
        if (socketRef.current !== ws) return;
        setError("Could not connect to ConversationRelay WebSocket. Ensure backend is running.");
      };

      ws.onclose = () => {
        if (socketRef.current !== ws) return;
        setConnected(false);
        updateStreaming(false);
        updateCanInterrupt(false);
      };
    },
    [disconnect, onCallStarted, pushFrame, updateCanInterrupt, updateStreaming],
  );

  const sendPrompt = useCallback(
    (text: string, lang = "en-US") => {
      const trimmed = text.trim();
      if (!trimmed || !socketRef.current || socketRef.current.readyState !== WebSocket.OPEN) return;
      const wasStreaming = streamingRef.current;
      assistantTextRef.current = "";
      spokenBufferRef.current = "";
      updateCanInterrupt(false);
      const payload = { type: "prompt", voicePrompt: trimmed, lang, last: true };
      socketRef.current.send(JSON.stringify(payload));
      pushFrame("outbound", "prompt", payload);
      updateStreaming(true);
      setMessages((prev) => {
        const next = [...prev];
        const tail = next[next.length - 1];
        if (wasStreaming && tail && tail.role === "assistant" && tail.streaming) {
          next[next.length - 1] = { ...tail, streaming: false, interrupted: true };
        }
        next.push({
          id: `u_${Date.now()}_${Math.random().toString(16).slice(2, 6)}`,
          role: "user",
          text: trimmed,
        });
        return next;
      });
    },
    [pushFrame, updateCanInterrupt, updateStreaming],
  );

  const sendConfigUpdate = useCallback(
    (update: { transcriptionProvider?: string; ttsProvider?: string; language?: string }) => {
      if (!socketRef.current || socketRef.current.readyState !== WebSocket.OPEN) return;
      const payload: Record<string, unknown> = { type: "config-updated", ...update };
      socketRef.current.send(JSON.stringify(payload));
      pushFrame("outbound", "config-updated", payload);
      const parts: string[] = [];
      if (update.transcriptionProvider) parts.push(`STT → ${update.transcriptionProvider}`);
      if (update.ttsProvider) parts.push(`TTS → ${update.ttsProvider}`);
      if (update.language) parts.push(`language → ${update.language}`);
      setMessages((prev) => [
        ...prev,
        {
          id: `cfg_${Date.now()}_${Math.random().toString(16).slice(2, 6)}`,
          role: "system",
          text: `Relay config-updated sent (${parts.join(", ")}).`,
        },
      ]);
    },
    [pushFrame],
  );

  const sendDtmf = useCallback(
    (digit: string) => {
      if (!socketRef.current || socketRef.current.readyState !== WebSocket.OPEN) return;
      const wasStreaming = streamingRef.current;
      assistantTextRef.current = "";
      spokenBufferRef.current = "";
      updateStreaming(false);
      updateCanInterrupt(false);
      const payload = { type: "dtmf", digit };
      socketRef.current.send(JSON.stringify(payload));
      pushFrame("outbound", "dtmf", payload);
      setMessages((prev) => {
        const next = [...prev];
        const tail = next[next.length - 1];
        if (wasStreaming && tail && tail.role === "assistant" && tail.streaming) {
          next[next.length - 1] = { ...tail, streaming: false, interrupted: true };
        }
        next.push({
          id: `d_${Date.now()}_${digit}_${Math.random().toString(16).slice(2, 6)}`,
          role: "user",
          text: `[DTMF ${digit}]`,
        });
        return next;
      });
    },
    [pushFrame, updateCanInterrupt, updateStreaming],
  );

  const sendInterrupt = useCallback(
    (utteranceOverride?: string, options?: { allowPlaybackInterrupt?: boolean }) => {
      if (
        (!canInterruptRef.current && !options?.allowPlaybackInterrupt) ||
        !socketRef.current ||
        socketRef.current.readyState !== WebSocket.OPEN
      ) {
        return;
      }
      const heard =
        utteranceOverride !== undefined
          ? utteranceOverride.trim()
          : assistantTextRef.current.trim().split(/\s+/).slice(0, 6).join(" ") || "";
      const payload = {
        type: "interrupt",
        utteranceUntilInterrupt: heard,
        durationUntilInterruptMs: 420,
      };
      socketRef.current.send(JSON.stringify(payload));
      pushFrame("outbound", "interrupt", payload);
      updateStreaming(false);
      updateCanInterrupt(false);
      assistantTextRef.current = "";
      spokenBufferRef.current = "";
      setMessages((prev) => {
        const tail = prev[prev.length - 1];
        if (tail && tail.role === "assistant") {
          return [
            ...prev.slice(0, -1),
            {
              ...tail,
              text: utteranceOverride !== undefined ? heard : heard || tail.text,
              streaming: false,
              interrupted: true,
            },
          ];
        }
        return prev;
      });
    },
    [pushFrame, updateCanInterrupt, updateStreaming],
  );

  return {
    connected,
    streaming,
    canInterrupt,
    callSid,
    messages,
    frames,
    error,
    handoffData,
    startCall,
    disconnect,
    sendPrompt,
    sendConfigUpdate,
    sendDtmf,
    sendInterrupt,
  };
}
