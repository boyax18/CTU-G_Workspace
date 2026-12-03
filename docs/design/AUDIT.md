# UI consistency audit

Baseline inspected 16 November 2026. Revalidated for UI-09 and UI-10 on 3 December 2026. **Resolved** entries were checked in the visual foundation or shell scope. **Partial** and **Open** entries still apply. Ratios below use the WCAG 2.x relative-luminance formula.

Severity uses **High** for accessibility failures or visible defects, **Medium** for inconsistencies and **Low** for polish.

| ID | Severity | Status | Evidence and remaining work |
| --- | --- | --- | --- |
| A-01 | High | Resolved | Dashboard accent text uses `--db-accent` from the active palette. The Batch 1 flat accent/on-raised minimum was 5.50:1. Focused browser checks cover composited text in both styles. |
| A-02 | High | Resolved | Public `--fg-error` uses the error foreground. The error foreground on the three notice surfaces measures 6.56:1, 8.19:1 and 7.92:1. |
| A-03 | Medium | Resolved | System-dark muted text is 6.70:1 on the raised panel. Against the maximum public photo overlay under a white image pixel it remains above 5:1. |
| A-04 | Medium | Resolved | The default keyboard outline is 2px with a 2px offset. Public actions and fields use `--fg-focus`. Dashboard controls use `--db-focus` and the sidebar sets a local contrast pair. |
| A-05 | Medium | Partial | Shared actions now use four documented variants with 40px desktop and 44px touch sizes. Review, directory, academic configuration, enrollment and governance controls reuse the variants. Some gated legacy screens still use local classes. |
| A-06 | High | Partial | Native `Modal.tsx` handles focus and Escape for mounted confirmations. Inline confirmations in gated `RegistrationReviewLivePanel.tsx` still need migration before activation. |
| A-07 | Medium | Resolved | Error, warning, success and information each have distinct semantic colors. `ApiErrorNotice` now uses the error surface and keeps its existing copy, live announcement, focus and recovery controls. |
| A-08 | Medium | Open | Mixed capitalization remains in existing public and registration labels. New text follows sentence case, and approved messages keep their wording. |
| A-09 | High | Open | The footer copyright encoding issue is outside the visual foundation. |
| A-10 | Low | Resolved | The initial browser theme color is Ivory and `ThemeProvider` updates it to the resolved palette canvas. |
| A-11 | Medium | Partial | Public shared buttons reach 44px below 768px and with a coarse pointer. Appearance now uses 44px triggers and options. Some legacy compact controls still have smaller hit areas. |
| A-12 | Low | Open | The verification progress string uses three dots. It remains part of the existing copy. |
| A-13 | Low | Resolved | Hero and login entrances use 450ms and 350ms. Public section reveals run once. Appearance switching leaves those entrances finished, and reduced motion disables them. |
| A-14 | Medium | Partial | Shared public and dashboard roles now map to one palette per appearance. The gated legacy review panels retain local palette classes. |
| A-15 | Medium | Open | Legacy text-only loading states still need skeletons or reserved space when those views are next updated. |
| A-16 | Low | Resolved | The uneven desktop fluid overrides were removed. Responsive roles use the explicit scale in TOKENS.md §2. |
| A-17 | Low | Partial | Shared branding, module titles, sidebar navigation and tabs use documented type roles. Some legacy captions and bespoke module controls still use local typography. |
| A-18 | Low | Open | Placeholder files and the stray `useInView,.ts` filename remain outside this batch. |
| A-19 | Low | Resolved | Public fields use opaque or recessed palette fills and the muted placeholder token. Keep visible labels with both styles. |
| A-20 | Low | Resolved | The field focus border and outline share `--fg-focus`. The tinted ring is a supplemental cue. |
| A-21 | High | Resolved | Public and dashboard primary actions use paired foregrounds and rest/hover/active fills. The minimum contrast across these states is 7.61:1. |
| A-22 | Medium | Resolved | Glass content containers became opaque whenever they contained a table or field. The old sidebar-card fill also concealed the rail beneath it. The outer queue, fields and role card now show their backdrops while the table and mobile records use the opaque fill. The header background and menus filter independently, and one root gradient continues through the footer. |
| A-23 | Medium | Resolved | Primary links now represent modules. Academic configuration has seven destinations, Group rating has a separate primary link when authorized, and account categories and school years use underlined tabs. Focused tests exercise the route map, exact permission hints, legacy links, keyboard states and browser history. |

Appearance verification includes all six palette/style combinations, mobile menus, exact rail dimensions, native dialogs and the simulated opaque fallback. The captured School Admin, Student and Technical Super Admin screens use mocked sessions and data. The capability comparison against `093c9df` covered all 33 route entries and five legacy Access control aliases. All 323 frontend tests and the 133-test focused browser run passed. A separate applicant-detail run also passed the added role-switch record-scope check. Physical campus LAN and the comprehensive UI-12 regression remain open.
