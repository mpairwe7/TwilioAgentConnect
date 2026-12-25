import type { Metadata, Viewport } from "next";
import tokens from "@/design-system/tokens.json";
import "./globals.css";

const LIGHT_CANVAS = tokens.primitive.color["slate-50"].$value;
const DARK_CANVAS = tokens.primitive.color["slate-950"].$value;

export const metadata: Metadata = {
  title: "Aegis Voice — Twilio Agent Connect Command Center",
  description:
    "Live voice operations, deterministic guardrail telemetry, warm-handoff triage, ConversationRelay call simulation, and golden evaluation workbench.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: LIGHT_CANVAS },
    { media: "(prefers-color-scheme: dark)", color: DARK_CANVAS },
  ],
};

const THEME_INIT_SCRIPT = `(function(){var s=null;try{s=localStorage.getItem('aegis-theme');}catch(e){}var t=(s==='dark'||s==='light')?s:null;if(!t){t='light';try{if(window.matchMedia('(prefers-color-scheme: dark)').matches){t='dark';}}catch(e){}}document.documentElement.dataset.theme=t;var c=t==='dark'?'${DARK_CANVAS}':'${LIGHT_CANVAS}';var metas=document.querySelectorAll('meta[name="theme-color"]');if(metas.length>0){for(var i=0;i<metas.length;i++){metas[i].setAttribute('content',c);}}else if(document.head){var m=document.createElement('meta');m.name='theme-color';m.content=c;document.head.appendChild(m);}})();`;

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          rel="stylesheet"
          href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600&family=Public+Sans:wght@400;500;600;700&display=swap"
        />
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body className="min-h-dvh antialiased">{children}</body>
    </html>
  );
}
