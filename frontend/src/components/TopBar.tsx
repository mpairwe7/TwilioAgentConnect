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
  showSignOut?: boolean;
  onSignOut?: () => void;
}

const NAV_ITEMS: Array<{ id: ActiveTab; label: string; shortLabel: string; icon: typeof Activity }> = [
  { id: "ops", label: "Live Operations", shortLabel: "Ops", icon: Activity },
  { id: "handoffs", label: "Handoff Queue", shortLabel: "Handoffs", icon: UserCheck },
  { id: "simulator", label: "Call Simulator", shortLabel: "Simulator", icon: PhoneCall },
  { id: "evals", label: "Eval Lab", shortLabel: "Evals", icon: FlaskConical },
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
  showSignOut = false,
  onSignOut,
}: TopBarProps) {
  const draining = status?.draining ?? false;

  return (
    <>
      <header
        className="sticky top-0 z-30 w-full border-b"
        style={{
          backgroundColor: "var(--bg-surface)",
          borderColor: "var(--border-rule)",
        }}
      >
        <div className="flex min-h-[52px] w-full flex-wrap items-center justify-between gap-2 px-3 py-1.5 sm:px-4 xl:flex-nowrap xl:gap-4 xl:py-0">
          <div className="flex min-w-0 items-center gap-4 lg:gap-5">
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

            <nav className="hidden items-center gap-1 md:flex" aria-label="Primary sections">
              {NAV_ITEMS.map((item, idx) => {
                const Icon = item.icon;
                const active = activeTab === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => onTabChange(item.id)}
                    aria-current={active ? "page" : undefined}
                    aria-keyshortcuts={`Alt+${idx + 1}`}
                    className="ops-transition ops-touch-target ops-row-btn flex shrink-0 items-center gap-1.5 rounded-[6px] border px-2.5 py-1.5 text-[13px] font-medium whitespace-nowrap"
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
                        aria-label={`${queuedHandoffs} queued`}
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

          <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
            <span
              className="font-mono-tech hidden items-center gap-1.5 rounded-[6px] border px-2 py-1 text-[11px] font-medium whitespace-nowrap xl:inline-flex"
              style={{
                backgroundColor: "var(--bg-rail)",
                borderColor: "var(--border-rule)",
                color: "var(--text-secondary)",
              }}
            >
              <span>TAC {status?.tac_sdk_version ?? "—"}</span>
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
              <span className="hidden sm:inline">{opsConnected ? "Live feed" : "Reconnecting"}</span>
              <span className="sr-only sm:hidden">
                {opsConnected ? "Live telemetry connected" : "Telemetry reconnecting"}
              </span>
            </span>

            <button
              type="button"
              disabled={drainBusy || !status}
              aria-pressed={draining}
              onClick={onToggleDrain}
              className={`ops-transition ops-touch-target inline-flex items-center gap-1.5 rounded-[6px] px-2.5 py-1 text-[12px] font-medium whitespace-nowrap disabled:cursor-not-allowed disabled:opacity-50 ${
                draining ? "ops-btn-danger" : "ops-btn-secondary"
              }`}
            >
              <Power className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
              <span className="hidden sm:inline">
                {draining ? "Draining (503)" : "Drain node"}
              </span>
              <span className="sm:hidden">{draining ? "Draining" : "Drain"}</span>
            </button>

            {showSignOut && onSignOut && (
              <button
                type="button"
                onClick={onSignOut}
                className="ops-transition ops-touch-target ops-btn-secondary inline-flex items-center rounded-[6px] px-2.5 py-1 text-[12px] font-medium whitespace-nowrap"
              >
                Sign out
              </button>
            )}

            <button
              type="button"
              onClick={onToggleTheme}
              aria-label={theme === "light" ? "Switch to dark theme" : "Switch to light theme"}
              className="ops-transition ops-touch-target ops-btn-secondary inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-[6px]"
              style={{ color: "var(--text-secondary)" }}
            >
              {theme === "light" ? (
                <Moon className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
              ) : (
                <Sun className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
              )}
            </button>
          </div>
        </div>
      </header>

      <nav
        aria-label="Mobile sections"
        className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-4 border-t px-1 pt-1 pb-[max(0.375rem,env(safe-area-inset-bottom))] md:hidden"
        style={{
          backgroundColor: "var(--bg-surface)",
          borderColor: "var(--border-rule)",
        }}
      >
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = activeTab === item.id;
          return (
            <button
              key={`mob-${item.id}`}
              type="button"
              onClick={() => onTabChange(item.id)}
              aria-current={active ? "page" : undefined}
              className="ops-transition relative flex min-h-[44px] flex-col items-center justify-center gap-0.5 rounded-[6px] px-1 py-1 text-[11px] font-medium"
              style={{
                backgroundColor: active ? "var(--accent-tint)" : "transparent",
                color: active ? "var(--accent-text)" : "var(--text-secondary)",
              }}
            >
              <Icon className="h-4 w-4" strokeWidth={1.6} aria-hidden="true" />
              <span>{item.shortLabel}</span>
              {item.id === "handoffs" && queuedHandoffs > 0 && (
                <span
                  aria-label={`${queuedHandoffs} queued`}
                  className="font-mono-tech absolute top-1 right-2 inline-flex h-[16px] min-w-[16px] items-center justify-center rounded-full px-1 text-[10px] font-semibold"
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
    </>
  );
}
