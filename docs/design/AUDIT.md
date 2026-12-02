# UI consistency audit

Baseline inspected 16 November 2026. Revalidated for UI-02 through UI-06 on 2 December 2026. **Resolved** entries were checked in the Batch 1 scope. **Partial** and **Open** entries still apply. Ratios below use the WCAG 2.x relative-luminance formula.

Severity uses **High** for accessibility failures or visible defects, **Medium** for inconsistencies and **Low** for polish.

| ID | Severity | Status | Evidence and remaining work |
| --- | --- | --- | --- |
| A-01 | High | Resolved | Dashboard accent text uses `--db-accent` from the active palette. The smallest accent/on-raised ratio across the three palettes is 5.50:1. |
| A-02 | High | Resolved | Public `--fg-error` uses the error foreground. The error foreground on the three notice surfaces measures 6.56:1, 8.19:1 and 7.92:1. |
| A-03 | Medium | Resolved | System-dark muted text is 6.70:1 on the raised panel. Against the maximum public photo overlay under a white image pixel it remains above 5:1. |
| A-04 | Medium | Resolved | The default keyboard outline is 2px with a 2px offset. Public actions and fields use `--fg-focus`. Dashboard controls use `--db-focus` and the sidebar sets a local contrast pair. |
| A-05 | Medium | Partial | Shared dashboard actions have focus, disabled colors and press states. Legacy dashboard action sizes and some disabled treatments still vary. |
| A-06 | High | Partial | Native `Modal.tsx` handles focus and Escape for mounted confirmations. Inline confirmations in gated `RegistrationReviewLivePanel.tsx` still need migration before activation. |
| A-07 | Medium | Resolved | Error, warning, success and information each have distinct semantic colors. `ApiErrorNotice` now uses the error surface and keeps its existing copy, live announcement, focus and recovery controls. |
| A-08 | Medium | Open | Mixed capitalization remains in existing public and registration labels. New text follows sentence case, and approved messages keep their wording. |
| A-09 | High | Open | The footer copyright encoding issue is outside the visual foundation. |
| A-10 | Low | Resolved | The initial browser theme color is Ivory and `ThemeProvider` updates it to the resolved palette canvas. |
| A-11 | Medium | Partial | Public shared buttons reach 44px below 768px and with a coarse pointer. Theme selector options and some compact controls retain smaller hit areas. |
| A-12 | Low | Open | The verification progress string uses three dots. It remains part of the existing copy. |
| A-13 | Low | Open | The existing 900ms reveal continues to replay on the public home page. Reduced motion uses the existing fade. |
| A-14 | Medium | Partial | Shared public and dashboard roles now map to one palette per appearance. The gated legacy review panels retain local palette classes. |
| A-15 | Medium | Open | Legacy text-only loading states still need skeletons or reserved space when those views are next updated. |
| A-16 | Low | Resolved | The uneven desktop fluid overrides were removed. Responsive roles use the explicit scale in TOKENS.md §2. |
| A-17 | Low | Partial | Shared branding, module titles, sidebar navigation and tabs use documented type roles. Some legacy captions and bespoke module controls still use local typography. |
| A-18 | Low | Open | Placeholder files and the stray `useInView,.ts` filename remain outside this batch. |
| A-19 | Low | Resolved | Public fields use opaque panel fills and the muted placeholder token. The minimum flat field/placeholder ratio across the themes exceeds 6:1. Keep visible labels. |
| A-20 | Low | Resolved | The field focus border and outline share `--fg-focus`. The tinted ring is a supplemental cue. |
| A-21 | High | Resolved | Public and dashboard primary actions use paired foregrounds and rest/hover/active fills. The minimum contrast across these states is 7.61:1. |
