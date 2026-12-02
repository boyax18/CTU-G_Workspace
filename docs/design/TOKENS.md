# Design tokens

**Current** tokens live in `frontend/src/css/theme.css`, `frontend/src/css/dashboard.css` and `frontend/src/index.css`. Approved dimensions that await shell work are labelled **Standard**.

## 0. Themes

| Stored preference | OS appearance | Classes on `html` | Palette |
| --- | --- | --- | --- |
| `light` | Either | None | Ivory & Forest Green |
| `system` (default) | Light | None | Ivory & Forest Green |
| `system` (default) | Dark | `dark` | Emerald & Champagne Gold |
| `dark` | Either | `dark theme-black` | Midnight Navy & Teal |

`ThemeProvider` keeps the existing selector, observes OS changes, sets `color-scheme` to the resolved light/dark value and stores the preference in `localStorage['ctug-theme']`. The browser theme color follows `--bg-from`.

## 1. Color

### 1.1 Approved primitives (Current)

| Appearance | Primitives |
| --- | --- |
| Ivory & Forest Green | `--light-ivory` `#F5F3ED`, `--light-white` `#FFFFFF`, `--light-forest` `#174B38`, `--light-gold` `#B58A42`, `--light-slate` `#263D48` |
| Emerald & Champagne Gold | `--green-deep` `#0D1C19`, `--green-pine` `#19382F`, `--green-emerald` `#267A60`, `--green-gold` `#D8B878`, `--green-pearl` `#E8EDE9` |
| Midnight Navy & Teal | `--dark-midnight` `#0B1120`, `--dark-navy` `#172337`, `--dark-slate` `#25364A`, `--dark-teal` `#2DD4BF`, `--dark-silver` `#E2E8F0` |

Use the canvas for most of the page, distinct tones for navigation and content, and accent colors sparingly. Use the 60–30–10 proportions as a guide. Semantic feedback uses its own hues in each appearance.

### 1.2 Semantic role values (Current)

| Token | Purpose | Ivory | Emerald | Midnight |
| --- | --- | --- | --- | --- |
| `--bg-from` | Application canvas | `#F5F3ED` | `#0D1C19` | `#0B1120` |
| `--surface-panel` | Opaque panels, fields and menus | `#FFFFFF` | `#19382F` | `#172337` |
| `--surface-raised` | Elevated overview cards and hover surfaces | `#FAF8F3` | `#22463C` | `#25364A` |
| `--surface-header` | Header base | `#FDFBF7` | `#142C25` | `#131D2E` |
| `--surface-edge` | Quiet dividers and panel edges | `#D5DAD4` | `#416055` | `#425469` |
| `--fg-strong` | Headings and main dashboard text | `#263D48` | `#E8EDE9` | `#E2E8F0` |
| `--fg-body` | Public body copy | `#354D55` | `#D9E4DB` | `#D3DDEA` |
| `--fg-muted` | Secondary text and placeholders | `#405459` | `#C2D3CA` | `#B6C6D9` |
| `--fg-accent` | Links, labels and accent text | `#174B38` | `#D8B878` | `#2DD4BF` |
| `--fg-focus` | Focus outlines against content surfaces | `#174B38` | `#D8B878` | `#2DD4BF` |
| `--accent` | Primary action fill | `#174B38` | `#D8B878` | `#2DD4BF` |
| `--accent-hover` | Primary action hover | `#103B2C` | `#E7CA91` | `#65E3D3` |
| `--accent-active` | Pressed primary action | `#0D3023` | `#CBA965` | `#25B8A6` |
| `--on-accent` | Primary action label and icon | `#FFFFFF` | `#0D1C19` | `#0B1120` |
| `--accent-bright` | Decorative progress and highlights | `#B58A42` | `#D8B878` | `#2DD4BF` |
| `--control-edge` | Interactive field and outline boundary | `#687E74` | `#829F91` | `#8697AC` |
| `--disabled-bg` | Disabled action fill | `#DBE1DC` | `#324C42` | `#324359` |
| `--disabled-fg` | Disabled action label | `#4E6159` | `#C2D3CA` | `#C1CCDA` |
| `--sidebar-bg` | Sidebar and drawer base | `#174B38` | `#19382F` | `#172337` |
| `--sidebar-edge` | Sidebar separators | `#507565` | `#416055` | `#425469` |
| `--sidebar-fg` | Sidebar text | `#F5F3ED` | `#E8EDE9` | `#E2E8F0` |
| `--sidebar-muted` | Sidebar captions | `#D7E2DA` | `#C2D3CA` | `#B6C6D9` |
| `--sidebar-hover` | Sidebar hover and identity card | `#215943` | `#22463C` | `#25364A` |
| `--sidebar-active` | Selected navigation fill | `#2C634D` | `#267A60` | `#234454` |
| `--sidebar-active-fg` | Selected navigation label | `#FFFFFF` | `#FFFFFF` | `#B8F6EE` |
| `--sidebar-marker` | Selected edge marker | `#D9AF65` | `#F2D79F` | `#2DD4BF` |
| `--sidebar-focus` | Outline within sidebar | `#F4D18D` | `#F2D79F` | `#2DD4BF` |
| `--sidebar-error` | Error text within sidebar | `#FFC0BB` | `#FFBEB7` | `#FFBEB7` |
| `--hero-bg` | Dashboard welcome banner light stop | `#174B38` | `#1B4839` | `#214050` |
| `--hero-depth` | Dashboard welcome banner dark stop | `#0D3023` | `#0D1C19` | `#0B1120` |
| `--hero-fg` | Banner heading and action text | `#FFFFFF` | `#FFFFFF` | `#FFFFFF` |
| `--hero-muted` | Banner secondary text | `#E5EFE8` | `#E8EDE9` | `#E2E8F0` |
| `--hero-edge` | Banner control boundary | `#ADC4B7` | `#89AA9A` | `#8CAEB9` |
| `--success-fg` | Success text | `#17623B` | `#A8E7B8` | `#A8E7B8` |
| `--success-bg` | Success surface | `#E6F4EA` | `#193F31` | `#19372F` |
| `--success-edge` | Success border | `#6C9C7D` | `#5C9772` | `#5C9772` |
| `--warning-fg` | Warning text | `#793F08` | `#FFD09A` | `#FFD09A` |
| `--warning-bg` | Warning surface | `#FFF1D8` | `#40301E` | `#3D3025` |
| `--warning-edge` | Warning border | `#AF824B` | `#AA8155` | `#AA8155` |
| `--error-fg` | Error text | `#A12625` | `#FFBEB7` | `#FFBEB7` |
| `--error-bg` | Error surface | `#FDEDEC` | `#482928` | `#452D35` |
| `--error-edge` | Error border | `#C87770` | `#AF706B` | `#AF706B` |
| `--info-fg` | Information text | `#195788` | `#ADD7FF` | `#ADD7FF` |
| `--info-bg` | Information surface | `#E8F2FF` | `#1B3547` | `#21354B` |
| `--info-edge` | Information border | `#7299BB` | `#638CA8` | `#638CA8` |
| `--site-top` | Photo tint near the header | `rgb(245 243 237 / 90%)` | `rgb(13 28 25 / 91%)` | `rgb(11 17 32 / 93%)` |
| `--site-mid` | Photo tint behind public content | `rgb(245 243 237 / 87%)` | `rgb(13 28 25 / 79%)` | `rgb(11 17 32 / 76%)` |
| `--site-bottom` | Photo tint near the footer | `rgb(245 243 237 / 91%)` | `rgb(13 28 25 / 92%)` | `rgb(11 17 32 / 93%)` |
| `--site-vignette` | Photo edge tint | `rgb(38 61 72 / 10%)` | `rgb(13 28 25 / 36%)` | `rgb(11 17 32 / 40%)` |
| `--site-photo-filter` | Photo saturation and brightness | `saturate(.9)` | `saturate(.85) brightness(.9)` | `saturate(.75) brightness(.9)` |
| `--shadow-ink` | Raised and overlay shadow color | `rgb(38 61 72 / 22%)` | `rgb(0 0 0 / 42%)` | `rgb(0 0 0 / 48%)` |
| `--shadow-contact` | Contact shadow color | `rgb(38 61 72 / 13%)` | `rgb(0 0 0 / 22%)` | `rgb(0 0 0 / 24%)` |
| `--scrim` | Dashboard drawer and dialog backdrop | `rgb(11 17 32 / 62%)` | `rgb(4 12 9 / 70%)` | `rgb(3 8 18 / 72%)` |

### 1.3 Public aliases (Current)

| Role | Aliases and values |
| --- | --- |
| Public glass and pills | `--glass-bg` and `--pill-bg` use a 90% panel tint. `--glass-border`, `--pill-border` and `--header-border` use `--surface-edge`. `--glass-ring` is `rgb(255 255 255 / 7%)`. `--pill-fg` uses `--fg-accent`. |
| Header and menu | `--header-bg` uses a 96% header tint, `--menu-bg` and `--thumb-bg` use `--surface-panel`, and `--nav-hover` uses `--surface-raised`. `--header-shadow` uses `--shadow-contact-quiet`, while `--header-shadow-scrolled` and `--glass-shadow` use `--shadow-raised`. |
| Accent and outline | `--accent-soft` is a 10% accent tint. `--accent-pressed-surface` mixes 18% accent into the panel for pressed secondary and outline actions. `--outline-fg` uses `--fg-accent`, `--outline-border` uses `--control-edge` and `--outline-hover` and `--toggle-bg` use `--accent-soft`. |
| Secondary action | `--secondary-bg` uses `--surface-panel`, `--secondary-hover` uses `--surface-raised`, `--secondary-border` uses `--control-edge` and `--secondary-fg` uses `--fg-strong`. |
| Field | `--field-bg` uses `--surface-panel`, `--field-border` uses `--control-edge`, `--field-focus` uses `--fg-focus`, `--field-ring` is a 24% focus tint, `--placeholder` uses `--fg-muted` and `--autofill-bg` uses `--surface-raised`. |
| Feedback | `--fg-error` aliases `--error-fg`. The warning `.notice` uses `--notice-bg` and `--notice-fg`, which alias the warning pair. `.notice-error`, `.notice-success` and `.notice-info` use the corresponding semantic pairs. |
| Background stops | `--bg-via` and `--bg-to` alias `--surface-header` and `--surface-raised`. |

Campus photography remains on the public surface. The tinted photo sits behind public content and `.surface-glass` retains its blur. Pair `.fg-*`, `.btn-*`, `.field` and `.notice*` with the public surface.

### 1.4 Dashboard aliases (Current)

| Role | Token and source |
| --- | --- |
| Canvas | `--db-background` → `linear-gradient(160deg, var(--bg-from) 66%, color-mix(in srgb, var(--bg-from) 78%, var(--surface-raised)))`, `--db-panel` → `var(--surface-panel)`, `--db-glass` → `var(--surface-raised)`, `--db-edge` → `var(--surface-edge)` |
| Elevation | `--db-shadow` → `var(--shadow-raised)`, `--db-sheen` → `inset 0 1px 0 var(--glass-ring)`, `--db-glass-border` → `var(--surface-edge)`, `--db-glass-shadow` → `var(--shadow-raised)` |
| Header and text | `--db-text` → `var(--fg-strong)`, `--db-muted` → `var(--fg-muted)`, `--db-topbar` → `var(--surface-header)`, `--db-topbar-border` → `var(--surface-edge)`, `--db-accent` → `var(--fg-accent)`, `--db-accent-soft` → `var(--accent-soft)` |
| Actions and controls | `--db-button` → `var(--accent)`, `--db-button-fg` → `var(--on-accent)`, `--db-button-hover` → `var(--accent-hover)`, `--db-button-active` → `var(--accent-active)`, `--db-outline-border` → `var(--control-edge)`, `--db-focus` → `var(--fg-focus)`, `--db-chip` → `var(--accent-soft)`, `--db-chip-fg` → `var(--fg-accent)` |
| Navigation | `--db-sidebar` → `var(--sidebar-bg)`, `--db-sidebar-solid` → `var(--sidebar-bg)`, `--db-sidebar-edge` → `var(--sidebar-edge)`, `--db-sidebar-text` → `var(--sidebar-fg)`, `--db-sidebar-strong` → `var(--sidebar-fg)`, `--db-sidebar-muted` → `var(--sidebar-muted)`, `--db-sidebar-hover` → `var(--sidebar-hover)`, `--db-sidebar-active` → `var(--sidebar-active)`, `--db-sidebar-active-fg` → `var(--sidebar-active-fg)`, `--db-sidebar-bar` → `var(--sidebar-marker)`, `--db-scrim` → `var(--scrim)` |
| Feedback | `--db-error` → `var(--error-fg)`, `--db-success-bg` → `var(--success-bg)`, `--db-success-edge` → `var(--success-edge)`, `--db-error-bg` → `var(--error-bg)`, `--db-error-edge` → `var(--error-edge)`, `--db-warning-bg` → `var(--warning-bg)`, `--db-warning-edge` → `var(--warning-edge)`, `--db-warning-fg` → `var(--warning-fg)`, `--db-info-bg` → `var(--info-bg)`, `--db-info-edge` → `var(--info-edge)` |

The `.dashboard-glass` compatibility class uses an opaque raised surface for overview cards. Use `.dashboard-panel` for tables, forms, financial and administrative screens. Keep photo imagery in the existing welcome banner. The sidebar locally maps `--db-focus` to `--sidebar-focus` and `--db-error` to `--sidebar-error`. The welcome banner uses `--hero-*`, a 95% tint over the photo at the lighter stop, and the shared decorative ring. Support feedback with a label or icon.

### 1.5 Contrast (Standard)

Target WCAG AA at 4.5:1 for ordinary text, 3:1 for large text and essential non-text boundaries. Check the real backing surface, including image overlays, focus outlines, pressed and hovered controls. Use the accent foreground token on primary fills. The minimum flat primary-label contrast across rest, hover and pressed is 10.00:1 in Ivory, 7.85:1 in Emerald and 7.61:1 in Midnight. The selected sidebar label is 7.00:1, 5.20:1 and 8.61:1 respectively. The selected edge marker meets 3:1 against the selected fill in all three palettes.

## 2. Typography

**Current.** Tailwind's `font-sans` uses Clash Grotesk, then `system-ui, sans-serif`. `font-mono` uses Geist Mono, then `ui-monospace, Consolas, monospace`. The two upright variable WOFF2 faces use `font-display: swap`. Clash Grotesk covers weights 200–700. Geist Mono covers 100–900. Use the type roles below for new UI.

Clash Grotesk comes from Fontshare under the Indian Type Foundry Free Font License 2.0. The license permits self-hosting for this application and limits redistribution of the standalone font. From `frontend/`, run `python scripts/prepare_clash_grotesk.py` once on a fresh checkout before starting Vite or building. Pass a path to the official ZIP as the optional argument to provision offline. The script installs the original WOFF2 and license notice locally. The public Git repository excludes those two files. The application serves the locally provisioned font at runtime. [Fontshare distribution](https://www.fontshare.com/fonts/clash-grotesk)

Geist Mono comes from Vercel's v1.9.2 release. The OFL 1.1 notice is in `frontend/public/fonts/GeistMono-OFL.txt`. Vite includes both WOFF2 files and both notices in production. [Geist font v1.9.2](https://github.com/vercel/geist-font/releases/tag/v1.9.2)

| Public role | Size | Weight | Class or owner |
| --- | --- | --- | --- |
| Hero headline | 64px desktop, 52px tablet, 40px mobile | 600 | `.type-hero` |
| Branding | 22px | 600 | `.type-brand` |
| Navigation | 16px | 500 | `.nav-link` |
| Section heading | 32px | 600 | `.type-public-heading` |
| Sign-in and authentication heading | 30px | 600 | `.type-auth-heading` |
| Hero description | 18px | 400 | `.type-intro` |
| Ordinary body | 16px | 400 | `.type-copy`, default base scale |
| Input label | 14px | 500 | Public labels |
| Input text | 16px | 400 | `.field` |
| Action | 15px | 600 | `.btn` |
| Technical caption | 12px | 500 | Geist Mono `.type-caption` |

| Dashboard role | Desktop / tablet / mobile | Weight | Class or owner |
| --- | --- | --- | --- |
| Branding | 22px | 600 | `.type-brand` |
| Module title | 32 / 30 / 28px | 600 | `.type-module` |
| Section heading | 22 / 22 / 20px | 600 | `.type-section`, dashboard section `h2` |
| Card heading | 18px | 600 | `.type-card` |
| Navigation, all levels | 14 / 14 / 15px | 500, active 600 | `.type-nav`, existing tabs |
| Ordinary body | 16px | 400 | `.type-copy`, default base scale |
| Action | 14px | 600 | Dashboard action classes |
| Table header | 13px | 600 | `th`, sentence case |
| Table content | 14px | 400 | `td`, with technical roles below |
| Form input | 14 / 16 / 16px | 400 | Dashboard text fields, selects and text areas |
| Statistics | 32 / 28 / 26px | 500 | Geist Mono `.type-statistic` |
| CTU-G IDs and timestamps | 13px | 400 | Geist Mono `.type-id`, `time` |
| MIS and subject codes | 13px | 500 | Geist Mono `.type-code` |
| Financial amounts | 14px | 500 | Geist Mono `.type-money` |
| Academic periods | 12px | 400 | Geist Mono `.type-period` |

Mobile is below 768px, tablet is 768–1023px and desktop starts at 1024px. Heading line height is 1.15, body and table line height is 1.5 and public control line height is 1.25. Use sentence case and keep long labels wrappable. Technical text uses tabular figures. Keep table descriptions, names, help text and status labels in Clash Grotesk.

## 3. Spacing and sizing

**Standard.** Use Tailwind's 4px grid (`--spacing: 0.25rem`). Existing components also use half steps for details such as labels and outlines.

| Context | Current value |
| --- | --- |
| Label → field | `mb-1.5` |
| Field → error | `mt-1` |
| Fields in a form | `space-y-4`, grid `gap-4` |
| Field groups (fieldsets) | `space-y-6` / `space-y-7` |
| Card padding | Public `p-5` (small cards), `p-6 sm:p-8` (form cards). Dashboard `p-5` (stat or module), `p-4 sm:p-6` (data panels), `p-6 sm:p-8` (content panels) |
| Card grid gap | `gap-4` |
| Dashboard page stack | `space-y-5` (sub-pages), `space-y-7` (overview) |
| Page gutter | Public `px-4 sm:px-6 lg:px-8`. Dashboard main `p-4 sm:p-6 lg:p-10` |
| Button groups | `gap-2` (table rows, compact), `gap-3` (dialog or recovery actions) |
| Section vertical rhythm (public) | `py-14 md:py-16`; form pages `py-10 sm:py-14` |

**Fixed sizes:** public header `h-16` (64px). Dashboard global header `h-16` (64px; the sidebar starts below it at ≥1024px). Sidebar `w-[272px]`, collapsed rail `w-20` (80px). Icon chips `h-10 w-10` (public) and `h-11 w-11`/`h-12 w-12` (dashboard). Logo `h-9 w-9` (header, footer) and `h-10 w-10` (sidebar).

**Standard.** `--db-sidebar-expanded` is 252px and `--db-sidebar-collapsed` is 64px. These tokens are defined for subsequent shell work. `--db-header-height` is 64px. Desktop public button minimums use `--button-height-sm` (36px) and `--button-height` (40px). The `--touch-target` standard is 44px and applies to public action buttons below 768px or with a coarse pointer. Existing dashboard action sizes and sidebar widths are recorded above.

## 4. Border radius

| Token (Tailwind) | px | Use |
| --- | --- | --- |
| `rounded-md` | 6 | Desktop nav links, in-field icon buttons (password toggle), sidebar close button |
| `--radius-button` / `rounded-lg` | 8 | **Buttons, inputs, selects, notices, icon buttons, table action buttons, public icon chips, the skip link** |
| `--radius-card` / `rounded-xl` | 12 | Card standard, icon chips, sidebar nav items and identity card |
| `--radius-card-lg` / `rounded-2xl` | 16 | Form cards, panels, overview cards, banner, dialogs and mobile menu |
| `rounded-full` | 9999 | Pills, the theme toggle and its thumb, the back-to-top button |

Standard button radius is 6–8px. Standard card radius is 12–16px. Current focus uses `--focus-width` (2px) and `--focus-offset` (2px).

## 5. Elevation (shadows)

| Level | Value | Use |
| --- | --- | --- |
| 0 | none | Inline elements, table rows |
| 1 | `--shadow-contact-quiet` = `0 1px 2px var(--shadow-contact)` | Contact shadow, theme thumb and public header at rest |
| 2–3 | `--shadow-raised` = contact shadow plus `0 12px 32px -16px var(--shadow-ink)` | Cards, dashboard panels, scrolled header and public primary hover |
| 4 | `--shadow-overlay` = `0 24px 48px -16px var(--shadow-ink)` | Public menu and dashboard dialog |
| Header | `--header-shadow` → `--header-shadow-scrolled` when `.is-scrolled` | Sticky header |

The dashboard state panels (loading, signed-out) use Tailwind `shadow-lg`. The `Modal` dialog (`.dashboard-dialog`, **Current**) uses level 4 on top of `--db-sheen`.

## 6. Z-index scale

| Value | Layer | Current owner |
| --- | --- | --- |
| `-10` | Fixed page background | `.site-bg` |
| `10` | Local stacking inside a component | `.theme-opt`, hero content |
| `30` | Sticky dashboard topbar | `.dashboard-topbar` |
| `40` | Floating buttons, mobile scrim | `.to-top`, dashboard mobile overlay |
| `50` | Sticky public header, dashboard sidebar | `.surface-header`, `.dashboard-sidebar` |
| `60` | Dropdowns and menus anchored to the header | `.mobile-menu`, dashboard user menu (`z-[60]`) |
| `70` | Modal scrim + dialog. The **Current** `Modal` is a native `<dialog>` in the browser top layer, so it needs no z-index; keep `70` for any non-native overlay | `components/common/Modal.tsx` (top layer) |
| `80` | **Proposed:** toasts | (new Toast) |
| `100` | Skip link (always on top) | `.dashboard-skip-link` |

Use only these values. Dropdowns inside page content need no z-index above `10`, unless they overlap the sticky header (then use `60`).

## 7. Icons

- Dashboard icon names (Current): home, user, users, wallet, clipboard, book, bell, settings, calendar, chart, receipt, lock, key, list, activity, star, menu, close, chevron, chevronDown, signout, shield, sidebar.
- These are inline SVG components, with no icon library. Public icons are in `components/common/Icons.tsx` and dashboard icons in `components/dashboard/DashboardIcon.tsx`. Add new icons to the matching file in the same style.
- Style: 24×24 `viewBox`, `fill="none"`, `stroke="currentColor"`, `strokeWidth 1.8`, round caps and joins, `aria-hidden`.
- Sizes: **20px** default (public); **19px** in the dashboard; **18px** inside fields; **14–15px** inline with `text-xs` text and in the theme toggle.
- Icons take their color from text (`currentColor`). Never hard-code an icon color.
- An icon-only button must have an `aria-label`. A decorative icon next to text needs nothing extra (`aria-hidden` is already in the base).

## 8. Motion

| Token | Value |
| --- | --- |
| `--ease-out` | `cubic-bezier(0.22, 1, 0.36, 1)` for anything that moves (enter, slide, lift) |
| Color easing | `ease` |
| `--motion-fast`, `--motion-control` | 150ms and 200ms for presses and control transitions |
| Standard (panels, menus) | 200ms (sidebar slide), 300ms (header shadow, menu transform) |
| `--motion-theme` | 200ms elevation change. Theme foregrounds and backgrounds switch together. |
| Existing emphasis | 350ms lift, 400ms back-to-top movement |
| Reveal (public landing only) | 900ms `reveal-in`, staggered 90ms. This exceeds the standard limit and is accepted only for the public home sections |

Rules:
- New motion lasts 500ms or less (except the existing reveal) and animates only `transform` and `opacity`. Color, border and shadow transitions are fine.
- Press feedback is `scale(0.98)`. Hover lift is `translateY(-4px)` (`.lift`, public cards) or `-translate-y-0.5` (2px, dashboard module cards).
- Overlays enter with opacity + `translate3d(0,-8px,0) scale(.97)` → none, and leave with the reverse. Hide them with `visibility` after the transition (copy `.mobile-menu`).
- `prefers-reduced-motion: reduce`: the public reveal becomes a 500ms fade; lift, menu, button and field transitions turn off; inside `.dashboard-app` transitions use 0s. Any new animation must add itself to these blocks.
- Never use `linear` easing for UI movement (the `visibility` delay trick is the only exception).

## 9. Breakpoints (mobile-first)

Tailwind breakpoint tokens are declared in `index.css`. At the default 16px root, 40, 48, 64, 80 and 96rem resolve to 640, 768, 1024, 1280 and 1536px.

| Name | Min width | What changes |
| --- | --- | --- |
| base | 0 | One column; 16px gutters (`px-4`) |
| `sm` | 640px | Two-column form grids; theme toggle moves into the header; gutters `px-6` |
| `md` | 768px | Footer becomes a row; topbar identity block appears |
| `lg` | 1024px | Dashboard sidebar is pinned (otherwise an off-canvas drawer); hero becomes two columns; gutters `px-8` / `p-10` |
| `min-[1152px]` | 1152px | Public header shows the full nav and auth buttons (below this, the hamburger menu) |
| `xl` | 1280px | Module grid becomes 3 columns and public nav link padding widens |
| `2xl` | 1536px | Tailwind's extra-wide breakpoint |

**Containers:** public `max-w-[1920px]`. Dashboard main `max-w-[1500px]`. Registration card `max-w-3xl`. Verification card `max-w-xl`. Login card `max-w-xl lg:max-w-md`. Dashboard state panel `max-w-md`.
