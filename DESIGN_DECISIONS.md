# DESIGN_DECISIONS.md

Every visual token, typography, spacing, surface, navigation, accessibility, and data-visualization decision for **Crop Yield and Irrigation Decision-Support System**, sourced strictly from `.agents/skills/` and `.agents/references/`. No external UI template was used.

## 1. Mode & Theme Selection
- **Surface mode**: **Operate** (working multi-tab dashboard — forecasting form, tables, KPIs, SHAP chart, scenarios, history, methodology).
  - Source: `.agents/skills/impeccable/reference/operate.md` and `.agents/skills/hallmark/references/flow.md` (`§ App screens`).
- **Base theme**: **Furrow** (`modern-minimal`, agriculture/field records/water/units).
  - Source: `.agents/skills/hallmark/references/themes/furrow.md`.
- **Dual mode (Light + Dark parity)**: Both themes are explicitly derived on the same hue axes using the OKLCH re-derivation recipe (never CSS `invert()`). Follows OS `prefers-color-scheme` on first visit, persists user choice in `localStorage` under `dss-theme`, and applies `data-mode` before first paint in `index.html` to eliminate flash.
  - Source: `.agents/skills/hallmark/references/dark-mode.md`.

## 2. Color Tokens (OKLCH, sourced from `furrow.md` + `dark-mode.md`)

| Token | Light Mode (`furrow.md`) | Dark Mode (`dark-mode.md` recipe) | Role |
| :--- | :--- | :--- | :--- |
| `--color-paper` | `oklch(96% 0.011 85)` | `oklch(15% 0.010 60)` | App canvas (warm manila / dark soil-slate, never `#fff` or `#000`) |
| `--color-paper-2` | `oklch(99.5% 0.005 85)` | `oklch(18.5% 0.011 60)` | Cards, panels, inputs, header, table surface (+3.5% lighter in dark) |
| `--color-paper-3` | `oklch(92.5% 0.015 85)` | `oklch(22.5% 0.012 60)` | Secondary toolbar/tab strip, table header, subtle hover fill |
| `--color-ink` | `oklch(18% 0.006 60)` | `oklch(94% 0.008 85)` | Primary text, headings, primary values |
| `--color-ink-2` | `oklch(28% 0.008 60)` | `oklch(84% 0.010 85)` | Body prose, table cells, secondary values |
| `--color-muted` | `oklch(44% 0.012 60)` | `oklch(69% 0.012 80)` | Labels, units, metadata, axis ticks (≥4.5:1 on both papers) |
| `--color-rule` | `oklch(85% 0.014 85)` | `oklch(31% 0.012 65)` | Crisp `1px` borders on cards, KPI tiles, inputs, tabs, tables, gridlines |
| `--color-rule-strong` | `oklch(68% 0.016 80)` | `oklch(44% 0.014 65)` | Hover borders, emphasized input borders, active dividers |
| `--color-accent` | `oklch(70% 0.19 40)` | `oklch(73% 0.165 40)` | Primary button fill, active tab indicator, focus fill (`furrow.md`: fill only, never as body text) |
| `--color-accent-ink` | `oklch(18% 0.006 60)` | `oklch(15% 0.010 60)` | Text on tangerine fill (>8:1 contrast) |
| `--color-accent-soft` | `oklch(91% 0.05 50)` | `oklch(28% 0.05 42)` | Subtle active highlight / assumed tag background |
| `--color-focus` | `oklch(58% 0.19 40)` | `oklch(73% 0.165 40)` | `:focus-visible` 2px outline ring (≥3:1 on both papers) |
| `--color-green` | `oklch(44% 0.115 150)` | `oklch(68% 0.12 150)` | Positive SHAP shift, Low risk, saved status, crop series |
| `--color-green-soft` | `oklch(92% 0.04 150)` | `oklch(25% 0.045 150)` | Low risk / success / user-provided tint |
| `--color-water` | `oklch(46% 0.095 232)` | `oklch(70% 0.09 232)` | Irrigation, effective rainfall, Wet scenario series |
| `--color-water-soft` | `oklch(92% 0.03 232)` | `oklch(25% 0.04 232)` | Water balance callout / Wet tint |
| `--color-contour` | `oklch(48% 0.105 48)` | `oklch(72% 0.105 52)` | Moderate risk, Dry scenario, soil earth accent |
| `--color-contour-soft` | `oklch(92.5% 0.045 62)` | `oklch(26% 0.045 55)` | Moderate risk / Dry tint |
| `--color-danger` | `oklch(48% 0.16 25)` | `oklch(70% 0.14 25)` | High risk, negative SHAP shift, error state (semantic error hue) |
| `--color-danger-soft` | `oklch(93% 0.04 25)` | `oklch(26% 0.055 25)` | High risk / error tint |

**Non-color cues rule**: Every status (`Low` / `Moderate` / `High`, `assumed` / `user-provided`, `dry` / `normal` / `wet`, upward/downward SHAP) pairs color with an explicit text label and/or icon so color is never the sole indicator.
- Source: `.agents/skills/impeccable/reference/colorize.md` (`§ Contrast and perception`).

## 3. Typography
- **Source**: `.agents/skills/hallmark/references/themes/furrow.md` + `.agents/skills/impeccable/reference/operate.md` + `.agents/skills/impeccable/reference/typeset.md`.
- **Families (loaded from Google Fonts with `display=swap`)**:
  - `--font-display`: `"Red Hat Display", "Red Hat Text", ui-sans-serif, system-ui, sans-serif` (weights `500`, `600`, `700`) — page & section headings.
  - `--font-body`: `"Red Hat Text", ui-sans-serif, system-ui, sans-serif` (weights `400`, `500`, `600`) — body, buttons, nav tabs, form labels, table heads, chips, prose.
  - `--font-mono`: `"Red Hat Mono", ui-monospace, Menlo, Consolas, monospace` (weights `400`, `500`) — strictly for numeric measurements, units, coordinates, dates, model versions, and tabular figures (`tabular-nums`). Never on labels, headings, or tabs.
- **Scale (fixed `rem`, ratio ~1.15–1.2 per `operate.md`)**:
  - App title (`h1` in header): `1.125rem` (`18px`), weight `600`, tracking `-0.02em`.
  - Section heading (`h2`): `1.125rem`–`1.25rem` (`18–20px`), weight `600`, tracking `-0.02em`, `text-wrap: balance`.
  - Card/panel title (`h3`): `0.9375rem` (`15px`), weight `600`.
  - Body text: `0.9375rem` (`15px`), line-height `1.55`, prose max measure `68ch`.
  - Labels, buttons, table heads, tabs: `0.8125rem`–`0.875rem` (`13–14px`), weight `500`, **sentence case, untracked** (no uppercase/small-caps eyebrows).
  - KPI primary figure: `1.75rem` (`28px`), weight `500`, `Red Hat Mono`, `tabular-nums`, line-height `1.15`.
  - Secondary numeric table/axis text: `0.8125rem` (`13px`), `Red Hat Mono`, `tabular-nums`.

## 4. Surfaces, Borders, Radius & Elevation
- **Elevation rule**: Crisp **`1px solid var(--color-rule)`** borders on all panels, KPI tiles, inputs, dropdowns, tabs, and table frames. Zero drop shadows in dark mode; zero heavy shadows in light mode (single elevation language).
  - Source: `.agents/skills/impeccable/reference/craft-floor.md` ("Declare elevation once: border or shadow") + User Phase 4 requirement #3.
- **No nested cards**: Outer panel gets `1px` border; internal subdivisions use `1px` horizontal/vertical hairline rules (`border-t` / `border-b` / `divide-y`), never card-inside-card boxes.
  - Source: `.agents/skills/hallmark/SKILL.md` (Floor #11) + `craft-floor.md`.
- **Radius scale** (`furrow.md`):
  - Panels / cards / modals: `10px` (`--radius-card`)
  - Controls (buttons, inputs, selects, tabs): `6px` (`--radius-control`)
  - Inline chips / status pills: `6px` (`--radius-chip`) — consistent with `furrow.md` moulded key geometry.
- **Container & Spacing**:
  - Capped & centered `max-w-[1360px]` container with responsive horizontal padding (`16px` mobile, `24px` tablet, `32px` desktop).
  - Control heights: `36px`–`40px` (`operate.md` / `flow.md § App screens`), comfortable touch targets on mobile.
  - Grid gap: `16px` (`gap-4`) inside dense toolbars/KPI rows, `20px–24px` between major panels.
  - `overflow-x: clip` on `html` and `body` (never `overflow-x: hidden` or `100vw`, per `hallmark` Floor #4).

## 5. Navigation, Architecture & Forms
- **Persistent Header**: App mark (crisp single-color Lucide `Sprout` icon in `1px`-bordered badge, no emoji/gradient), exact title **Crop Yield and Irrigation Decision-Support System**, Dark/Light theme toggle (`aria-label`), Auth status / User Email / Sign In / Sign Out.
- **Persistent 5-Tab Navigation Bar** (renders **only the active tab**; URL-synced via `?tab=` query param, keyboard `ArrowLeft`/`ArrowRight` + `role="tablist"` / `role="tab"` / `aria-selected`):
  1. **Forecast & Irrigation** (`forecast`)
  2. **Explainability (SHAP)** (`explainability`)
  3. **Scenarios** (`scenarios`)
  4. **History** (`history`)
  5. **Methodology** (`methodology`)
  - Source: `MASTER_PROMPT.md` Section 11 + `web-design-guidelines/references/command.md` (`URL reflects state`).
- **Forms**:
  - Explicit `<label htmlFor>` on every control; native `<select>` styled with explicit `background-color` and `color` (fixes Windows dark-mode dropdown readability per `web-design-guidelines`).
  - Field provenance shown right beside each weather/soil input (`Assumed` vs `Edited`).
  - Irrigation-only inputs (`Growth stage`, `Farm area (ha)`, `Irrigation method`, `Initial soil moisture`) clearly grouped and labeled as *Irrigation only — does not affect predicted yield*.
  - Real validation errors inline beside affected fields.
- **Four required states on data regions**: Loading (skeleton/status ending in `…`), Empty (explains what belongs + one clear action), Error (states problem + recovery action), Full.
  - Source: `.agents/skills/hallmark/references/flow.md` (`§ App screens`).

## 6. Charts & Data Visualization
- **Library**: Recharts (required by `MASTER_PROMPT.md` Section 4), styled strictly to `.agents/skills/hallmark/references/data-viz.md`:
  - `1px solid var(--color-rule)` hairline gridlines, never dashed, minimal count.
  - Bars start at `0` baseline; rounded only at data end (`2px` max).
  - Zero mark shadows, zero 3D, zero gradient fills on bars.
  - Single Y-axis per chart (no dual axes — Scenario Yield & Scenario Irrigation are rendered as two side-by-side single-axis charts!).
  - Axis ticks & tooltips use `Red Hat Mono`, `tabular-nums`, `--color-ink` / `--color-muted` (labels never dyed in data color).

## 7. Icons, Copy & Motion
- **Icons**: `lucide-react` single-color stroke icons (`strokeWidth={1.75}`), `aria-hidden="true"` when decorative, never emoji.
- **Copy**: Plain B2 English, active voice, unit-bearing figures (`t/ha`, `mm`, `m³/ha`, `m³`, `°C`, `%`), concise 2–4 word buttons naming the action (`Run Forecast`, `Compare Scenarios`, `Save Forecast`, `Sign In`), loading states ending in `…`, `Intl.NumberFormat` & `Intl.DateTimeFormat`.
  - Source: `.agents/skills/taste-copywriting/SKILL.md` + `.agents/skills/web-design-guidelines/references/command.md`.
- **Motion**: State transitions only (`150ms–200ms`, explicit `transition-colors` / `transition-transform` / `transition-opacity`, never `transition: all`). Full `@media (prefers-reduced-motion: reduce)` override.

## 8. Conflict Resolutions Recorded
1. **`hallmark/data-viz.md` ("no chart library") vs `MASTER_PROMPT.md` Section 4 ("Recharts")**: Followed `MASTER_PROMPT.md` (Recharts) and applied all visual rules from `data-viz.md` (hairline grid, zero baseline, single Y-axis, no shadows/gradients, tabular numerals).
2. **`design-taste-frontend` marketing spacing (`144px` section air) vs `hallmark/flow.md § App screens` + `impeccable/operate.md` (dashboard density)**: Followed App-screen / Operate density (`36–40px` controls, `16–24px` gaps) since this is an interactive tool, not a marketing site.
3. **`furrow.md` (`1px` border + `--shadow-lift`) vs `impeccable/craft-floor.md` ("border or shadow, never both")**: Used crisp `1px solid var(--color-rule)` borders everywhere (zero drop shadow), satisfying `craft-floor.md`, `dark-mode.md`, and the explicit crisp-borders requirement.
4. **`furrow.md` (`--color-contour` for dry/missed) vs Risk visibility**: Kept `furrow`'s exact hues (`green` Low, `contour`/amber Moderate, `water` irrigation), adding `--color-danger` (`oklch(48% 0.16 25)` light / `oklch(70% 0.14 25)` dark) strictly for High Risk, error states, and negative SHAP bars, always paired with text labels.
5. **`.agents/references/ark-ui.md`**: Noted as an optional headless library reference; used clean semantic HTML + native `<select>`/`<dialog>`/`role="tablist"` keyboard patterns to keep the bundle lean without adding unused Zag.js runtime overhead.
6. **`.agents/references/designeng-tools.md`**: Directory reference only; no external resources copied.
