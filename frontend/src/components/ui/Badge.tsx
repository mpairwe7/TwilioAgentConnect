import type { ReactNode } from "react";

export type BadgeTone = "neutral" | "accent" | "ok" | "warn" | "danger";

interface BadgeProps {
  tone?: BadgeTone;
  mono?: boolean;
  className?: string;
  children: ReactNode;
}

export function Badge({ tone = "neutral", mono = false, className = "", children }: BadgeProps) {
  return (
    <span
      data-tone={tone}
      className={`ops-badge ops-badge-${tone}${mono ? " font-mono-tech" : ""}${className ? ` ${className}` : ""}`}
    >
      {children}
    </span>
  );
}
