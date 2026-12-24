"use client";

import {
  Activity,
  FlaskConical,
  Moon,
  PhoneCall,
  Power,
  ShieldCheck,
  Sun,
  UserCheck,
  Wifi,
  WifiOff,
} from "lucide-react";
import type { SystemStatus } from "@/lib/types";

export type ActiveTab = "ops" | "handoffs" | "simulator" | "evals";

interface TopBarProps {
  activeTab: ActiveTab;
  onTabChange: (tab: ActiveTab) => void;
  status: SystemStatus | null;
  opsConnected: boolean;
  queuedHandoffs: number;
  theme: "light" | "dark";
  onToggleTheme: () => void;
  drainBusy: boolean;
  onToggleDrain: () => void;
}

const NAV_ITEMS: Array<{ id: ActiveTab; label: string; icon: typeof Activity }> = [
  { id: "ops", label: "Live Operations", icon: Activity },
  { id: "handoffs", label: "Handoff Queue", icon: UserCheck },
  { id: "simulator", label: "Call Simulator", icon: PhoneCall },
  { id: "evals", label: "Eval Lab", icon: FlaskConical },
];

export function TopBar({
  activeTab,
  onTabChange,
  status,
  opsConnected,
  queuedHandoffs,
  theme,
  onToggleTheme,
  drainBusy,
  onToggleDrain,
}: TopBarProps) {
  const draining = status?.draining ?? false;

  return (
    <header
      className="sticky top-0 z-30 flex h-[52px] w-full items-center justify-between gap-4 border-b px-4"
      style={{
        backgroundColor: "var(--bg-surface)",
        borderColor: "var(--border-rule)",
      }}
    >
      <div className="flex min-w-0 items-center gap-5">
        <div className="flex shrink-0 items-center gap-2">
          <div
            className="flex h-7 w-7 items-center justify-center rounded-[6px] border"
            style={{
              backgroundColor: "var(--accent-tint)",
              borderColor: "var(--accent)",
              color: "var(--accent-text)",
            }}
          >
            <ShieldCheck className="h-4 w-4" strokeWidth={1.6} aria-hidden="true" />
          </div>
          <span className="text-[15px] font-semibold tracking-tight whitespace-nowrap">
            Aegis Voice
          </span>
        </div>

        <nav className="flex items-center gap-1 overflow-x-auto" aria-label="Primary sections">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onTabChange(item.id)}
                aria-current={active ? "page" : undefined}
                className="ops-transition flex shrink-0 items-center gap-1.5 rounded-[6px] border px-2.5 py-1.5 text-[13px] font-medium whitespace-nowrap"
                style={{
                  backgroundColor: active ? "var(--accent-tint)" : "transparent",
                  borderColor: active ? "var(--accent)" : "transparent",
                  color: active ? "var(--accent-text)" : "var(--text-secondary)",
                }}
              >
                <Icon className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                <span>{item.label}</span>
                {item.id === "handoffs" && queuedHandoffs > 0 && (
                  <span
                    className="font-mono-tech ml-0.5 inline-flex h-[18px] min-w-[18px] items-center justify-center rounded-full px-1 text-[11px] font-semibold"
                    style={{
                      backgroundColor: "var(--warn-tint)",
                      color: "var(--warn)",
                      border: "1px solid var(--warn-border)",
                    }}
                  >
                    {queuedHandoffs}
                  </span>
                )}
              </button>
            );
          })}
        </nav>
      </div>

      <div className="hidden items-center gap-2 lg:flex">
        <span
          className="font-mono-tech inline-flex items-center gap-1.5 rounded-[6px] border px-2 py-1 text-[11px] font-medium whitespace-nowrap"
          style={{
            backgroundColor: "var(--bg-rail)",
            borderColor: "var(--border-rule)",
            color: "var(--text-secondary)",
          }}
        >
          <span>TAC {status?.tac_sdk_version ?? "2.8.0"}</span>
          <span aria-hidden="true">·</span>
          <span>{status?.tac_mode === "live_tac" ? "Live" : "Simulator"}</span>
        </span>

        <span
          className="font-mono-tech inline-flex items-center rounded-[6px] border px-2 py-1 text-[11px] font-medium whitespace-nowrap"
          style={{
            backgroundColor: "var(--bg-rail)",
            borderColor: "var(--border-rule)",
            color: "var(--text-secondary)",
          }}
        >
          {status?.region ?? "us1"} · {status?.active_calls ?? 0} active
        </span>

        <span
          className="inline-flex items-center gap-1 rounded-[6px] border px-2 py-1 text-[11px] font-medium whitespace-nowrap"
          style={{
            backgroundColor: opsConnected ? "var(--ok-tint)" : "var(--danger-tint)",
            borderColor: opsConnected ? "var(--ok-border)" : "var(--danger-border)",
            color: opsConnected ? "var(--ok)" : "var(--danger)",
          }}
          title={opsConnected ? "Live telemetry WebSocket connected" : "Telemetry reconnecting"}
        >
          {opsConnected ? (
            <Wifi className="h-3 w-3" strokeWidth={1.6} aria-hidden="true" />
          ) : (
            <WifiOff className="h-3 w-3" strokeWidth={1.6} aria-hidden="true" />
          )}
          <span>{opsConnected ? "Live feed" : "Reconnecting"}</span>
        </span>

        <button
          type="button"
          disabled={drainBusy || !status}
          onClick={onToggleDrain}
          className="ops-transition inline-flex items-center gap-1.5 rounded-[6px] border px-2.5 py-1 text-[12px] font-medium whitespace-nowrap disabled:cursor-not-allowed disabled:opacity-50"
          style={{
            backgroundColor: draining ? "var(--danger-tint)" : "var(--bg-surface)",
            borderColor: draining ? "var(--danger-border)" : "var(--border-rule)",
            color: draining ? "var(--danger)" : "var(--text-primary)",
          }}
        >
          <Power className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
          <span>{draining ? "Draining (503)" : "Drain node"}</span>
        </button>

        <button
          type="button"
          onClick={onToggleTheme}
          aria-label={theme === "light" ? "Switch to dark theme" : "Switch to light theme"}
          className="ops-transition inline-flex h-8 w-8 items-center justify-center rounded-[6px] border"
          style={{
            backgroundColor: "var(--bg-surface)",
            borderColor: "var(--border-rule)",
            color: "var(--text-secondary)",
          }}
        >
          {theme === "light" ? (
            <Moon className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
          ) : (
            <Sun className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
          )}
        </button>
      </div>

      <button
        type="button"
        onClick={onToggleTheme}
        aria-label={theme === "light" ? "Switch to dark theme" : "Switch to light theme"}
        className="ops-transition inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-[6px] border lg:hidden"
        style={{
          backgroundColor: "var(--bg-surface)",
          borderColor: "var(--border-rule)",
          color: "var(--text-secondary)",
        }}
      >
        {theme === "light" ? (
          <Moon className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
        ) : (
          <Sun className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
        )}
      </button>
    </header>
  );
}
