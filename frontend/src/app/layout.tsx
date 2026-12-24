import type { Metadata, Viewport } from "next";
import "./globals.css";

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
    { media: "(prefers-color-scheme: light)", color: "#f7f8fa" },
    { media: "(prefers-color-scheme: dark)", color: "#0e1117" },
  ],
};

const THEME_INIT_SCRIPT = `(function(){var s=null;try{s=localStorage.getItem('aegis-theme');}catch(e){}var t=(s==='dark'||s==='light')?s:'light';if(t!=='dark'&&s!=='light'){try{if(window.matchMedia('(prefers-color-scheme: dark)').matches){t='dark';}}catch(e){}}document.documentElement.dataset.theme=t;var c=t==='dark'?'#0e1117':'#f7f8fa';var metas=document.querySelectorAll('meta[name="theme-color"]');if(metas.length>0){for(var i=0;i<metas.length;i++){metas[i].setAttribute('content',c);}}else if(document.head){var m=document.createElement('meta');m.name='theme-color';m.content=c;document.head.appendChild(m);}})();`;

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
