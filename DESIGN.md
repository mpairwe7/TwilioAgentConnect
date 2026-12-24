# Aegis Voice — Visual Design System

## Surface Mode
**Operate** — precision operations workbench where scanability, calm authority, deterministic state clarity, and tabular numerical legibility take priority over ornament.

## Color Tokens

### Light Default (Operations Floor)
- Canvas: `#F7F8FA`
- Primary Panel Surface: `#FFFFFF`
- Secondary Rail / Toolbar Surface: `#EEF1F5`
- Structural Rule / Border: `#D8DFE8`
- Subtle Hover Surface: `#E5EAF0`
- Primary Text: `#0F172A`
- Secondary Text: `#475569`
- Muted Text: `#64748B`

### Dark Operations Theme (Toggleable)
- Canvas: `#0E1117`
- Primary Panel Surface: `#161B22`
- Secondary Rail / Toolbar Surface: `#11161D`
- Structural Rule / Border: `#2A3340`
- Subtle Hover Surface: `#1E2631`
- Primary Text: `#F1F5F9`
- Secondary Text: `#94A3B8`
- Muted Text: `#7C8EA5`

### Semantic Accents (State Indicators & Primary Action Only)
- Cobalt (Primary Action / Active Selection): `#1D4ED8` (dark mode `#60A5FA` text / `#2563EB` fill)
- Emerald (Verified / Pass / Within `<500 ms` Budget): `#047857` (tint `#ECFDF5`)
- Amber (Warning `500–700 ms` / Handoff Pending / Filler Active): `#B45309` (tint `#FFFBEB`)
- Crimson (Blocked / `POLICY_DENIED` / Timeout / `>700 ms` / Drain): `#B91C1C` (tint `#FEF2F2`)

## Typography
- UI & Transcripts: `Public Sans` (`400`, `500`, `600`, `700`) via `next/font/google`
- Technical Telemetry & Wire Data Only: `JetBrains Mono` (`400`, `500`, `600`) with `font-variant-numeric: tabular-nums` strictly for Call SIDs, millisecond timings, DTMF digits, and JSON protocol frames.
- Scale: fixed rem steps (`0.75rem`, `0.8125rem`, `0.875rem`, `1rem`, `1.125rem`, `1.25rem`). Prose constrained to `65–75ch`.

## Layout & Craft Floor Rules
- Full-height structural workspace: top command bar (`52px`), left call roster (`280px` on desktop), fluid center workbench, right context inspector (`360px` on wide screens). Collapses structurally on narrower viewports.
- Zero eyebrows or kickers above headings.
- Zero numbered section prefixes (`01`, `02`, `03`).
- Zero nested cards, zero decorative gradients, zero glass/blur chrome, zero neon halos.
- Zero side-bar colored borders on rounded containers (use full subtle border, background tint, or leading icon/status badge).
- Uniform `lucide-react` icons at `1.5px` stroke width; zero emoji icons.
- Transitions: `150–200ms` ease-out conveying state changes only.
- Contrast: `>=4.5:1` for body/muted text and controls; clear keyboard `focus-visible` ring using Cobalt token.
