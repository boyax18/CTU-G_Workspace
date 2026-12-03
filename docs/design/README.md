# CTU-G Workspace — Design Reference (for AI agents and frontend developers)

_Updated 3 December 2026 for UI-09 and UI-10. React 19 and Tailwind CSS 4 use plain-CSS palette and typography tokens._

This folder is the single design source for UI work. It records **what the current UI actually uses** (exact values, class names, file paths) and the **rules for new work**, so every screen looks and behaves the same no matter who or what builds it.

Agents: follow the exact values and class names here. Do not interpret adjectives ("modern", "clean"). If something you need is not covered, copy the closest existing pattern and list the gap in your report. Do not invent a new token or style.

## Files

| File | Use it for |
| --- | --- |
| [TOKENS.md](TOKENS.md) | Ivory, Emerald and Midnight palettes for public and dashboard surfaces, type scale, spacing, radius, elevation, z-index, icons, motion, breakpoints |
| [COMPONENTS.md](COMPONENTS.md) | Existing components and canonical class strings, with every state (default, hover, active, focus-visible, disabled, loading, error) |
| [PATTERNS.md](PATTERNS.md) | Layouts, responsive behavior, forms and validation, feedback, loading, empty and error states, tables, permission-gated UI, accessibility, microcopy |
| [Dashboard shell and navigation](CTU-G_Workspace_Dashboard_Shell_and_Role-Based_Navigation_Design_v0.1.md) | Approved visual foundation, current module catalogue and historical role navigation proposals |
| [AUDIT.md](AUDIT.md) | Inconsistencies and defects found in the current UI, with proposed fixes. Read it before touching an affected area |

## Status labels used in these docs

- **Current**: present in the code today. Follow it exactly.
- **Standard**: the rule for new code. Where the current code differs, the difference is listed in AUDIT.md.
- **Proposed**: a value or component that does not exist yet. Use it only when your task needs it, add it in the location named, and say so in your report.

These docs are a reference. They do **not** authorize changing approved screens, copy or workflows. Registration, OTP and review copy is owner-approved (see `docs/workflows/`). Do not reword or restyle it unless the task asks for it.

## Step 1: pick the surface

The app has two visual surfaces with **surface-specific components with shared color and style preferences**. Each surface supports Solid and Glass.

| | Public surface | Dashboard surface |
| --- | --- | --- |
| Routes | `/`, `/register`, `/register/verify`, `/forgot-password`, `/reset-password`, 404 | `/dashboard` (all `?view=` pages) |
| Layout | `layouts/PublicLayout.tsx` | `layouts/DashboardLayout.tsx` → `components/dashboard/DashboardShell.tsx` |
| Tokens and classes | `css/theme.css`: `--fg-*`, `--accent*`, `.surface-glass`, `.fg-*`, `.btn-*`, `.field` | `css/dashboard.css`: `--db-*`, `.dashboard-panel`, `.dashboard-heading`, `.dashboard-muted`, `.dashboard-eyebrow` |
| Look | Tinted campus photo, responsive hero and form panels | Primary modules in the sidebar, horizontal feature buttons, underlined category tabs and readable data surfaces |
| Motion | One-time entrance, menu and focus feedback | Drawer, rail, menu, card and dialog motion |

New authenticated module pages (clearance, SSG finance, announcements and the rest) belong on the **dashboard surface**.

## The 15 rules that matter most

1. Use the existing tokens and classes (TOKENS.md). Never write a raw hex value or a Tailwind palette color (`text-emerald-700`, `bg-amber-50`) in new code unless TOKENS.md lists it as the current value for that exact role.
2. Every color must work in all **three themes**: Light (Ivory), System on a dark OS (Emerald, `html.dark`) and explicit Dark (Midnight, `html.dark.theme-black`). Check each palette with Solid and Glass.
3. Text contrast must meet WCAG AA: 4.5:1 for text under 18.66px bold or 24px regular, 3:1 for large text and UI boundaries. AUDIT.md lists the current failures. Don't copy them.
4. Never use color as the only signal. Pair it with text or an icon (for example, "Integration pending" text, not just a gray card).
5. Use the type roles and Tailwind scale in TOKENS.md §2. Apply Clash Grotesk to interface text and Geist Mono to technical values.
6. Use the 4px spacing grid. Keep approved existing component spacing where necessary.
7. Every interactive element needs all of these states: default, hover, active, focus-visible, disabled, and loading where it triggers a request (COMPONENTS.md).
8. Focus is always visible: a 2px outline with a 2px offset. Never `outline: none` without a replacement ring.
9. Forms: the label is always visible above the field; a placeholder is never the label. Validate on submit, clear a field's error when it changes, and focus the first invalid field (PATTERNS.md §3).
10. Every data view ships with loading, empty, error and permission-denied states (PATTERNS.md §5).
11. Show only modules and actions that the session's **exact permission codes** allow. UI hints never authorize; Django checks every request (PATTERNS.md §7).
12. Destructive or account-changing actions always get a confirmation that states the consequence and that the action is audited.
13. Security copy must not reveal whether an ID or email exists. Reuse the generic conflict message.
14. Use interaction-driven motion and the documented rail transition. Respect `prefers-reduced-motion`. Keep atmospheric gradients static.
15. Use semantic HTML: `<button>` for actions, `<a>` for navigation, a single `h1` per view, and no skipped heading levels.

## Explicit don'ts

- Use surface-specific component classes and the shared appearance layer.
- Use the approved, locally served Clash Grotesk and Geist Mono pairing with its fallback stacks. Follow the font preparation instructions in TOKENS.md §2.
- Use semantic foreground and background tokens for each palette.
- Don't center-align paragraphs longer than two lines. Centered text is limited to the hero column, short form footers and empty states.
- Don't let content shift while it loads. Reserve the space (PATTERNS.md §5).
- Don't rely on hover alone for an affordance. Touch devices have no hover.
- Keep data records and form fields stationary during updates. Use the documented entrance for the public sign-in panel.
- Don't use `z-index` values outside the scale in TOKENS.md §6.
- Don't use a spinner for a whole-page or whole-panel wait over about 300ms. Spinners belong inside buttons.
- Don't show raw error codes, stack traces or backend messages. A request reference is fine.
- Don't automatically retry POST, PUT or DELETE requests. Offer an explicit recovery action instead.
- Store only the appearance preferences (`ctug-theme` and `ctug-style`) in `localStorage`.
- Don't create a clickable `<div>`.
- Don't reword owner-approved copy (registration, OTP, conflict and review messages).

## Pre-merge checklist for any UI change

- [ ] Correct surface chosen, and only that surface's tokens and classes used
- [ ] Checked in all six appearances at 360px, 768px, 1024px and 1440px widths
- [ ] Contrast meets AA for all new text and icon pairs (record any measured ratio in your report)
- [ ] Keyboard only: every action is reachable, focus is visible, Escape closes overlays, and focus returns to the trigger
- [ ] Loading, empty, error and permission-denied states exist and keep the layout stable
- [ ] Copy follows PATTERNS.md §9 (case, verbs, ellipsis `…`, dates `en-PH`)
- [ ] `prefers-reduced-motion` tested (OS setting or DevTools emulation)
- [ ] No new hex values, z-index values or font sizes outside the tokens, unless recorded as **Proposed** in your report
- [ ] `npm run lint` and `npm run build` pass in `frontend/`
