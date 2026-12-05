# Design tokens

**Current** tokens live in `frontend/src/css/theme.css`, `frontend/src/css/appearance.css`, `frontend/src/css/dashboard.css` and `frontend/src/index.css`.

## 0. Themes

| Stored preference | OS appearance | Classes on `html` | Palette |
| --- | --- | --- | --- |
| `light` | Either | None | Ivory & Forest Green |
| `system` (default) | Light | None | Ivory & Forest Green |
| `system` (default) | Dark | `dark` | Emerald & Champagne Gold |
| `dark` | Either | `dark theme-black` | Midnight Navy & Teal |

### 0.1 Independent visual style (Current)

The head script in `frontend/index.html` applies stored preferences before React mounts. Valid values are `light`, `system`, and `dark` under `localStorage['ctug-theme']`, and `solid` and `glass` under `localStorage['ctug-style']`. Invalid or unavailable storage uses System and Glass. `ThemeProvider` applies changes immediately, sets `color-scheme`, keeps the theme compatibility classes, and sets `data-style` on the root. The browser theme color follows `--bg-from`. An OS appearance change affects the palette only while System is selected.

| Effective palette | Solid | Glass |
| --- | --- | --- |
| Ivory & Forest Green | Ivory Solid | Frosted Ivory |
| Emerald & Champagne Gold | Emerald Solid | Emerald Glass |
| Midnight Navy & Teal | Midnight Solid | Midnight Glass |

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
| Public glass and pills | `--glass-bg` and `--pill-bg` use `--appearance-public-card`. `--glass-border` and `--header-border` use `--appearance-border`. `--pill-border` uses `--surface-edge`. `--glass-ring` is `rgb(255 255 255 / 7%)`. `--pill-fg` uses `--fg-accent`. |
| Header and menu | `--header-bg` uses `--appearance-header`, `--menu-bg` uses `--appearance-menu`, and `--nav-hover` uses `--surface-raised`. The public header uses `--appearance-header-shadow` when supplied, with the existing contact and scrolled shadows as Solid fallbacks. `--glass-shadow` uses `--appearance-card-shadow`. |
| Accent and outline | `--accent-soft` is a 10% accent tint. `--accent-pressed-surface` mixes 18% accent into the panel for pressed secondary and outline actions. `--outline-fg` uses `--fg-accent`, `--outline-border` uses `--control-edge` and `--outline-hover` uses `--accent-soft`. |
| Secondary action | `--secondary-bg` uses `--surface-panel`, `--secondary-hover` uses `--surface-raised`, `--secondary-border` uses `--control-edge` and `--secondary-fg` uses `--fg-strong`. |
| Field | `--field-bg` uses `--appearance-input`, `--field-border` uses `--control-edge`, `--field-focus` uses `--fg-focus`, `--field-ring` is a 24% focus tint, `--placeholder` uses `--fg-muted` and `--autofill-bg` uses `--surface-raised`. |
| Feedback | `--fg-error` aliases `--error-fg`. Notice backgrounds use the corresponding appearance fills and keep the independent semantic foregrounds. `--notice-bg` and `--notice-fg` are the warning aliases. |
| Background stops | `--bg-via` and `--bg-to` alias `--surface-header` and `--surface-raised`. |

Campus photography remains on the public surface. The tinted photo sits behind public content and `.surface-glass` follows the chosen style. Pair `.fg-*`, `.btn-*`, `.field` and `.notice*` with the public surface.

### 1.4 Dashboard aliases (Current)

| Role | Token and source |
| --- | --- |
| Canvas | `--db-background` → `--appearance-atmosphere` over `linear-gradient(160deg, var(--bg-from) 66%, color-mix(in srgb, var(--bg-from) 78%, var(--surface-raised)))`, `--db-panel` → `var(--appearance-panel)`, `--db-glass` → `var(--appearance-card)`, `--db-edge` → `var(--surface-edge)` |
| Elevation | `--db-shadow` and `--db-glass-shadow` → `var(--appearance-card-shadow)`, `--db-sheen` → `var(--appearance-sheen)`, `--db-glass-border` → `var(--appearance-border)` |
| Header and text | `--db-text` → `var(--fg-strong)`, `--db-muted` → `var(--fg-muted)`, `--db-topbar` → `var(--appearance-header)`, `--db-topbar-border` → `var(--appearance-border)`, `--db-accent` → `var(--fg-accent)`, `--db-accent-soft` → `var(--accent-soft)` |
| Actions and controls | `--db-button` → `var(--accent)`, `--db-button-fg` → `var(--on-accent)`, `--db-button-hover` → `var(--accent-hover)`, `--db-button-active` → `var(--accent-active)`, `--db-outline-border` → `var(--control-edge)`, `--db-focus` → `var(--fg-focus)`, `--db-chip` → `var(--accent-soft)`, `--db-chip-fg` → `var(--fg-accent)` |
| Navigation | `--db-sidebar` → `var(--appearance-sidebar)`, `--db-sidebar-solid` → `var(--sidebar-bg)`, `--db-sidebar-edge` → `var(--appearance-sidebar-border)`, `--db-sidebar-text` → `var(--sidebar-fg)`, `--db-sidebar-strong` → `var(--sidebar-fg)`, `--db-sidebar-muted` → `var(--sidebar-muted)`, `--db-sidebar-hover` → `var(--sidebar-hover)`, `--db-sidebar-active` → `var(--sidebar-active)`, `--db-sidebar-active-fg` → `var(--sidebar-active-fg)`, `--db-sidebar-bar` → `var(--sidebar-marker)`, `--db-scrim` → `var(--scrim)` |
| Feedback | `--db-error` and `--db-warning-fg` alias the semantic foregrounds. `--db-success-bg`, `--db-error-bg`, `--db-warning-bg` and `--db-info-bg` alias their matching appearance fills. The matching `--db-*-edge` tokens alias the semantic edges. |

The `.dashboard-glass` compatibility class uses the selected card surface for overview cards. Use `.dashboard-panel` for outer panels and reserve the opaque data fill for tables and dense record surfaces. The sidebar locally maps `--db-focus` to `--sidebar-focus` and `--db-error` to `--sidebar-error`. Keep campus photography in the existing welcome banner and support feedback with a label or icon.

Shared destructive actions use `--destructive-action` (`#b91c1c`) and `--destructive-action-hover` (`#991b1b`) with white text in each appearance. These are the existing confirmation colors and do not depend on the palette accent.

### 1.5 Contrast (Standard)

Target WCAG AA at 4.5:1 for ordinary text, 3:1 for large text and essential non-text boundaries. Check the real backing surface, including image overlays, focus outlines, pressed and hovered controls. Use the accent foreground token on primary fills. The minimum flat primary-label contrast across rest, hover and pressed is 10.00:1 in Ivory, 7.85:1 in Emerald and 7.61:1 in Midnight. The selected sidebar label is 7.00:1, 5.20:1 and 8.61:1 respectively. The selected edge marker meets 3:1 against the selected fill in all three palettes.

### 1.6 Presentation tokens (Current)

`css/appearance.css` applies these roles on public and dashboard surfaces. Engines without `backdrop-filter` use the opaque Solid fills, with the static Glass gradients available when the engine supports color mixing.

| Role | Solid and opaque fallback | Glass with filter support |
| --- | --- | --- |
| `--appearance-header`, `--appearance-header-filter` | Header base, no blur | 68% header base in Ivory, 84% in Emerald and Midnight, 16px blur |
| `--appearance-sidebar`, `--appearance-sidebar-filter` | Sidebar base, no blur | 82% sidebar base, 16px blur |
| `--appearance-public-card`, `--appearance-card`, `--appearance-card-filter` | Panel base on public cards, raised base on overview cards, no blur | 54% white in Ivory. In Emerald and Midnight, 71% opacity of the raised surface mixed with 8% foreground. Card blur is 14px |
| `--appearance-panel`, `--appearance-panel-filter` | Panel base, no blur | 67% panel fill in Ivory, 75% in Emerald and Midnight. Standalone informational panels use 14px blur |
| `--appearance-menu`, `--appearance-dialog`, `--appearance-overlay-filter` | Panel base, no blur | Menu and dialog fill are 78% and 84% in Ivory, respectively. Both use 88% in Emerald and Midnight. Overlay blur is 18px |
| `--appearance-input`, `--appearance-table` | Panel base for inputs and dense content | Public input fill mixed with 15% canvas. The workspace uses its own field tint and retains the opaque data fill on tables |
| `--appearance-success`, `--appearance-warning`, `--appearance-error`, `--appearance-info` | Opaque semantic fills | 96% semantic fills, without another blur layer |
| `--appearance-border`, `--appearance-sidebar-border` | Surface and sidebar edge colors | 74% surface edge and 35% sidebar foreground. Borders remain 1px |
| `--appearance-highlight`, `--appearance-sheen` | Subtle white edge at 7% and an inset 1px sheen | Inset 1px sheen at 72% white in Ivory and 30% foreground in Emerald and Midnight |
| `--appearance-card-shadow`, `--appearance-menu-shadow`, `--appearance-header-shadow`, `--appearance-sidebar-shadow` | Existing raised, overlay, header and sidebar elevation | Cards and overlays combine contact and ambient shadows. The header and sidebar combine an inset sheen with a soft directional shadow |
| `--appearance-scrim-filter` | Theme scrim without blur | 8px backdrop blur on native dialogs |
| `--appearance-atmosphere`, `--appearance-photo-veil` | No additional layer | A static 126° dashboard gradient. Ivory mixes 22% forest, 34% gold and 72% panel into its canvas at successive stops. Both dark palettes mix 54% selected-sidebar color and 23% accent into their canvas, then fade to the base canvas. The public veil layers 42% of the first stop and 36% of the middle stop over the existing photo tint, with a transparent center |
| `--appearance-banner-opacity`, `--appearance-banner-shadow` | 95% photo tint at the lighter stop, no extra shadow | 86% photo tint at the lighter stop, with an inset sheen and card shadow |

Use one backdrop filter per local surface. The public header retains its translucent tint while an open menu takes over the blur. Keep text and semantic action colors independent of surface opacity. Decorative orbs, moving atmospheric lighting and blur animation are prohibited.

### 1.7 Dashboard Glass layers (Current)

The root paints the same static atmospheric gradient continuously behind the dashboard, main content and footer. The workspace overrides these fills in Glass when backdrop filters are available. Each percentage is the opacity of the base tint before highlights.

| Component | Ivory | Emerald and Midnight | Finish |
| --- | --- | --- | --- |
| Header | 48% header base, 80% while scrolled | 57% header base, 88% while scrolled | 20px blur on the header's background layer. Menus blur independently while open |
| Sidebar | 78% deep banner tint | 55% deep banner tint | 20px blur, translucent rail edge and directional shade |
| Sidebar cards | 43% sidebar hover color | 43% sidebar hover color | Inset highlight and contact shadow over the frosted rail |
| Workspace panels | 36% panel base | 46% panel base | 14px blur on outer panels and a diagonal highlight |
| Overview cards | 34% card tint | 45% card tint | 14px blur, translucent border and layered shadows |
| Fields | 60% panel base | 67% panel base | 80% in the rail. Field outlines retain their control-edge token and native option fills stay opaque |
| Menus | 74% panel base | 80% panel base | 20px blur and layered shadows |
| Native dialogs | 69% panel base | 76% panel base | 20px blur and an 8px blurred scrim at 77% of the theme scrim opacity |

The Glass finish uses a diagonal highlight over header, panel, card and overlay tints. Use the opaque table fill on the actual table or apply `.dashboard-data-surface` to dense record blocks such as the mobile applicant cards. Search fields, labels and surrounding panels keep their own treatments.

## 2. Typography

**Current.** Tailwind's `font-sans` uses Clash Grotesk, then `system-ui, sans-serif`. `font-mono` uses Geist Mono, then `ui-monospace, Consolas, monospace`. The two upright variable WOFF2 faces default to `font-display: swap`. The public home hero uses the same preloaded Clash Grotesk file with `font-display: optional` to keep a late font swap from moving the layout. Clash Grotesk covers weights 200–700. Geist Mono covers 100–900. Use the type roles below for new UI.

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
| Action | 14px | 600 | `.dashboard-action` with a semantic variant |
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
| Page gutter | Public `px-4 sm:px-6 lg:px-8`. Dashboard workspace 16/24/32px by breakpoint |
| Button groups | `gap-2` (table rows, compact), `gap-3` (dialog or recovery actions) |
| Section vertical rhythm (public) | `py-14 md:py-16` on section content. Form pages have 24–56px block padding |

**Fixed sizes:** public header `h-16` (64px). Dashboard global header `h-16` (64px; the sidebar starts below it at ≥1024px). Sidebar 252px, collapsed rail 64px. The drawer uses up to 252px below 1024px. Icon chips `h-10 w-10` (public) and `h-11 w-11`/`h-12 w-12` (dashboard). Logo `h-9 w-9` (header, footer) and `h-10 w-10` (sidebar).

**Standard.** `--db-sidebar-expanded` is 252px and `--db-sidebar-collapsed` is 64px. The shell applies these tokens to the sidebar and content offset. `--db-header-height` is 64px. Desktop public button minimums use `--button-height-sm` (36px) and `--button-height` (40px). The `--touch-target` standard is 44px and applies to public action buttons below 768px or with a coarse pointer. Existing dashboard action sizes and sidebar widths are recorded above.

Standard dashboard actions, fields and feature buttons use a 40px minimum height at 1024px and above with a fine pointer, and a 44px minimum elsewhere. Action horizontal padding is 16px, and field padding is 12px. Record table cells use 10px vertical and 12px horizontal padding. Pagination uses the same action geometry.

Public password visibility buttons and footer links use `--touch-target` with a coarse pointer. The footer links have a 24px minimum in each dimension with a fine pointer. Focused table scroll regions use the dashboard's 2px outline with a 2px offset. Dashboard route, review queue, directory and shared academic loading states reserve an 8rem minimum block size.

## 4. Border radius

| Token (Tailwind) | px | Use |
| --- | --- | --- |
| `rounded-md` | 6 | Desktop nav links, in-field icon buttons (password toggle), sidebar close button |
| `--radius-button` / `rounded-lg` | 8 | **Buttons, inputs, selects, notices, icon buttons, table action buttons, public icon chips, the skip link** |
| `--radius-card` / `rounded-xl` | 12 | Card standard, icon chips, sidebar nav items and identity card |
| `--radius-card-lg` / `rounded-2xl` | 16 | Form cards, panels, overview cards, banner, dialogs and mobile menu |
| `rounded-full` | 9999 | Pills and the back-to-top button |

Standard button radius is 6–8px. Standard card radius is 12–16px. Current focus uses `--focus-width` (2px) and `--focus-offset` (2px).

## 5. Elevation (shadows)

| Level | Value | Use |
| --- | --- | --- |
| 0 | none | Inline elements, table rows |
| 1 | `--shadow-contact-quiet` = `0 1px 2px var(--shadow-contact)` | Contact shadow and public header at rest |
| 2–3 | `--shadow-raised` = contact shadow plus `0 12px 32px -16px var(--shadow-ink)` | Cards, dashboard panels, scrolled header and public primary hover |
| 4 | `--shadow-overlay` = `0 24px 48px -16px var(--shadow-ink)` | Public menu and dashboard dialog |
| Header | `--header-shadow` → `--header-shadow-scrolled` when `.is-scrolled` | Sticky header |

The dashboard state panels (loading, signed-out) use Tailwind `shadow-lg`. The `Modal` dialog (`.dashboard-dialog`, **Current**) uses level 4 on top of `--db-sheen`.

## 6. Z-index scale

| Value | Layer | Current owner |
| --- | --- | --- |
| `-10` | Fixed page background | `.site-bg` |
| `10` | Local stacking inside a component | Hero content |
| `30` | Sticky dashboard topbar | `.dashboard-topbar` |
| `40` | Floating buttons, mobile scrim | `.to-top`, dashboard mobile overlay |
| `50` | Sticky public header, dashboard sidebar | `.surface-header`, `.dashboard-sidebar` |
| `60` | Dropdowns and menus anchored to the header | Appearance, mobile and account menus, rail tooltips |
| `70` | Modal scrim + dialog. The **Current** `Modal` is a native `<dialog>` in the browser top layer, so it needs no z-index; keep `70` for any non-native overlay | `components/common/Modal.tsx` (top layer) |
| `80` | **Proposed:** toasts | (new Toast) |
| `100` | Skip link while focused | `.skip-link` |

Use only these values. Dropdowns inside page content need no z-index above `10`, unless they overlap the sticky header (then use `60`).

## 7. Icons

- Dashboard icon names (Current): home, user, users, wallet, clipboard, book, bell, settings, calendar, chart, receipt, lock, key, list, activity, star, menu, close, chevron, chevronDown, signout, shield, sidebar.
- These are inline SVG components, with no icon library. Public icons are in `components/common/Icons.tsx` and dashboard icons in `components/dashboard/DashboardIcon.tsx`. Add new icons to the matching file in the same style.
- Style: 24×24 `viewBox`, `fill="none"`, `stroke="currentColor"`, `strokeWidth 1.8`, round caps and joins, `aria-hidden`.
- Sizes: **20px** default (public); **19px** in the dashboard; **18px** inside fields; **14–15px** inline with `text-xs` text and in Appearance.
- Icons take their color from text (`currentColor`). Never hard-code an icon color.
- An icon-only button must have an `aria-label`. A decorative icon next to text needs nothing extra (`aria-hidden` is already in the base).

## 8. Motion

| Token | Duration | Current use |
| --- | --- | --- |
| `--motion-hero` | 450ms | Public hero, one opacity fade |
| `--motion-login` | 350ms | Login panel, one opacity fade |
| `--motion-sidebar` | 220ms | Synchronized rail resizing and content margin. Mobile drawer slides and fades with the scrim |
| `--motion-nav` | 180ms | Sidebar, public navigation and Appearance option hover or selection |
| `--motion-action` | 150ms | Button hover and press |
| `--motion-card` | 200ms | Interactive card elevation and border, back-to-top affordance |
| `--motion-dialog` | 220ms | Native dialog entrance with a small lift and scale |
| `--motion-dropdown` | 150ms | Header menus fade and move 4px |
| `--motion-content` | 200ms | First-view reveal in public sections |
| `--motion-notification` | 250ms | Existing status and success feedback |
| `--motion-fast`, `--motion-control` | 150ms, 200ms | Existing generic control timings |

Use `--ease-out` (`cubic-bezier(0.22, 1, 0.36, 1)`) for movement and `ease` for color or shadows. Entrance animations run on first entry and leave static content readable. Actions, navigation and authorization run immediately. Reduced motion disables nonessential entrances, transitions and lifts while keeping loading labels and status feedback. Secondary button states and the tertiary active underline use the 180ms navigation token. Functional actions use 150ms.

## 9. Breakpoints (mobile-first)

Tailwind breakpoint tokens are declared in `index.css`. At the default 16px root, 40, 48, 64, 80 and 96rem resolve to 640, 768, 1024, 1280 and 1536px.

| Name | Min width | What changes |
| --- | --- | --- |
| base | 0 | One column; 16px gutters (`px-4`) |
| `sm` | 640px | Two-column form grids. Workspace gutters reach 24px |
| `md` | 768px | Footer becomes a row; topbar identity block appears |
| `lg` | 1024px | Dashboard sidebar is pinned (otherwise an off-canvas drawer); hero becomes two columns; workspace gutters reach 32px |
| `min-[1152px]` | 1152px | Public header shows the full nav and auth buttons (below this, the hamburger menu) |
| `xl` | 1280px | Module grid becomes 3 columns and public nav link padding widens |
| `2xl` | 1536px | Tailwind's extra-wide breakpoint |

**Containers:** the public hero is capped at 82rem. Other public sections use their existing widths. Dashboard main `max-w-[1500px]`. Registration card `max-w-3xl`. Verification card `max-w-xl`. Login card `max-w-xl lg:max-w-md`. Dashboard state panel `max-w-md`.
