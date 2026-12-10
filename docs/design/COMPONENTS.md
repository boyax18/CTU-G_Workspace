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

## 2. Functional actions on the dashboard (Current)

Combine `.dashboard-action` with one variant.

| Category | Variant | Typical actions |
| --- | --- | --- |
| Primary | `.dashboard-primary-link` | Create, Save, Submit, Approve |
| Secondary | `.dashboard-outline-button` | Edit, Apply filters, Refresh, Export |
| Tertiary | `.dashboard-tertiary-button` | View, Back, Cancel |
| Destructive | `.dashboard-destructive-button` | Confirm deletion, rejection or revocation |

All use the shared 40px desktop or 44px touch height, 8px radius, 14px/600 title and 150ms color transition. The disabled foreground and fill stay legible. Keep the existing disabled state and loading label while a request runs. Icon-only controls retain an accessible name. Preserve the confirm step and audit wording for sensitive actions. The special `.dashboard-hero-button` uses the banner's foreground and focus tokens.

## 3. Text input (`components/common/Input.tsx`) — Current

```tsx
<Input id="register-email" label="Email *" type="email" autoComplete="email"
  value={v} onChange={…} error={errors.email} announceError={false} />
```

- The label is rendered above the field (`fg-body mb-1.5 block` with 14px/500 label type), tied by `htmlFor` and `id`.
- Field: `field w-full rounded-lg px-3 py-2.5` with 16px/400 input type.
- `error` adds `.field-error`, `aria-invalid`, and `<p id="{id}-error" class="fg-error mt-1 text-xs">`, linked through `aria-describedby`.
- `announceError`: pass `false` when the form shows an `ApiErrorNotice` summary, so screen readers hear the error once.
- `rightAdornment`: in-field content, with extra input padding.
- **PasswordInput (Current).** The shared wrapper around `Input` supplies one Show/Hide button per field and hides Edge's native reveal control on that field. The icon transitions from `--fg-muted` to `--fg-accent` with `--motion-control`. The button keeps the public keyboard focus outline and the coarse-pointer target. Clearing the password returns the field to its masked state.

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

**Dashboard fields.** Use `.dashboard-panel.dashboard-field`, a visible `.dashboard-field-label` above the control and the existing help/error association. `DashboardSearchField` adds the shared leading search icon to a native search input and passes its ref and input attributes through. The tinted field stays separate from the enclosing Glass panel. Invalid fields use the semantic error edge. Disabled and read-only controls use the raised opaque fill.

**OTP code field (Current, `VerifyEmailPage.tsx`):** `inputMode="numeric"`, `autoComplete="one-time-code"`, `pattern="[0-9]{6}"`, **no `maxLength`** (so pasted "123-456" still works). Normalize to digits in `onChange`.

**PasswordStrength (Current).** Registration, recovery and the Django Admin password-change form use `components/common/PasswordStrength.tsx`. Three cumulative segments use the public error, warning and success colors. The password input describes the meter's polite status, which names the strength and gives one message. Keep the existing visibility control and link confirmation feedback to the confirmation field.

## 4. Cards and panels

| Name | Classes | Use |
| --- | --- | --- |
| Public card | `surface-glass` with feature padding or `public-auth-panel` | Solid uses the panel base. Glass uses the translucent card fill and 14px blur. Covers public sections and public authentication cards |
| Lift card (public) | add `lift` | Clickable or showcase cards only |
| Dashboard panel | `dashboard-panel rounded-2xl border p-5` / `p-4 sm:p-6` / `p-6 sm:p-8` | Outer forms, filters, administrative screens and informational states. In Glass, outer panels use a tinted fill, diagonal highlight and 14px blur. Their tables and inner `dashboard-data-surface` records keep the opaque data fill |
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
| Preview banner (dashboard) — Current | `dashboard-warning rounded-xl border p-4 text-sm` | Mock or preview warnings only |
| Error, warning and success blocks (dashboard) — Current (WF-02.03) | `dashboard-error-block` / `dashboard-warning` / `dashboard-success` + `rounded-xl border p-4 text-sm` (a result view may use `rounded-2xl p-6 sm:p-8`), with a leading text or icon mark (`!`, `✓`) so meaning is never color-only | New dashboard feedback. Errors use `role="alert"` (focus it with `tabIndex={-1}` after an action); the others use `role="status"`. `.dashboard-info` is available for informational feedback |

## 6. Dialog (confirmation): the `Modal` component — Current (WF-02.03)

`components/common/Modal.tsx` is implemented (17 Nov 2026) and first used by the WF-02.03 approval confirmation (`features/admin/ApplicantApprovalPanel.tsx`). Props: `open`, `title` (rendered as the h3 and the accessible name), `onClose`, `busy` (Escape is ignored while a request is in flight), optional `initialFocus`, `children` (the consequence text, linked with `aria-describedby`) and `actions`. Render it inside the dashboard so it inherits the `--db-*` tokens. The style hook is `.dashboard-dialog`. The disabled legacy live review and preview also use this component (AUDIT A-06).

**`Modal` spec** (implemented as written; a reused dialog must keep it):
- Native `<dialog>` opened with `showModal()` (it provides inert background, Escape and top-layer stacking). Otherwise use z-index `70` with a focus trap.
- Glass uses a tinted and blurred scrim at 8px and a separate dialog tint at 20px blur, with a translucent panel border and layered shadow. Solid uses an opaque panel fill and level-4 shadow. The panel classes are `dashboard-panel rounded-2xl border p-5 sm:p-6 w-[min(32rem,calc(100vw-2rem))]`.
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
| User menu (`components/dashboard/UserMenu.tsx`) | Menu button (`aria-haspopup="menu"`, `aria-expanded`) with a user icon, CTU-G ID and roles (≥768px). `role="menu"` panel at `z-[60]`: the Account utility links (My profile, My signature and Account settings when permitted) and "Sign out of Workspace". Enter/Space/ArrowDown open on the first item, ArrowUp on the last; arrows, Home and End move; Escape closes and returns focus; Tab or an outside click closes |
| Dashboard sidebar | `DashboardNavigation` renders one link per permitted primary module. The 252px expanded rail, 64px collapsed rail and mobile drawer retain their keyboard and tooltip behavior. Planned modules keep the Soon badge. |
| Dashboard drawer behavior | Opening focuses the close button ("Close navigation"). Tab and Shift+Tab are trapped inside the drawer; the header and main column are `inert` and document scrolling is locked. Escape, the close button or the scrim closes it and focus returns to "Open navigation"; choosing a link closes it; widening to ≥1024px closes it. The scrim is a `<button aria-label="Close navigation overlay">` |
| Breadcrumbs and page header (`components/dashboard/PageHeader.tsx`) | `<nav aria-label="Breadcrumb">` with an `<ol>`: Dashboard (link) / group label (text) / page (`aria-current="page"`). `PageHeader` renders the view's **only `h1`** (`.type-module`), the registry description (`.dashboard-muted.type-copy`), an optional status badge ("Soon") and an optional quick-action slot |
| Shared states (`components/dashboard/DashboardStates.tsx`) | `DashboardState` (panel + icon chip + `h2` + muted text + optional secondary button) and its presets: `AccessDenied` ("This section is unavailable"), `ModuleUnavailable` ("This module is not available yet", for "Soon" modules) and `NoModules` ("No modules are available to your account yet") |
| Overview widgets (`features/dashboard/SessionDashboardPage.tsx`) | "At a glance" shows only permitted, **working** widgets and never counts the API does not provide (today: the Pending applications link card). "Your modules" lists one card per permitted primary module with an "Available" or "Soon" text badge |
| Skip link | Shared `.skip-link` becomes visible on focus. Public points to `#public-main` and dashboard points to `#workspace-main`. Both main landmarks have `tabIndex={-1}` |

Add new dashboard views only through the registry in `features/dashboard/navigation.ts`: a `DASHBOARD_NAV_ITEMS` entry with its group, label, icon, one-sentence description, exact catalogue permission code(s) and `integration` (`'shell'` when the page works, `'planned'` otherwise). Every code must exist in `backend/apps/access_control/catalogue/v2_0.json` (unit-tested); a proposed link with no catalogue code is left out, not invented.

**Secondary and tertiary tabs.** Reuse `MiniFeatureTabs`. At module level it renders real links with selection and one tab stop. Arrow keys wrap, Home and End jump, and the active panel is labelled by its tab. The small variant adds the active underline for category or operation choices. A single direct route skips the module tab row.

**Records and feedback.** `.dashboard-record-table` sets consistent cells and separators over the opaque data fill. The directory, review queue and shared academic record tables use a labelled, focusable `.dashboard-table-scroll` region when rendered as tables. `.dashboard-pagination` arranges the existing controls and retains accessible names. `.dashboard-status-label` takes a semantic status tone. The account menu caps its height below the sticky header, scrolls within its own panel and continues Tab traversal from the trigger.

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

**MT-05 (4 Dec 2026):** Subjects have no MIS code input. The `SubjectPicker` **Selected subjects** table has the
columns Subject Code, Title / Description, Units, MIS Code and Action.
- A new class gets a required "MIS code of the {code} class" input, checked by `classMisCodeError` and for duplicates
  within the batch.
- An existing class shows its code read only, with the label "Recorded for this class".
- The assignments table adds "Enter MIS code" or "Correct MIS code" (`MisCodeDialog` in `periodAndAssignments.tsx`)
  while the class's `mis_code_editable` is true.

*Superseded by MT-05:* Subject MIS code input (MIS Code policy, 2 Dec 2026): optional when creating. When editing a Subject without a code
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
| Account Directory tables (`features/admin/AccountDirectoryPanel.tsx`) | Student and Instructor tables (MT-02) | Student: CTU-G ID, Full Name, Class Section, Roles, Status, Actions. Instructor: CTU-G ID, Full Name, Roles, Status, Actions. Class Section text: the section name, "Enrolled · no class section", "Not enrolled" or "No active semester". Status uses `AccountStatusBadge`; the action is a "View" link (accessible name "View account for CTU-G ID …"). A warning note counts eligible accounts holding neither role. Search, status filter and pagination stay server-side per table. MT-02.01: administrator, governance and the signed-in account are listed like any other; their detail shows a muted read-only note ("…cannot be changed here") in Account status and no status control or assisted recovery |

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


## 8d. Clearance operations (WF-06 Phase 3) — Current (10 Dec 2026)

Source: `features/clearance/`. Every view below sits on the dashboard surface. The clearance paper (`ClearanceDocument`) is a document, not a panel. Like the receipt, it is white paper in all three themes.

| Component | Use | Rules |
| --- | --- | --- |
| `StateBadge` (`clearanceUi.tsx`) | A requirement's display state | `badgeClass` with a text label and a leading mark, never colour alone:<br>• ● Signed (`dashboard-accent`);<br>• ◐ Pending and ○ Available (`dashboard-heading`);<br>• ! Rejected (`dashboard-error`);<br>• dashed muted ■ Locked, ▣ Superseded, ▣ Legacy record. |
| `ClearanceStatusBadge` (`clearanceUi.tsx`) | A clearance's status | ✓ Cleared (`dashboard-accent`) or ◐ In progress |
| `RequirementTable` (`clearanceUi.tsx`) | My clearance; Clearance monitoring details | A scrollable `dashboard-record-table`, minimum 640 px, with a visually hidden caption. Columns: Requirement (row header, subject code in `type-code`), Signatory, Status (`StateBadge`), Details (`RequirementNote`: signed time, quoted rejection remarks, request time or the locked reason) and optional Actions. With `people`, monitoring adds the assignee, the approval evidence (method, role, signature version) and an ordered request history. |
| `Figure` (`clearanceUi.tsx`) | Summary counts (progress, monitoring totals) | A bordered `dt`/`dd` pair with `type-statistic` |
| `MyClearancePanel` | CL-03/05 Student view | Period selector, status, settlement, signature progress, the Automatic signatures section (Student and Treasurer lines, with links to My signature and My organizational fee), outstanding requirements, history, a single "Request clearance" action (confirmed in a `Modal` that lists what will be requested) and "Request again" for rejected rows only. "Preview document" opens `ClearanceViewer`. |
| `SigningConsentSection` | CL-04, inside My signature | One card per purpose the account may grant. It shows the full statement, a required checkbox ("I have read this statement and give my consent for this purpose only."), then Give consent / Revoke consent, each sent once. Status text reads "Consent given" or "No active consent". The section states: "Saving a signature is not consent, and receipts are never signed automatically." |
| `ClearanceReviewsPanel` | CL-06/07 signatory queues | `MiniFeatureTabs` for Subject, Departmental and Advisory; filters; Pending / Signed / Rejected history; per-row Approve and Reject (Reject requires remarks). Batch approval acts only on explicitly ticked rows and reports refused items one by one. Row actions and checkboxes follow each row's `can_decide` hint. Without a saved signature, a warning links to My signature. |
| `ClearanceMonitoringPanel` | CL-08 School Admin | Filters (period, school year, course, section, status, search), `Figure` totals and a table. Details open in a read-only dialog with no signature images and no actions. |
| `ClearanceViewer` | The document dialog | A native `<dialog>` (Escape closes; focus returns to the opener). The paper is scaled to fit (`ResizeObserver`, scale 0.25–1) and is never clipped. Controls sit outside the paper. Download PDF and Print appear only when `downloadable`; while in progress the preview carries an "in progress" note. A failed signature image shows a note; the line then shows the printed name. |
| `ClearanceDocument` | The DEPARTMENTAL CLEARANCE form (`css/clearance.css`, scoped to `.ctug-clearance`) | The two copies are identical and rendered from one record, separated by a dashed "STUDENT'S COPY" divider. Specifications:<br>• paper 210 mm wide, 4 mm padding;<br>• Times New Roman 8.5 pt;<br>• subject table columns 13 / 50 / 22 / 15 %, with at least nine rows; more rows extend both copies;<br>• left blocks: Treasurer, Computer Lab, Class Adviser; right blocks: Student, Organization Adviser, Chairperson.<br>Signature images overlay the printed names, as in the original form. |
| `clearancePdf` | PDF download | Reuses the FIN-03 JPEG-page PDF architecture on Legal portrait (215.9 × 355.6 mm) with 3 mm margins. Pages are cut only at row or block boundaries. The receipt's code and design are unchanged. Printing uses `@page clearance-legal` (Legal, 3 mm). |

**Paper reset (`css/clearance.css`).** The dashboard table rules (`.dashboard-app table` background and the `th`/`td` font size, weight, line height, letter spacing and text transform) also match tables inside the clearance paper. In Dark mode they made the form's tables dark: contrast 1.65 on the paper, with the row heights changed. `.ctug-clearance` therefore resets `.cl-info` and `.cl-subjects` to a transparent background, and its cells inherit the paper's typography. Any future paper document with tables must keep the same reset.

## 8e. Financial reports (WF-07 FIN-08) — Current (10 Dec 2026)

Source: `features/finance/`. The panel and the viewer are on the dashboard surface. The report paper is a document: white paper in all three themes and both appearances, like the receipt and the clearance. The receipt and clearance designs are unchanged.

| Component | Use | Rules |
| --- | --- | --- |
| `FinancialReportsPanel` | Reports → Financial reports | `MiniFeatureTabs` over the report types the server allows for the selected role context. Each type shows only the filters it accepts (`REPORT_FILTERS`): school year, semester ("Whole school year"; "All school years" for Student payment history), optional From/To dates, and as applicable course, class section, payment status, transaction kind, category and a student search. Errors use `Field` and `FailureText`; the first invalid field receives focus. A note under Generate states that dates filter activity only and that balances are the current position. States: loading (`role="status"`), failure with Try again, no allowed report, no school year. |
| `ReportViewer` | The report dialog | The FIN-03 receipt-viewer frame (native `<dialog>`; Escape closes; focus returns). The 216 mm pages are scaled to fit and never clipped. Controls (Download PDF, Print, Close) sit outside the paper, with the page and record counts. Before Download PDF or Print, the report is requested again with the same filters; if its content changed, the new report replaces the preview with a notice and nothing outdated is exported. |
| `ReportDocument` (`ReportPages`, `ReportMeasure`) | The report paper (`css/report.css`, scoped to `.ctug-report`) | Pages 216 × 330 mm with 12 mm padding; Times New Roman 9 pt; the clearance's institutional header (CTU logo, campus, Bagong Pilipinas logo) on page 1, a running header on later pages, and a footer on every page with "Page X of N", the generation time and the responsible account. Tables use fixed column widths (`colgroup`); amounts are right-aligned with tabular numerals. Section headings are `h5` under the `h4` title. |
| `reportPages` | Pagination (pure) | Each piece is measured once, unscaled, at the printed width (192 mm). Blocks are kept whole. Tables split between rows; continuations repeat the heading and column header, and the totals row stays with the last rows. Every record appears exactly once (unit-tested). |
| `reportPdf` | PDF download | Reuses the FIN-03 JPEG-page writer (`buildPagedJpegPdf`) on a 216 × 330 mm page with no extra margin (the paper has its own), at most 150 pages. Printing uses `@page financial-report`. |

The report paper keeps the paper reset above: `.ctug-report table` is transparent and its cells inherit the paper's typography.

## 8f. Payment reversal reconciliation (WF-06/WF-07 INT-02) — Current (10 Dec 2026)

Source: `features/clearance/`, `features/finance/MyOrganizationalFeePanel.tsx`, `features/onboarding/`. These views add to the 8d components. They do not change the approved clearance document or the receipt.

| Component | Use | Rules |
| --- | --- | --- |
| Correction notice | My clearance, Clearance monitoring details, My organizational fee, Enrollment Verification | Says why the clearance is no longer valid and what must happen next: the fee must be settled again and the Department Chairperson must approve again. Other signatures are kept.<br>• My clearance and monitoring: a bordered `dashboard-warning` block with `role="status"`, a leading `!` mark (`aria-hidden`), a bold heading, and the reversal reference in `type-id`.<br>• My organizational fee: the same block, shown only while the fee is not Paid and a payment is reversed, with "Open My clearance".<br>• Enrollment Verification: a `dashboard-warning` paragraph (`role="status"`) on the previous clearance's record, and one `dashboard-heading` paragraph under "Clearance required" for the `previous_correction_required` basis.<br>Copy approved for earlier tasks is unchanged; each notice is an additional paragraph. |
| "Correction required" status | My clearance `Figure`; monitoring rows, status filter and summary | Text label, never colour alone. In monitoring rows it is a `dashboard-status-label dashboard-warning` badge. The summary's "In progress" note counts corrections. |
| `CompletionHistory` (`MyClearancePanel`) | Earlier completions | Shown only when a completion was invalidated. Each row has "Completion N", its completion time and its validity ("currently valid" or "not valid since …"). Only an invalidated completion has "View record", which opens `ClearanceViewer` for that completion. |
| `InvalidMark` (`ClearanceViewer`) | A historical completion that is no longer valid | An `aria-hidden` overlay inside `.clearance-viewer-paper`, with two marks (one per copy): **NOT VALID**, "Completion N · invalidated <time>" and "after a payment reversal". It reuses the FIN-06 REVERSED mark convention: the receipt's red (`#cc0000`) border and text on white, unrotated and opaque. A visible `role="status"` paragraph outside the paper carries the same information for assistive technology. The overlay lives only in the viewer, never inside `ClearanceDocument` or its print copy. Download PDF and Print stay disabled because the server reports `downloadable: false`, and no print copy is rendered. The dialog title adds "· completion N". |

Build each only when a task requires it, and place it where listed:

| Component | Location | Spec |
| --- | --- | --- |
| `Skeleton` | `components/common/Skeleton.tsx` + `.skeleton` in `dashboard.css` | PATTERNS.md §5.1 |
| `EmptyState` | `components/dashboard/EmptyState.tsx` | PATTERNS.md §5.2 |
| `Toast` | `components/common/Toast.tsx` | PATTERNS.md §4. z-index 80 |
| `DashboardButton` | `components/dashboard/DashboardButton.tsx` | Wraps the §2 class strings (variants `primary`, `secondary`, `danger`; sizes `md`, `sm`; `loading`) |
| `StatusBadge` | `components/dashboard/StatusBadge.tsx` | `inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium` + `--db-{kind}-*` + a leading dot or icon. The text always names the status ("Pending", "Approved", "Rejected") |
