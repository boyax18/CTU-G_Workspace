# UI consistency audit

Baseline inspected 16 November 2026. Final reconciliation for UI-11 and UI-12 on 3 December 2026. **Resolved** indicates verified within the stated frontend scope. **Outside scope** records an existing limitation. **Pending** requires an authorized environment or owner. Ratios use the WCAG relative-luminance formula.

Severity uses **High** for accessibility failures or visible defects, **Medium** for inconsistencies and **Low** for polish.

| ID | Severity | Status | Evidence and remaining work |
| --- | --- | --- | --- |
| A-01 | High | Resolved | Dashboard accent text uses `--db-accent` from the active palette. The Batch 1 flat accent/on-raised minimum was 5.50:1. Focused browser checks cover composited text in both styles. |
| A-02 | High | Resolved | Public `--fg-error` uses the error foreground. The error foreground on the three notice surfaces measures 6.56:1, 8.19:1 and 7.92:1. |
| A-03 | Medium | Resolved | System-dark muted text is 6.70:1 on the raised panel. Against the maximum public photo overlay under a white image pixel it remains above 5:1. |
| A-04 | Medium | Resolved | The default keyboard outline is 2px with a 2px offset. Public actions and fields use `--fg-focus`. Dashboard controls use `--db-focus` and the sidebar sets a local contrast pair. |
| A-05 | Medium | Resolved | Shared action variants cover the review, directory, academic configuration, enrollment and governance interfaces. The two disabled legacy review implementations now use the same variants. The mounted paths are browser-tested and the legacy paths have source and gate coverage. |
| A-06 | High | Resolved | Both disabled legacy review confirmations use native `Modal.tsx`. Existing mounted confirmations exercise Escape, focus restoration and pending writes in the browser. The legacy routes were checked through source and feature-gate tests. |
| A-07 | Medium | Resolved | Error, warning, success and information each have distinct semantic colors. `ApiErrorNotice` now uses the error surface and keeps its existing copy, live announcement, focus and recovery controls. |
| A-08 | Medium | Outside scope | The copy standard explicitly retains established public and registration Title Case. New copy uses sentence case. A change to approved copy requires owner direction. |
| A-09 | High | Resolved | The public footer renders a single © glyph. The browser test checks the rendered copyright line. |
| A-10 | Low | Resolved | The initial browser theme color is Ivory and `ThemeProvider` updates it to the resolved palette canvas. |
| A-11 | Medium | Resolved in sampled flows | Shared touch targets include Appearance, public password toggles and footer actions. The password toggle and footer target were measured with a coarse pointer at 320 CSS pixels. Some bespoke compact controls still use local sizing. |
| A-12 | Low | Resolved | Email verification status uses an ellipsis and retains the status announcement. Registration code, recovery and response contract tests cover the existing flow. |
| A-13 | Low | Resolved | Hero and login entrances use opacity only. A stable login fragment keeps desktop entry at the hero start. Public section reveals run once. Appearance switching leaves those entrances finished, and reduced motion disables them. |
| A-14 | Medium | Resolved | Both disabled legacy review panels use shared fields, tables, dialog and semantic warning styles. Six-mode browser checks cover the mounted surfaces and fallback. |
| A-15 | Medium | Resolved in shared and priority flows | Dashboard route, applicant queue, directory and shared academic record loading blocks reserve 8rem, with a live status. The route probe holds the download and measures the reservation. Other compact feature statuses continue to use local space. |
| A-16 | Low | Resolved | The uneven desktop fluid overrides were removed. Responsive roles use the explicit scale in TOKENS.md §2. |
| A-17 | Low | Resolved in the type system | Shared headings, navigation, tables and technical values use the approved fonts and scale. Browser checks cover local font loading and representative overflow. Specialized captions and bespoke module controls retain their established type sizes. |
| A-18 | Low | Not applicable | The stray `useInView,.ts` has no importers and is absent from the production runtime. The tooling and placeholder-file cleanup is outside the UI roadmap. |
| A-19 | Low | Resolved | Public fields use opaque or recessed palette fills and the muted placeholder token. Keep visible labels with both styles. |
| A-20 | Low | Resolved | The field focus border and outline share `--fg-focus`. The tinted ring is a supplemental cue. |
| A-21 | High | Resolved | Public and dashboard primary actions use paired foregrounds and rest/hover/active fills. The minimum contrast across these states is 7.61:1. |
| A-22 | Medium | Resolved | Glass content containers became opaque whenever they contained a table or field. The old sidebar-card fill also concealed the rail beneath it. The outer queue, fields and role card now show their backdrops while the table and mobile records use the opaque fill. The header background and menus filter independently, and one root gradient continues through the footer. |
| A-23 | Medium | Resolved | Primary links now represent modules. Academic configuration has seven destinations, Group rating has a separate primary link when authorized, and account categories and school years use underlined tabs. Focused tests exercise the route map, exact permission hints, legacy links, keyboard states and browser history. |
| A-24 | High | Resolved | At 568×224 the account menu reached y=313 and End scrolled the page. It now scrolls internally within the viewport. The regression checks End, Escape, Tab and focus restoration. The 252px mobile drawer also keeps “Workspace” on one line by tightening the header gaps. |
| A-25 | Medium | Resolved | Both shells offer a skip link. Directory, review and shared academic data tables expose labelled horizontal scroll regions. Keyboard tests cover the public skip link and directory scrolling at 320 CSS pixels. |
| A-26 | Medium | Resolved | Four auth routes and dashboard feature views defer JavaScript. Denied direct routes request no protected feature chunk. A held and failed download exercises the reserved status and recovery while the shell stays usable. |
| A-27 | Medium | Pending physical acceptance | Local assets and frontend behavior were checked against loopback and mock data. The current authorized campus deployment, API connectivity and a second LAN device require owner verification. |

## Measurements and verification

The baseline and final production builds used the repository's `npm run build` script and Vite 8.3.5. Sizes are the build's decimal kilobytes.

| Output | Baseline raw / gzip | UI-11 raw / gzip |
| --- | --- | --- |
| Entry file | 631.59 / 166.56 kB | 339.94 / 102.69 kB |
| Entry plus initially preloaded JavaScript | 631.59 / 166.56 kB | 348.21 / 105.81 kB |
| CSS | 78.38 / 15.61 kB | 78.98 / 15.65 kB |
| Largest deferred feature | — | Access control panel, 85.51 / 20.38 kB |

The final build produced no large-chunk warning. Its font files are 47.22 kB (Clash Grotesk) and 71.21 kB (Geist Mono). Both load locally with `font-display: swap`. The campus photo is 325.25 kB. These are bundle measurements, with browser checks of loading, static blur, focus behavior and interaction transitions. Device latency and backdrop rendering cost were outside the measurements.

Checks cover the six palette/style combinations and representative public and dashboard views at widths from 320 to 1920 CSS pixels. A fresh Edge profile at 200% browser zoom reduced the same window from 1250 to 625 CSS pixels. The home, registration, recovery, reset, dashboard, directory and applicant reviews stayed within that width in Solid and Glass. Contrast checks composite ancestor fills, photo extremes and gradient stops for sampled text. Selected navigation, focus, native dialogs, responsive record views and reduced motion have separate checks. This is targeted verification against the applicable criteria. [WCAG 2.2](https://www.w3.org/TR/WCAG22/)

UI-12 final local run (3 December 2026, before the MT-03/MT-04 merge): `tsc -b` exit 0; `npm run lint` exit 0; `npm test` 323 passed, 0 failed; `npm run test:registration-ui` 237 passed, 0 failed; `vite build` exit 0 with the sizes above. No retries. After the MT-03/MT-04 merge (no frontend file changed) the build hashes were identical and the four real-stack scripts passed against disposable MySQL; see [Test Results](../testing/TEST_RESULTS.md) (3 December 2026) for counts, retries and the stale test drivers updated for UI-09 navigation.

The browser runs use intercepted same-origin mocks. Four standalone `*-live.mjs` scripts need an approved disposable backend, database and test credentials. Physical mobile keyboard behavior and campus LAN acceptance require the corresponding devices. On a second authorized campus LAN device, open the existing Workspace URL, check the campus image and both local fonts, switch the appearance, and sign in with an approved test account. Verify the expected dashboard reads and narrow layout without changing records or network settings.

## Approved task catalogue

| ID | Task | Status |
| --- | --- | --- |
| UI-01 | Frontend and reference inspection | Complete in the prior baseline |
| UI-02 | Existing design documentation | Complete and synchronized in UI-12 |
| UI-03 | Clash Grotesk and Geist Mono preparation | Complete. Local assets and font loading verified |
| UI-04 | Centralized design tokens | Complete. Tokens exercised in the appearance regression |
| UI-05 | Three complementary palettes | Complete. Light, System and Dark exercised |
| UI-06 | Typography implementation | Complete. Local faces and representative computed sizes verified |
| UI-07 | Public and authentication layouts | Complete. Responsive and mocked auth regression |
| UI-08 | Dashboard shell, appearance and motion | Complete. Solid, Glass, menus, rail and reduced motion verified |
| UI-09 | Hierarchical navigation and HDAC compatibility | Complete. Existing routes, aliases and permission boundaries covered |
| UI-10 | Functional buttons and shared components | Complete. Existing permitted actions and states covered |
| UI-11 | Responsive, accessibility and performance refinements | Complete. Automated checks and representative Edge zoom verification |
| UI-12 | Comprehensive regression, documentation and local commit | Complete locally (verification below; committed on `ronald`). Physical campus LAN acceptance pending |
