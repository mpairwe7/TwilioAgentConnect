# Aegis Voice — Visual Design System

## Surface Mode
**Operate** — precision operations workbench where scanability, calm authority, deterministic state clarity, and tabular numerical legibility take priority over ornament.

## Token Architecture
CSS custom property tokens declared in [frontend/src/app/globals.css](frontend/src/app/globals.css):
1. **Primitives** (`--p-*`): slate, ink, cobalt, emerald, amber, crimson steps.
2. **Semantic** (`--bg-*`, `--border-*`, `--text-*`, `--accent*`, `--ok*`, `--warn*`, `--danger*`, `--ring-focus`).
3. **Component classes** (`.ops-btn-primary`, `.ops-btn-secondary`, `.ops-btn-danger`, `.ops-row-btn`, `.ops-chip-btn`, `.ops-touch-target`, `.wf-seg-*`, `.wf-marker`).

### Light Default (Operations Floor)
- Canvas: `#F7F8FA`
- Primary Panel Surface: `#FFFFFF`
- Secondary Rail / Toolbar Surface: `#EEF1F5`
- Structural Rule / Border: `#D8DFE8` (`--border-strong`: `#94A3B8`)
- Subtle Hover / Active Surfaces: `#E5EAF0` / `#DBE3EE`
- Primary Text: `#0F172A`
- Secondary Text: `#475569`
- Muted Text: `#526071` (`5.67:1` on rail, `6.42:1` on surface — WCAG 2.2 AA `>=4.5:1`)

### Dark Operations Theme (Persisted, No-Flash Init)
- Canvas: `#0E1117`
- Primary Panel Surface: `#161B22`
- Secondary Rail / Toolbar Surface: `#11161D`
- Structural Rule / Border: `#2A3340` (`--border-strong`: `#64748B`)
- Subtle Hover / Active Surfaces: `#1E2631` / `#273241`
- Primary Text: `#F1F5F9`
- Secondary Text: `#94A3B8`
- Muted Text: `#8EA0B8` (`5.72:1` on hover, `6.48:1` on surface — WCAG 2.2 AA `>=4.5:1`)
- Initialized synchronously before first paint from `localStorage` (`aegis-theme`) or `prefers-color-scheme` (with separate `try/catch` guards so storage failures still fall back to system preference); toggles persist directly inside the click handler (avoiding mount-effect light flash), with matching `color-scheme` and dynamic `<meta name="theme-color">` sync on init and toggle.

### Semantic Accents (State Indicators & Primary Action Only)
- Cobalt (Primary Action / Active Selection): `#1D4ED8` (dark mode `#93C5FD` text / `#2563EB` fill, `#1D4ED8` hover/active keeping `6.70:1` contrast with white text)
- Emerald (Verified / Pass / Within `<500 ms` Budget): `#047857` (tint `#ECFDF5`)
- Amber (Warning `500–700 ms` / Handoff Pending / Filler Active): `#92400E` (light mode, `>=4.5:1` on rail/hover/active/tint) / `#FBBF24` (dark mode)
- Crimson (Blocked / `POLICY_DENIED` / Timeout / `>700 ms` / Drain): `#B91C1C` (tint `#FEF2F2`; active states use `--danger-active-bg`/`--danger-active-text`: light `#991B1B` on `#FEE2E2` `6.80:1`, dark `#FCA5A5` on `#450A0A` `8.51:1`)

## Typography
- UI & Transcripts: `Public Sans` (`400`, `500`, `600`, `700`) loaded via `<link rel="preconnect">` + `<link rel="stylesheet" ... display=swap>` in [frontend/src/app/layout.tsx](frontend/src/app/layout.tsx) (avoiding CSS `@import` chaining and Next.js 15.5.31 `next/font/google` build error).
- Technical Telemetry & Wire Data Only: `JetBrains Mono` (`400`, `500`, `600`) with `font-variant-numeric: tabular-nums` strictly for Call SIDs, millisecond timings, DTMF digits, and JSON protocol frames.
- Scale: fixed rem steps (`0.75rem`, `0.8125rem`, `0.875rem`, `1rem`, `1.125rem`, `1.25rem`). Prose constrained to `65–75ch`.

## Layout, Accessibility & Adaptability Standards (Dec 2026 / WCAG 2.2 AA)
- Dynamic viewport sizing (`100dvh`, `viewport-fit: cover`) across desktop and mobile browsers.
- Structural workspace: sticky top bar (`min-h-[52px]`, wrapping cleanly below `xl`, showing active calls, telemetry status, single drain toggle button, optional `Sign out`, and theme toggle at every breakpoint), left call roster (`280px` desktop, scroll-body `max-h-[38dvh]` mobile so headers/filters never hide call rows on short touch viewports), fluid center workbench with CSS `@container` queries (`@2xl:grid-cols-4` on `GuardrailStepper`), right context inspector (`360px` wide desktop with scrollable tablist).
- Mobile thumb-zone bottom navigation bar (`<md`) with `env(safe-area-inset-bottom)` clearance and `44px+` touch targets.
- Pointer-adaptive targets: `min-height: 28px` on fine pointer (exceeds WCAG 2.2 SC 2.5.8 `24x24px`) and `min-height/width: 44px` on `@media (pointer: coarse)`.
- Focus hygiene: `2px` Cobalt `:focus-visible` ring (preserved over active `[aria-current]`/`[aria-selected]` outlines in forced-colors mode), `scroll-padding-top: 64px` (SC 2.4.11 *Focus Not Obscured*), Skip-to-main-content link targeting focusable `<main id="main-content" tabIndex={-1}>`, single active `<main>` landmark, `Alt+1..4` (`event.code`) shortcuts with `aria-keyshortcuts`.
- Assistive technology: W3C APG Tabs (`ArrowLeft`/`ArrowRight`/`Home`/`End`, `aria-controls`, `aria-labelledby`, `role="tabpanel"`), visible drain toggle label (`Drain node` / `Draining (503)`) without overriding `aria-label` (WCAG 2.5.3 *Label in Name*) paired with `aria-pressed`, `aria-expanded` on disclosures, distinct icons (`CheckCircle2` / `CircleDot` / `Lock`) + `aria-current="step"` + screen-reader status labels in `GuardrailStepper`, `aria-live="polite"` for discrete operator announcements (including unique eval `run_id` values and post-reconnect sync confirmations).
- Adaptive system preferences: `@media (prefers-contrast: more)`, `@media (forced-colors: active)` (distinct solid/dashed/dotted borders for `LatencyWaterfall` segments), and `@media (prefers-reduced-motion: reduce)`.
- Craft floor: zero eyebrows/kickers, zero numbered section prefixes, zero nested cards, zero decorative gradients/blur, uniform `lucide-react` `1.5px` stroke icons.
