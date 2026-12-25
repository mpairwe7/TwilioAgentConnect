# Aegis Voice — Visual Design System

## Surface Mode
**Operate** — precision operations workbench where scanability, calm authority, deterministic state clarity, and tabular numerical legibility take priority over ornament.

## 3-Layer W3C DTCG Token Architecture
Declared in machine-readable W3C Design Tokens Community Group (DTCG) format at [frontend/src/design-system/tokens.json](frontend/src/design-system/tokens.json) and mirrored in [frontend/src/app/globals.css](frontend/src/app/globals.css):
1. **Primitives** (`--p-*`): slate, ink, cobalt, emerald, amber, and crimson scales with exact sRGB hex baselines plus `@supports (color: oklch(...))` progressive enhancement for perceptually uniform gamut fidelity. Zero raw hex literals exist outside `:root` primitive declarations.
2. **Semantic** (`--bg-*`, `--border-rule`, `--border-control`, `--border-strong`, `--accent-border-control`, `--warn-border-control`, `--danger-border-control`, `--text-*`, `--accent*`, `--ok*`, `--warn*`, `--danger*`, `--ring-focus`): separate theme mappings for light, dark, and `@media (prefers-contrast: more)`.
3. **Component** (`--btn-*`, `--input-*`, `--dialog-*`, `--ops-radius-*`): consumed by `@layer components` classes (`.ops-btn-*`, `.ops-nav-btn`, `.ops-tab-btn`, `.ops-preset-btn`, `.ops-row-btn`, `.ops-chip-btn`, `.ops-touch-target`, `.ops-input`, `.ops-badge-*`, `.ops-alert-*`, `.ops-dialog`, `.ops-virtual-item`, `.wf-seg-*`, `.wf-marker`) and shared primitives (`Badge`, `ModalDialog`, `ConfirmDialog`, `ShortcutsDialog`, `useClipboardFeedback`).

### Verified Contrast Matrix (WCAG 2.2 AA & AAA)
- **Light default** (`#F7F8FA` canvas, `#FFFFFF` surface, `#EEF1F5` rail):
  - Text: primary `#0F172A` (`17.85:1`), secondary `#475569` (`7.58:1`), muted `#526071` (`5.67:1` rail, `6.42:1` surface).
  - Semantic accents: cobalt `#1D4ED8` (`6.16:1` tint, `6.70:1` white-on-fill), emerald `#065F46` (`7.29:1` tint, `7.68:1` surface, `5.94:1` active), amber `#92400E` (`6.84:1` tint), crimson `#B91C1C` (`5.91:1` tint; active `#991B1B` on `#FEE2E2` `6.80:1`).
  - Interactive control boundaries (**WCAG 2.2 SC 1.4.11 >=3:1**): `--border-control` `#768394` (`3.86:1` surface, `3.63:1` canvas, `3.40:1` rail), `--btn-danger-border` `#B91C1C` (`6.47:1` surface), `--warn-border-control` `#92400E` (`7.09:1` surface).
- **Dark operations theme** (`#0E1117` canvas, `#161B22` surface, `#11161D` rail):
  - Text: primary `#F1F5F9` (`15.79:1`), secondary `#94A3B8` (`6.75:1`), muted `#8EA0B8` (`6.48:1` surface, `6.81:1` rail).
  - Semantic accents: cobalt `#93C5FD` (`8.15:1` tint, `#2563EB` fill `5.17:1` white text), emerald `#34D399` (`8.21:1`), amber `#FBBF24` (`9.83:1`), crimson `#F87171` (`6.42:1`; active `#FCA5A5` on `#450A0A` `8.51:1`).
  - Interactive control boundaries (**SC 1.4.11**): `--border-control` `#64748B` (`3.63:1` surface, `3.82:1` rail), `--btn-danger-border` `#F87171` (`6.25:1` surface), `--warn-border-control` `#FBBF24` (`10.36:1` surface), `--accent-border-control` `#60A5FA` (`5.78:1` tint).
  - Persisted synchronously before first paint from `localStorage` (`aegis-theme`) or `prefers-color-scheme`, syncing `color-scheme` and `<meta name="theme-color">` from `tokens.json`.
- **High-contrast (`@media (prefers-contrast: more)`) — AAA >=7.29:1 across all text, buttons & semantic accents**:
  - Light: `#065F46` ok (`7.29:1`), `#78350F` warn (`8.75:1`), `#991B1B` danger (`7.60:1`, active bg `#FEF2F2`), `#1E40AF` accent (`8.01:1` tint, `8.72:1` white-on-fill), `#334155` muted (`9.14:1` rail).
  - Dark: `#6EE7B7` ok (`10.36:1`), `#FCD34D` warn (`11.38:1`), `#FCA5A5` danger (`9.36:1`, active `8.51:1`), `#BFDBFE` accent text (`10.34:1`), `#1E40AF` accent fill (`8.72:1` white-on-fill), `#CBD5E1` muted (`10.27:1` hover).

## Typography & Zero-CLS Font Loading
- UI & Transcripts: `Public Sans` (`400`, `500`, `600`, `700`) with `@font-face` metric-adjusted fallback (`Public Sans Fallback`, `size-adjust: 101.5%`).
- Telemetry & Wire Data Only: `JetBrains Mono` (`400`, `500`, `600`) with `JetBrains Mono Fallback` and `font-variant-numeric: tabular-nums`.
- Minimum UI badge font size is `11px` (`0.6875rem`). Inputs/selects use `16px` on touch/mobile viewports to prevent iOS Safari zoom-on-focus and tighten to `13px` (`0.8125rem`) on `@media (min-width: 768px) and (pointer: fine)`.

## Layout, Accessibility, Resilience & Print Standards (Dec 2026)
- **Single-scroll workspace shell**: `lg:h-dvh lg:overflow-hidden` with flex `min-h-0` panes (`CallRoster`, center workbench, `ContextInspector` capped at `lg:max-h-[38dvh]` below `xl` and `xl:w-[424px]` on desktop so all 4 tabs fit without scrolling, `HandoffDesk`, `CallSimulator`, `EvalLab`). `OpsSlaBar` TwiML panel caps at `max-h-[40dvh]`.
- **Mobile ergonomics**: full `env(safe-area-inset-*)` clearance on header, skip link, and fixed bottom navigation (`<md`); responsive `scroll-padding-top` (`120px` mobile, `104px` `md`, `64px` `xl`) and `scroll-padding-bottom` (**SC 2.4.11**); `scrollbar-gutter: stable`; `CallSimulator` APG `tablist` switcher (`Controls` / `Conversation` / `Frames`) below `xl` with `aria-controls`, single non-duplicated demo banner, and always-visible error banners; horizontal quick-prompt strip on `<md`; `TopBar` keeps a single 52px row at `1280px` (`TAC` badge shown at `2xl:`); `HandoffDesk` mobile queue cap (`max-h-[36dvh]`) + `break-all` room names.
- **Destructive-action safety (`ModalDialog` + `<dialog role="alertdialog">`)**: `Drain node` (entering 503 mode) and `Force Handoff` require explicit confirmation with initial focus on **Cancel**, backdrop pointer-down/up gating (ignoring inner padding clicks, scrollbars, and drag-outs), IME-safe `Escape` handling, global shortcut suppression while modal, reset on 401/sign-out, and guaranteed `isConnected` focus restoration in effect cleanup.
- **Assistive tech & keyboard**: `ShortcutsDialog` (`?` key + header button), W3C APG tabs (`ArrowLeft`/`ArrowRight`/`Home`/`End`), `tabIndex={0}` + `aria-label` on scrollable `<pre>` blocks, semantic `<dl>` KPI strips (`OpsSlaBar`, `EvalLab`), `<ol role="log">` smart auto-scroll transcript (`CallSimulator`), non-hover latency breakdowns (`LatencyWaterfall`), visible non-motion voice status badge (`Listening`/`Speaking`), offline network banner, and shared `useClipboardFeedback` alerts across `OpsSlaBar`, `ContextInspector`, and `HandoffDesk`.
- **Performance & Print**: `memo` across all 10 top-level workbench components, `data-active` CSS selectors so hover/active states always fire cleanly, `content-visibility: auto` (`.ops-virtual-item`) for long lists, disabled stale `Force Handoff` + dimmed `ContextInspector` during call switches (with full-contrast status banner outside the dimmed wrapper), `EvalLab` follow-latest run tracking, `@media (pointer: coarse)` / `@media (prefers-reduced-motion: reduce)` / `@media (forced-colors: active)` layered in `@layer utilities` so they cleanly beat Tailwind utilities, and `@media print` resetting all dark-mode tint/border tokens and expanding all `<pre>`/`max-h-*`/scroll containers.
