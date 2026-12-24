import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Aegis Voice — Twilio Agent Connect Command Center",
  description:
    "Live voice operations, deterministic guardrail telemetry, warm-handoff triage, ConversationRelay call simulation, and golden evaluation workbench.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
