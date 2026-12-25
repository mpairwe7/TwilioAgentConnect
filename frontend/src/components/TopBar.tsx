"use client";

import { memo } from "react";
import {
  Activity,
  FlaskConical,
  Keyboard,
  Moon,
  PhoneCall,
  Power,
  ShieldCheck,
  Sun,
  UserCheck,
  Wifi,
  WifiOff,
} from "lucide-react";
import { Badge } from "@/components/ui/Badge";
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
  onOpenShortcuts?: () => void;
}

const NAV_ITEMS: Array<{ id: ActiveTab; label: string; shortLabel: string; icon: typeof Activity }> = [
  { id: "ops", label: "Live Operations", shortLabel: "Ops", icon: Activity },
  { id: "handoffs", label: "Handoff Queue", shortLabel: "Handoffs", icon: UserCheck },
  { id: "simulator", label: "Call Simulator", shortLabel: "Simulator", icon: PhoneCall },
  { id: "evals", label: "Eval Lab", shortLabel: "Evals", icon: FlaskConical },
];

export const TopBar = memo(function TopBar({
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
  onOpenShortcuts,
}: TopBarProps) {
  const draining = status?.draining ?? false;

  return (
    <>
      <header className="ops-surface ops-no-print sticky top-0 z-30 w-full shrink-0 border-b pt-[env(safe-area-inset-top)]">
        <div className="flex min-h-[52px] w-full flex-wrap items-center justify-between gap-2 py-1.5 pr-[max(0.75rem,env(safe-area-inset-right))] pl-[max(0.75rem,env(safe-area-inset-left))] sm:pr-[max(1rem,env(safe-area-inset-right))] sm:pl-[max(1rem,env(safe-area-inset-left))] xl:flex-nowrap xl:gap-4 xl:py-0">
          <div className="flex min-w-0 items-center gap-4 lg:gap-5">
            <div className="flex shrink-0 items-center gap-2">
              <div
                className="flex h-7 w-7 items-center justify-center rounded-[6px] border"
                style={{
                  backgroundColor: "var(--accent-tint)",
                  borderColor: "var(--accent-border-control)",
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
                    data-active={active}
                    className="ops-transition ops-touch-target ops-nav-btn flex shrink-0 items-center gap-1.5 rounded-[6px] px-2.5 py-1.5 text-[13px] font-medium whitespace-nowrap"
                  >
                    <Icon className="h-3.5 w-3.5" strokeWidth={1.5} aria-hidden="true" />
                    <span>{item.label}</span>
                    {item.id === "handoffs" && queuedHandoffs > 0 && (
                      <Badge tone="warn" mono className="ml-0.5 rounded-full px-1.5 py-0">
                        {queuedHandoffs}
                        <span className="sr-only"> queued</span>
                      </Badge>
                    )}
                  </button>
                );
              })}
            </nav>
          </div>

          <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
            <Badge tone="neutral" mono className="hidden px-2 py-1 2xl:inline-flex">
              <span>TAC {status?.tac_sdk_version ?? "—"}</span>
              <span aria-hidden="true">·</span>
              <span>{status?.tac_mode === "live_tac" ? "Live" : "Simulator"}</span>
            </Badge>

            <Badge tone="neutral" mono className="px-2 py-1">
              {status?.region ?? "us1"} · {status?.active_calls ?? 0} active
            </Badge>

            <Badge
              tone={opsConnected ? "ok" : "danger"}
              className="px-2 py-1"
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
            </Badge>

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

            {onOpenShortcuts && (
              <button
                type="button"
                onClick={onOpenShortcuts}
                aria-label="Keyboard shortcuts and system info"
                aria-haspopup="dialog"
                className="ops-transition ops-touch-target ops-btn-secondary inline-flex min-h-8 min-w-8 shrink-0 items-center justify-center rounded-[6px]"
                style={{ color: "var(--text-secondary)" }}
              >
                <Keyboard className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
              </button>
            )}

            <button
              type="button"
              onClick={onToggleTheme}
              aria-label={theme === "light" ? "Switch to dark theme" : "Switch to light theme"}
              className="ops-transition ops-touch-target ops-btn-secondary inline-flex min-h-8 min-w-8 shrink-0 items-center justify-center rounded-[6px]"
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
        className="ops-surface ops-no-print fixed inset-x-0 bottom-0 z-30 grid grid-cols-4 border-t pt-1 pr-[max(0.25rem,env(safe-area-inset-right))] pb-[max(0.375rem,env(safe-area-inset-bottom))] pl-[max(0.25rem,env(safe-area-inset-left))] md:hidden"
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
              data-active={active}
              className="ops-transition ops-nav-btn relative flex min-h-[44px] flex-col items-center justify-center gap-0.5 rounded-[6px] px-1 py-1 text-[11px] font-medium"
            >
              <Icon className="h-4 w-4" strokeWidth={1.6} aria-hidden="true" />
              <span>{item.shortLabel}</span>
              {item.id === "handoffs" && queuedHandoffs > 0 && (
                <Badge
                  tone="warn"
                  mono
                  className="absolute top-0.5 right-1 rounded-full px-1 py-0"
                >
                  {queuedHandoffs}
                  <span className="sr-only"> queued</span>
                </Badge>
              )}
            </button>
          );
        })}
      </nav>
    </>
  );
});
