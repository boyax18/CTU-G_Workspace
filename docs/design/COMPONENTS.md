# Components and states

Reuse before you create. Each entry lists the file, the canonical markup or classes, and **every state**. Paths are relative to `frontend/src/`.

State vocabulary (every interactive element needs each one that applies): **Default · Hover · Active (pressed) · Focus-visible · Disabled · Loading · Error**.

---

## 1. Button: public surface (`components/common/Button.tsx`) — Current

```tsx
<Button>Save changes</Button>                      // variant="primary", size="md"
<Button variant="outline" size="sm">Sign In</Button>
<Button variant="secondary">Explore Services</Button>
<Button type="submit" loading={busy} fullWidth>{busy ? 'Saving…' : 'Save changes'}</Button>
```

Base classes include `btn btn-{variant} inline-flex items-center justify-center gap-2 border`. The base uses 15px/600 type, 8px corners and 40px minimum height. `btn-sm` uses a 36px minimum. Both use 44px minimum below 768px or with a coarse pointer. The default `type` is `"button"`. Pass `type="submit"` explicitly for form submits.

| State | primary | outline | secondary |
| --- | --- | --- | --- |
| Default | bg `--accent`, text `--on-accent` | transparent, `--outline-fg` text, `--outline-border` | `--secondary-bg`, `--secondary-fg`, `--secondary-border` |
| Hover | bg `--accent-hover` + `--shadow-raised` | bg `--outline-hover` | bg `--secondary-hover` |
| Active | `--accent-active` and `scale(0.98)` over 150ms | `--accent-pressed-surface` and the same press motion | `--accent-pressed-surface` and the same press motion |
| Focus-visible | 2px solid `--fg-focus`, offset 2px | same | same |
| Disabled | `--disabled-bg`, `--disabled-fg` and `cursor-not-allowed` | same | same |
| Loading | `loading` prop: disables the button and prepends a 16px `LoadingSpinner`. **Also change the label** to the present participle + `…` ("Signing in…") | same | same |

Rules:
- One primary button per view or form. Use `outline` or `secondary` for the rest.
- **There is no destructive variant (Proposed).** Add `danger` to `Button.tsx` when the first destructive public action is needed. Class `.btn-danger`: bg `#b91c1c`, hover `#991b1b`, white text (6.47:1), same focus ring. On the dashboard, see §2.
- Use the dashboard action classes in §2 within `.dashboard-app`.

## 2. Button: dashboard surface — Current classes, Standard composition

There is no dashboard button component yet. Copy these strings exactly. The shared classes provide a focus outline and reusable color states. Legacy actions are tracked in AUDIT A-05.

```tsx
// Primary
className="dashboard-primary-link inline-flex min-h-11 items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[color:var(--db-focus)] disabled:cursor-not-allowed disabled:opacity-50"
// Secondary (outline, matches the public .btn-outline)
className="dashboard-outline-button inline-flex min-h-11 items-center justify-center gap-2 rounded-lg border px-4 py-2 text-sm font-medium transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[color:var(--db-focus)] disabled:cursor-not-allowed disabled:opacity-50"
// Compact (table row actions): replace px-4 py-2 text-sm with px-3 py-2 text-xs
```

| State | Primary | Secondary |
| --- | --- | --- |
| Default | bg `--db-button` with `--db-button-fg` text | `--db-accent` text, `--db-outline-border` border |
| Hover | bg `--db-button-hover` (= `--accent-hover`) | bg `--db-accent-soft` |
| Active | `--db-button-active` | `--accent-pressed-surface` |
| Focus-visible | 2px `--db-focus` outline, offset 2px, in every theme and in the sidebar. Write it as `outline-[color:var(--db-focus)]`; without the `color:` hint Tailwind does not apply it | same |
| Disabled | `--disabled-bg` and `--disabled-fg` on shared classes. Retain `disabled:cursor-not-allowed` | same |
| Loading | disable the button and change its label ("Approving…"). Optionally add `<LoadingSpinner />` before the text | same |

**Destructive (Current since WF-02.04, `features/admin/ApplicantRejectionPanel.tsx`):** `bg-[#b91c1c] text-white hover:bg-[#991b1b]` (white on `#b91c1c` is about 6.5:1) + the same focus and disabled classes. Use it for the confirm button of reject, delete and deactivate actions, never for the button that opens the dialog.

**On-hero button (Current):** `dashboard-hero-button border px-4 py-2.5` uses the hero color tokens, an 8px radius, 14px/600 type and a focus outline that matches banner text. Use it only on `.dashboard-hero`.

## 3. Text input (`components/common/Input.tsx`) — Current

```tsx
<Input id="register-email" label="Email *" type="email" autoComplete="email"
  value={v} onChange={…} error={errors.email} announceError={false} />
```

- The label is rendered above the field (`fg-body mb-1.5 block` with 14px/500 label type), tied by `htmlFor` and `id`.
- Field: `field w-full rounded-lg px-3 py-2.5` with 16px/400 input type.
- `error` adds `.field-error`, `aria-invalid`, and `<p id="{id}-error" class="fg-error mt-1 text-xs">`, linked through `aria-describedby`.
- `announceError`: pass `false` when the form shows an `ApiErrorNotice` summary, so screen readers hear the error once.
- `rightAdornment`: in-field icon button, adds `pr-10`. Password toggle: `icon-btn flex h-8 w-8 items-center justify-center rounded-md`, `aria-label="Show password"`/`"Hide password"`, `aria-pressed`, `aria-controls`.

| State | Look |
| --- | --- |
| Default | `--field-bg`, 1px `--field-border`, `--fg-strong` text, `--placeholder` placeholder |
| Hover | no change (intentional) |
| Focus | border `--field-focus` + `box-shadow: 0 0 0 3px var(--field-ring)`. `:focus-visible` adds the 2px `--fg-focus` outline |
| Error | border `--fg-error`; on focus, ring of 25% `--error-fg`; error text below |
| Success | none. Don't add green "valid" states |
| Disabled | inherits from `<fieldset disabled>` or `disabled`. Add `disabled:cursor-not-allowed disabled:opacity-60` when a field is disabled on its own |
| Autofill | handled by `.field:-webkit-autofill` (`--autofill-bg`) |

**Select (Current):** a native `<select>` with the same `field w-full rounded-lg px-3 py-2.5` with 16px/400 input type, a separate `<label>` and the same error pattern (see the "Register as" select in `features/auth/RegisterPage.tsx`).

**Dashboard field (Current):** `<label className="dashboard-muted flex flex-col gap-1 text-xs">Search<input className="dashboard-panel w-52 rounded-lg border px-3 py-2 text-sm" … /></label>`. **Standard addition:** `focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[color:var(--db-focus)]`.

**OTP code field (Current, `VerifyEmailPage.tsx`):** `inputMode="numeric"`, `autoComplete="one-time-code"`, `pattern="[0-9]{6}"`, **no `maxLength`** (so pasted "123-456" still works). Normalize to digits in `onChange`.

## 4. Cards and panels

| Name | Classes | Use |
| --- | --- | --- |
| Public card | `surface-glass` with feature padding or `public-auth-panel` | Solid uses the panel base. Glass uses the translucent card fill and 14px blur. Covers public sections and public authentication cards |
| Lift card (public) | add `lift` | Clickable or showcase cards only |
| Dashboard panel | `dashboard-panel rounded-2xl border p-5` / `p-4 sm:p-6` / `p-6 sm:p-8` | Forms, filters, administrative screens and informational states. In Glass, standalone informational panels use the tinted panel fill and 14px blur. Tables and panels containing a table or form controls use the opaque data fill |
| Dashboard glass | `dashboard-glass rounded-2xl p-5` (border, `--db-sheen` + `--db-glass-shadow` are built in) | **Overview only.** Solid uses the opaque raised fill. Glass uses the translucent card fill and 14px blur |
| Module card (dashboard) | `dashboard-glass dashboard-module-card group rounded-2xl p-5 text-left transition-transform hover:-translate-y-0.5 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[color:var(--db-focus)]` on a `<button>` | Clickable navigation card on the dashboard overview |
| Stat card | `dashboard-panel rounded-2xl border p-5` → label `dashboard-muted text-xs font-semibold uppercase tracking-wide`, value `dashboard-heading type-statistic mt-3`, note `dashboard-muted mt-1 text-xs` | Overview metrics |
| Dashboard hero | `dashboard-hero relative overflow-hidden p-6 sm:p-8 lg:p-10` with `style={{ '--db-hero-photo': url(campus-building.jpg) }}` + the decorative `dashboard-hero-ring`. Text uses `.dashboard-hero-eyebrow`, `.type-section` heading, `.dashboard-hero-text` | Overview only. One per app. The theme overlay supports AA banner text over any crop of the photo |
| Icon chip | Public `chip-accent flex h-10 w-10 items-center justify-center rounded-lg`. Dashboard `dashboard-placeholder-icon flex h-11 w-11 items-center justify-center rounded-xl` | Leading icon on a card |

Hover is never the only affordance. Clickable cards are `<button>` or `<a>` elements with a visible text cue ("Open module space ›").

## 5. Notices and alerts

| Component | Markup | When |
| --- | --- | --- |
| `ApiErrorNotice` (`components/common/ApiErrorNotice.tsx`) — Current | `<ApiErrorNotice error={apiError}>{recovery buttons}</ApiErrorNotice>`: `.notice-error` block, `role="alert"`, focuses itself on mount, prints "Request reference: …" | **Every** failed API call and form-level validation summary on the public surface. Put recovery actions as children |
| Inline notice (public) — Current | `<p role="status" className="notice rounded-lg px-3 py-2 text-xs">` (or `p-3 text-sm`) | Non-error information that needs attention ("Security check refreshed…") |
| Inline status text — Current | `<p role="status" aria-live="polite" className="fg-body mt-4 text-sm">` (dashboard: `dashboard-panel rounded-lg border p-3 text-sm`) | Success or progress confirmations ("A new code was sent…") |
| Preview banner (dashboard) — Current | `rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950` | Mock or preview warnings only. Use `.dashboard-warning` for new warning surfaces |
| Error, warning and success blocks (dashboard) — Current (WF-02.03) | `dashboard-error-block` / `dashboard-warning` / `dashboard-success` + `rounded-xl border p-4 text-sm` (a result view may use `rounded-2xl p-6 sm:p-8`), with a leading text or icon mark (`!`, `✓`) so meaning is never color-only | New dashboard feedback. Errors use `role="alert"` (focus it with `tabIndex={-1}` after an action); the others use `role="status"`. `.dashboard-info` is available for informational feedback |

## 6. Dialog (confirmation): the `Modal` component — Current (WF-02.03)

`components/common/Modal.tsx` is implemented (17 Nov 2026) and first used by the WF-02.03 approval confirmation (`features/admin/ApplicantApprovalPanel.tsx`). Props: `open`, `title` (rendered as the h3 and the accessible name), `onClose`, `busy` (Escape is ignored while a request is in flight), optional `initialFocus`, `children` (the consequence text, linked with `aria-describedby`) and `actions`. Render it inside the dashboard so it inherits the `--db-*` tokens; style hook `.dashboard-dialog` in `dashboard.css`. The older inline confirmations in `features/admin/RegistrationReviewLivePanel.tsx` (gated off) still use `<section role="dialog">` (AUDIT A-06).

**`Modal` spec** (implemented as written; a reused dialog must keep it):
- Native `<dialog>` opened with `showModal()` (it provides inert background, Escape and top-layer stacking). Otherwise use z-index `70` with a focus trap.
- The `--db-scrim` scrim uses 8px backdrop blur in Glass. The panel uses `--appearance-dialog` with an 18px blur, a translucent border and a layered shadow in Glass. Solid uses an opaque fill and level-4 shadow. The panel classes are `dashboard-panel rounded-2xl border p-5 sm:p-6 w-[min(32rem,calc(100vw-2rem))]`.
- Enter with a 220ms fade, lift and scale. Reduced motion removes the entrance. Escape and Cancel act immediately.
- Structure: H3 title phrased as a question ("Confirm rejection?"), a consequence sentence ("This is a real account action and will be audited."), any required inputs, then actions right-aligned with `gap-3`: **Cancel (secondary, first in DOM)**, then confirm. The confirm button uses the destructive style for destructive actions and primary otherwise.
- Focus goes to the first field, or to Cancel for destructive actions. Escape and Cancel close it. Focus returns to the trigger.
- A dialog may be rendered already open (`<Modal open …>` mounted only while needed, as in WF-11.01 `LifecycleDialog`/`CorrectionDialog`). **Current since 25 Nov 2026:** a stale browser `close` event that arrives after the dialog was shown again (React StrictMode remount) is ignored, so it never dismisses the dialog.

## 7. Navigation

| Item | Current |
| --- | --- |
| Public header (`components/navigation/Navbar.tsx`) | `surface-header sticky top-0 z-50 h-16`. Nav buttons use `nav-link rounded-md px-2 py-2`; the active one has `aria-current="page"` (accent-soft bg). A scroll progress bar runs along the bottom edge |
| Public mobile menu | Hamburger below 1152px (`icon-btn size-11 rounded-lg`, `aria-expanded`, `aria-controls`). `.mobile-menu[data-open]` dropdown. Closes on outside pointer-down, Escape or item choice |
| Dashboard shell layout (`components/dashboard/DashboardShell.tsx`, Dashboard Shell v0.1) | One shell for every role: a **full-width global header** on top, the sidebar below it on the left, and the main column (breadcrumb/context row, page header, module outlet, footer) on the right |
| Global header | `dashboard-topbar sticky top-0 z-30 border-b`: drawer button (<1024px) or collapse toggle (≥1024px, `aria-expanded`, `aria-controls="workspace-sidebar"`), logo + "CTU-G Workspace" / "Ginatilan Campus", academic-period context (≥768px in the header, in the breadcrumb row below; "not yet configured" until academic periods exist), Appearance at all widths, user menu. Search and Alerts from the v0.1 wireframe are **not shown** until their workflows exist |
| User menu (`components/dashboard/UserMenu.tsx`) | Menu button (`aria-haspopup="menu"`, `aria-expanded`) with a user icon, CTU-G ID and roles (≥768px). `role="menu"` panel at `z-[60]`: the Account utility links (My profile, Account settings when permitted) and "Sign out of Workspace". Enter/Space/ArrowDown open on the first item, ArrowUp on the last; arrows, Home and End move; Escape closes and returns focus; Tab or an outside click closes |
| Dashboard sidebar (`components/dashboard/DashboardNavigation.tsx`) | 252px pinned below the header at 1024px and up. The 64px icon rail keeps accessible link labels and shows tooltips on hover or focus. At smaller widths, the scroll-contained drawer shows full labels. Groups come from the registry and render as `role="group"` with a `.dashboard-nav-group` label (12px/500 in sentence case); a group with no permitted link is not rendered. Links use `dashboard-nav-link type-nav min-h-11 rounded-xl px-3 py-2.5`; the active one gets `.dashboard-nav-active` (`--db-sidebar-active` tint, `--db-sidebar-active-fg` text, 3px inset bar `--db-sidebar-bar`) and `aria-current="page"`. The sidebar and mobile drawer use the style-aware `--db-sidebar` fill; its text uses `--db-sidebar-text`, `.dashboard-sidebar-strong` and `.dashboard-nav-group`. Unfinished modules carry a `.dashboard-nav-soon` "Soon" badge. The footer holds the Account utility links, the identity card and Sign out |
| Dashboard drawer behavior | Opening focuses the close button ("Close navigation"). Tab and Shift+Tab are trapped inside the drawer; the header and main column are `inert` and document scrolling is locked. Escape, the close button or the scrim closes it and focus returns to "Open navigation"; choosing a link closes it; widening to ≥1024px closes it. The scrim is a `<button aria-label="Close navigation overlay">` |
| Breadcrumbs and page header (`components/dashboard/PageHeader.tsx`) | `<nav aria-label="Breadcrumb">` with an `<ol>`: Dashboard (link) / group label (text) / page (`aria-current="page"`). `PageHeader` renders the view's **only `h1`** (`.type-module`), the registry description (`.dashboard-muted.type-copy`), an optional status badge ("Soon") and an optional quick-action slot |
| Shared states (`components/dashboard/DashboardStates.tsx`) | `DashboardState` (panel + icon chip + `h2` + muted text + optional secondary button) and its presets: `AccessDenied` ("This section is unavailable"), `ModuleUnavailable` ("This module is not available yet", for "Soon" modules) and `NoModules` ("No modules are available to your account yet") |
| Overview widgets (`features/dashboard/SessionDashboardPage.tsx`) | "At a glance" shows only permitted, **working** widgets and never counts the API does not provide (today: the Pending applications link card). "Your modules" lists every permitted module by group as cards with an "Available" or "Soon" text badge |
| Skip link | `.dashboard-skip-link` → `#workspace-main` (main has `tabIndex={-1}`) |

Add new dashboard views only through the registry in `features/dashboard/navigation.ts`: a `DASHBOARD_NAV_ITEMS` entry with its group, label, icon, one-sentence description, exact catalogue permission code(s) and `integration` (`'shell'` when the page works, `'planned'` otherwise). Every code must exist in `backend/apps/access_control/catalogue/v2_0.json` (unit-tested); a proposed link with no catalogue code is left out, not invented.

## 8. Small components

| Component | Current |
| --- | --- |
| `AppearanceControl` | A single icon-and-chevron menu button on each header. Two labelled groups contain `menuitemradio` options. Color theme offers Light, System and Dark. Visual style offers Solid and Glass with descriptions. A checkmark and `aria-checked` identify each selection. Options apply immediately and leave the menu open. Arrow keys and Home/End move focus, Enter or Space selects, Escape returns focus, and Tab or an outside press dismisses. Menus use the active style. |
| `LoadingSpinner` | 16px SVG, `animate-spin`, `role="status"`, `aria-label="Loading"`. Use it only inside buttons or next to a short inline label |
| `Reveal` | First-view public section entrance. The observer disconnects after entry. Core content stays visible and reduced motion disables the animation. |
| Pill | `pill w-fit rounded-full px-3.5 py-1.5 text-xs font-medium` (hero campus label) |
| Step badge | `step-badge` (`--accent` background with `--on-accent` text) for numbered steps (How it works) |
| Back to top | `ScrollToTop` (`.to-top`, a 44px circle with a progress ring). Public layout only |
| Links | `link-accent` (accent, underline on hover), `link-muted` (muted → accent on hover). Dashboard inline links use `.dashboard-accent` (`--db-accent`) with `font-semibold` |

## 8a. Academic Configuration record views — Current (30 Nov 2026)

Shared by the Academic Configuration interfaces (`features/academic/config/configUi.tsx`; hooks in
`configHooks.ts`, helpers in `configHelpers.ts`). Reuse them for any new dashboard list of records.

| Component | Use | Rules |
| --- | --- | --- |
| `RecordManager<T>` | Create form + searchable, filterable, paginated table + row actions | Search is debounced ~300 ms; filters apply at once and return to page 1; previous rows stay dimmed while new results load. Row actions in this order: View, Edit, status change, Delete (only when the server reports `can_delete`) or Retire. Dismissing an edit returns focus to its row's Edit button. Delete and Retire always confirm and state the consequence and audit |
| `DataTable<T>` | A record table (PATTERNS §6 classes) | The wrapper is `relative overflow-x-auto`: **`relative` is required** so the visually-hidden (`sr-only`, absolutely positioned) labels inside row buttons stay inside the scroll container; without it they widen the page at 360 px |
| `SearchableSelect` | A filter box above a native `<select>` (accessible "searchable dropdown") | Visible label; the filter keeps the current value listed; native keyboard behaviour |
| `AdviserInput` (`DefinitionTabs.tsx`, 1 Dec 2026) | Class section Instructor search and optional Adviser selection | A debounced directory lookup precedes a native `<select>`. The selected instructor stays visible during search and result changes. Select **Not assigned** to clear the adviser. |
| `DetailsDialog` / `FormDialog` / `ConfirmDialog` | View, edit and confirm on the shared `Modal` | Refusals stay inside the dialog; field errors inline |
| `SubjectPicker` (`CurriculaTab.tsx`) | Independent searchable multiple selection | Selected items stay listed with individual Remove buttons when the search is cleared |
| `RecordManager` / `FormDialog` `validate` prop | Client checks shared by the create form and the edit dialog | A non-empty `{field: message}` result blocks the request, shows the messages inline and focuses the first invalid field; the server still decides |
| `ReadinessPanel` (`ReadinessPanel.tsx`, revised 1 Dec 2026) | Per-class-section academic readiness inside Instructor subject assignments | Paginated 50 rows; counts cover the complete assessed population; never claims campus-wide readiness. The former `Generator`, `IndividualOffering` and `MisCodeDialog` were removed with Subject offerings (AC-V03) |
| `InstructorPicker`, `SectionPicker`, `SubjectPicker` (`InstructorAssignmentsTab.tsx`, 1 Dec 2026) | Instructor subject assignments form (AC-V05) | Searchable radio list of eligible Instructors; debounced Class section search above a native `<select>`; curriculum subjects searchable by MIS code, subject code or title with a **Selected subjects** table (MIS Code, Subject Code, Title / Description, Remove). Assigned, inactive or MIS-less subjects are listed but cannot be selected. One atomic **Assign subjects** request |
| Instructor subject assignments table (`InstructorAssignmentsTab.tsx`) | `DataTable` with columns Instructor, MIS Code, Subject Code, Title / Description, Class Section, Actions | Title / Description is its own column right after Subject Code, never combined with the code; Reassign / Revoke / History per row |
| `PendingRequirementsBlock` (`periodAndAssignments.tsx`) | Reassign and Revoke dialogs | Pending clearance requirements disable the action and show the subject, class section, MIS code, current instructor and a count only |

Subject MIS code input (MIS Code policy, 2 Dec 2026): optional when creating. When editing a Subject without a code
it is editable, with the hint "Once saved it cannot be changed or removed". A recorded code is shown disabled and
read only, with the hint "Recorded. A MIS code cannot be changed or removed.", and it is never sent again. The
server refusal `mis_code_immutable` has fixed copy.

Subject Units input (`UnitInput`, revised 2 Dec 2026 AC-V06; supersedes the AC-R01 lecture/laboratory pair): one
editable `<input type="number" inputMode="decimal" min="0" max="30" step="0.1">` labelled **Units**, never a dropdown
and never disabled by another field. An empty field stays empty (sent as null, never zero); text the browser cannot
read as a number is flagged and refused, not discarded; more than one decimal place or a value outside 0–30 is
refused, never rounded. Units display with one decimal place (`formatUnits`: "3.0", "1.5"; null shows "—"). `StatusBadge` also names readiness states: Ready, Incomplete, Not configured.

## 8b. Mini-feature buttons, Enrollment records and Account Directory tables — Current (2 Dec 2026)

| Component | Use | Rules |
| --- | --- | --- |
| `MiniFeatureTabs` (`components/dashboard/MiniFeatureTabs.tsx`) | The Academic Configuration tab design as a shared component: School Years in Enrollment Verification, Student / Instructor in the Account Directory | Same classes as `AcademicSettingsPanel` (selected: `dashboard-primary-link`; others: `dashboard-outline-button border`; `min-h-11 rounded-lg px-3 py-2`). WAI-ARIA tabs: one tab stop, ArrowLeft/ArrowRight wrap, Home/End, selection follows focus. Tab ids are `${idBase}-tab-${id}`; the caller renders one `role="tabpanel"` with id `${idBase}-panel` labelled by the selected tab. `AcademicSettingsPanel` keeps its own identical markup. `size="sm"` (MT-03) is the third navigation level inside a mini-feature: same type scale and states, no bottom rule |
| `EnrollmentHistory` (`features/onboarding/EnrollmentHistory.tsx`) | The Student's finalized records by School Year (MT-01) | Rendered only after the Active semester is finalized, or while no semester is Active. Buttons come from real records only; the current School Year is selected by default. Each semester is a bordered section with a `<dl>` (School Year, Semester, Course, Year Level, Class Section, Student Classification, Enrollment Status) and a `DataTable`-class table: MIS Code, Subject Code, Title / Description, Units (right-aligned, `tabular-nums`, one decimal place, "—" when none), Class Section, Instructor, then the subject count and total Units. A semester without a record is a dashed section reading "Not enrolled" |
| Account Directory tables (`features/admin/AccountDirectoryPanel.tsx`) | Student and Instructor tables (MT-02) | Student: CTU-G ID, Full Name, Class Section, Roles, Status, Actions. Instructor: CTU-G ID, Full Name, Roles, Status, Actions. Class Section text: the section name, "Enrolled · no class section", "Not enrolled" or "No active semester". Status uses `AccountStatusBadge`; the action is a "View" link (accessible name "View account for CTU-G ID …"). A warning note counts eligible accounts holding neither role. Search, status filter and pagination stay server-side per table |

## 8c. Access Control Management and My signature — Current (2 Dec 2026)

| Component | Use | Rules |
| --- | --- | --- |
| `AccessControlPanel` (`features/access-control/AccessControlPanel.tsx`) | MT-03: the single Access control management page | Five `MiniFeatureTabs`: Roles, Role assignments, Role permissions, Account overrides, Permission catalogue. Sub-tabs (`size="sm"`, shown only when more than one is available): School Admin / Ordinary roles / Custom roles, and Allow (Grant) / Deny and revoke. Each tab and sub-tab needs its exact code and build flag. The selected tab is kept in `?tab=` with `replaceState`; former view ids open their tab. The embedded School Admin panel uses the h3 "School Admin assignments" under the page's h2 |
| `RolesTab`, `CustomRoleAssignmentsTab`, `PermissionCatalogueTab` | MT-03 record views | `DataTable`, `StatusBadge`, `Field`, `Pager` and `DetailsDialog` from §8a. System roles show the badge "System · Protected" and no Edit; nothing offers Delete. The assignment table is CTU-G ID, Full Name, Assigned Roles, Status, Actions (**Manage**, or the restriction in words). The catalogue is read only: protection badges Governance · Protected / Blocked / Ordinary plus "Custom-role eligible" |
| `ReasonDialog` / `ReasonSelect` (`features/access-control/accessControlUi.tsx`) | Any MT-03 write | A required native `<select>` of the six fixed audit reason codes (never free text), inline "Choose a reason." when empty. One request per confirmation behind an in-flight guard; refusals stay inside the dialog with fixed copy (`accessControlErrors.ts`, from the 409 reason code). WF-03.02–03.04 dialogs embed `ReasonSelect` in their existing `Modal` |
| `useKeyedLoad` (`features/access-control/useKeyedLoad.ts`) | Lists keyed by search, filters and page | Loading is derived from the request key (no synchronous state in an effect); the previous rows stay visible and dimmed while the next request runs |
| `RolePermissionsPanel` (revised) | WF-03.02 under MT-03 | `SearchableSelect` role selector, Service and Assignment filters, sections per service (`dashboard-eyebrow` heading with "n of m assigned"), Assigned / Not assigned badges and protection badges (Governance · Protected, Not eligible for custom roles, Restricted). Grant/Revoke buttons carry the permission code in their accessible name. One change per confirmation |
| `MySignaturePanel` (`features/signatures/MySignaturePanel.tsx`) | MT-04 "My signature" (account menu, `clearance.signatures.self.manage`) | Current signature (Active badge, version, source, last updated), Draw / Upload sub-tabs, a preview of exactly what will be stored, Save or Replace (confirmed), Deactivate (destructive confirmation), and a History `DataTable` (Version, Source, Status, Saved, Deactivated, Image). Images come only from the owner-only `api/v1/signatures/me/<id>/image/` |
| `SignaturePad` | Drawing area inside `MySignaturePanel` | A 600×200 canvas scaled to the width (`touch-none`, pointer events for mouse, pen and touch), dark ink `#1e293b`, Clear button. Upload is the keyboard alternative. **Exception:** the drawing area and every signature image sit on white paper (`bg-white`) in all three themes so dark ink stays visible |


Build each only when a task requires it, and place it where listed:

| Component | Location | Spec |
| --- | --- | --- |
| `Skeleton` | `components/common/Skeleton.tsx` + `.skeleton` in `dashboard.css` | PATTERNS.md §5.1 |
| `EmptyState` | `components/dashboard/EmptyState.tsx` | PATTERNS.md §5.2 |
| `Toast` | `components/common/Toast.tsx` | PATTERNS.md §4. z-index 80 |
| `DashboardButton` | `components/dashboard/DashboardButton.tsx` | Wraps the §2 class strings (variants `primary`, `secondary`, `danger`; sizes `md`, `sm`; `loading`) |
| `StatusBadge` | `components/dashboard/StatusBadge.tsx` | `inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium` + `--db-{kind}-*` + a leading dot or icon. The text always names the status ("Pending", "Approved", "Rejected") |
