# Patterns and rules

## 1. Page layouts

### 1.1 Public form page (Current)

```tsx
<section className="public-auth-frame max-w-3xl" aria-labelledby="x-title">
  <div className="surface-glass public-auth-panel">
    <p className="fg-accent text-xs font-semibold uppercase tracking-widest">CTU-G Workspace</p>
    <h1 id="x-title" className="fg-strong type-auth-heading mt-2">…</h1>
    <p className="fg-muted mt-2 text-sm leading-relaxed">One-sentence purpose.</p>
    <form noValidate className="mt-6 space-y-6">…</form>
  </div>
</section>
```
Use `max-w-xl` for verification and `max-w-md` for recovery and the reset pointer. Put the back link last: `link-accent block text-center text-sm`.

### 1.2 Public home sections (Current)
The hero uses `.public-hero-layout` and the styled `#login-panel` card. The `#login` fragment lands at the hero start on desktop and at the card in stacked layouts. The fragment anchor sets the Tab starting point before the card. On-page Sign In controls focus the first field or the signed-in Dashboard button without a second scroll. The card reserves the form's space when a session check replaces its contents. The home hero preloads Clash Grotesk and keeps its fallback for that visit if the font arrives after the first layout. `screen-section` gives public home sections room below the sticky 64px header. Desktop with a fine pointer uses proximity snapping and preserves natural scrolling through tall sections. Touch, tablet and reduced-motion layouts scroll natively. Add new section IDs through the existing constants and navigation registry.

### 1.3 Dashboard view (Current: `features/dashboard/SessionDashboardPage.tsx`)

```tsx
// The shell renders <Breadcrumbs/> and <PageHeader title={activeModule.label} description={item.description}/>.
<div className="space-y-5">
  <section className="dashboard-panel rounded-2xl border p-4 sm:p-6" aria-labelledby="…">
    <h2 id="…" className="dashboard-heading type-section">Pending applications</h2>
    …
  </section>
</div>
```
**Current surfaces.** The dashboard uses the shared Ivory, Emerald or Midnight palette. Use `.dashboard-panel` for outer workspace panels and `.dashboard-glass` for raised overview cards. In Glass, the outer panels show the same static canvas as the rail and footer. Applicant reviews keeps its filter area translucent and uses an opaque fill on the table and mobile records. Apply `.dashboard-data-surface` at the dense record level. Keep campus photography in the dashboard welcome banner and on public pages. Verify composited contrast where text sits over photography or translucent surfaces.

The shell (Dashboard Shell v0.1) supplies the global header, the breadcrumb/context row and the page `h1` from the navigation registry (label and description), plus the `<main>`. Views never render their own page title: they start at `h2` for their sections. Use `.dashboard-eyebrow` only for small group labels inside a view (for example the module groups on the dashboard).

## 2. Responsive rules

| Pattern | Below the breakpoint | At or above it |
| --- | --- | --- |
| Public nav | Hamburger → dropdown menu (`<1152px`) | Inline nav + Sign In / Get Started |
| Dashboard nav | Off-canvas drawer + scrim (`<1024px`) | Pinned 252px sidebar with a 64px rail |
| Hero | Stacked, centered (`<1024px`) | Two columns: text left, login card right |
| Card grids | 1 column | `sm:grid-cols-2` → `lg:grid-cols-4` (public services), `sm:grid-cols-2 xl:grid-cols-3` (dashboard modules), `sm:grid-cols-2 lg:grid-cols-3` (stats) |
| Form fields | 1 column | `sm:grid-cols-2` |
| Button rows | `flex-col` full width (hero) or `flex-wrap gap-3` | `sm:flex-row` |
| Tables | `overflow-x-auto` wrapper; the table keeps `min-w-[580px]` | Full width |
| Appearance | Header control with a viewport-clamped dropdown | Header control with its dropdown aligned to the trigger |
| Typography | Below 768px, public hero 40px and dashboard module title 28px | From 768px, 52px and 30px. From 1024px, 64px and 32px. See TOKENS.md §2 for other roles |

Aim for 44×44px touch targets. Public buttons, footer actions, password visibility toggles, Appearance controls and dashboard actions use the touch minimum. Check the applicable 24px minimum and spacing for compact controls (AUDIT A-11).

Check representative pages from 320 CSS pixels, including short landscape and desktop. Keep horizontal scrolling local to content that needs two dimensions. Provide a visible keyboard focus outline and an accessible name on table scroll regions. The account dropdown scrolls within the space below the sticky header.

**Current management flow.** The H1 names the active module. Follow it with secondary feature buttons, any existing tertiary category tabs, the search/filter toolbar and permitted actions, records or forms, then pagination. Omit the secondary row for a single destination. Use wrapping navigation on small screens. Keep long tables inside their scroll wrapper or reuse their mobile record list. Keep selection, validation and request behavior with the feature that owns it.

## 3. Forms and validation (Standard, matching the current registration and login forms)

1. **Labels are always visible** above the field. Placeholders are optional examples ("Enter your CTU-G ID"), never the label.
2. **Required marking:** append ` *` to required labels and ` (optional)` to optional ones, and say once near the top: "Fields marked * are required." (`fg-muted text-xs`).
3. **Helper text:** below the field or group, `fg-muted mt-3 text-xs leading-relaxed`, linked with `aria-describedby` (see `register-credentials-hint`).
4. **Validation timing:** validate **on submit**. When a field changes, clear that field's error (and the form-level failure). Don't validate on every keystroke. Don't add blur validation to existing approved forms.
   New-password forms provide immediate strength and confirmation feedback and block submission when the password is Weak or the confirmation differs. Django makes the final decision.
5. **On a failed submit:** set field errors, show an `ApiErrorNotice` summary ("Check the highlighted registration fields."), pass `announceError={false}` to the fields, and **focus the first invalid field**.
6. **Error messages** are specific and actionable, in the shape "what is wrong + how to fix it": "Please enter your CTU-G ID.", "Enter the six-digit code from your email." Never "Invalid input".
7. **The submit button stays enabled**. Disable it only while a request is in flight, while a throttle countdown runs, or while a hard prerequisite is missing (for example, no code has been delivered yet). A disabled button needs visible text that explains why ("Try again in 42 seconds.").
8. **Double-submit guard:** an `inFlight` ref plus the `loading` state. Wrap fields in `<fieldset disabled={loading}>` while submitting, and set `aria-busy` on the form.
9. **Secrets:** clear password and OTP inputs after conflict, security, delivery or uncertain outcomes. Keep the safe values so the user can correct them.
10. **Group long forms** in `<fieldset>` + `<legend>` sections numbered "01 — Login Credentials", "02 — Personal Information".
11. Use `noValidate` on the `<form>`. Validation is handled in code so the messages stay consistent.
12. Use correct `autoComplete` values (`username`, `email`, `new-password`, `current-password`, `given-name`, `family-name`, `one-time-code`).

## 4. Feedback: which pattern to use

| Situation | Pattern | Notes |
| --- | --- | --- |
| A field is wrong | Inline field error | §3 |
| A form or request failed | `ApiErrorNotice` at the top of the form, focused, with **recovery buttons** inside ("Refresh security check", "Check registration status", "Try again") | Never auto-retry a write |
| An action succeeded and the page stays | Inline `role="status"` text near the action ("A new code was sent. The earlier code is no longer valid.") | |
| An action succeeded and the context changes | A replacement result view with a heading ("Registration submitted"), focused | |
| A background or non-blocking success | **Proposed** toast: bottom-right, z-index 80, `role="status"`, auto-dismisses after **4s** (pauses on hover or focus), close button, slides in 200ms | Never toast errors that need action |
| A persistent page-level condition (preview mode, maintenance) | Banner at the top of the view (`role="status"`) | |
| An account-changing or destructive action | Confirmation dialog (COMPONENTS.md §6) stating the consequence and that it is audited | Confirm button: destructive style for reject, delete or deactivate |
| A wait over about 1s | Button loading label + spinner. Over about 3s, add a status line ("Checking your registration…") | |
| Rate limited (429) | Countdown text "Try again in N seconds." + disable the action until it ends | Seconds come from the server (`retryAfter`) |
| Uncertain outcome (network failure or timeout after a write) | State that completion could not be confirmed + an explicit "Check status" action | Never assume success or failure |

## 5. Loading, empty, error and edge states (required for every data view)

### 5.1 Loading
- Use a `role="status"` line. The dashboard route, review queue, school directory and shared academic record loaders reserve at least 8rem to keep surrounding content stable during the initial wait. An existing compact status line can remain during an in-place refresh.
- Keep the shell visible while a route loads. `RouteContent` gives a failed route an alert and a Reload page action. The session, permission, workflow availability and student gate checks run before their protected feature is rendered.
- Use static placeholders where a view needs further space reservation. Keep any decorative placeholder out of the accessibility tree and use one status announcement.

### 5.2 Empty
`dashboard-panel rounded-2xl border p-6` + an optional icon chip + an `h4` (`dashboard-heading font-semibold`) + one muted sentence explaining why it is empty + a primary action **only if the user is permitted to take one**. Filtered-empty and truly-empty states are different: "No matching pending registrations on this page." vs "No additional module spaces yet".

### 5.3 Error
Say in plain language what failed and offer a recovery action ("We could not verify your session." + **Try again**). Show the request reference when one exists. Never show raw codes, exceptions or backend text.

### 5.4 Permission denied or unavailable (Current)
"This section is unavailable" + "Your current session does not report the required module permission." + **Return to dashboard**. Keep the message neutral.

### 5.5 Overflow and formatting
- Long single-line values (names, IDs, roles in the sidebar and topbar): `truncate` + `min-w-0` on the flex child. Add a `title` attribute when the full value is otherwise unavailable.
- Lists: paginate server-side (the review queue uses 20 per page, with Previous / Page N / Next). Disable Next when the page has fewer than the page size.
- Dates: `toLocaleDateString('en-PH', { year: 'numeric', month: 'short', day: 'numeric' })` → "Nov 16, 2026".
- Numbers: `Intl.NumberFormat('en-PH')`. Currency (**Proposed**, for SSG finance): `Intl.NumberFormat('en-PH', { style: 'currency', currency: 'PHP' })` → "₱1,250.00". Keep amounts right-aligned with `tabular-nums`.
- Counts: show exact numbers (no "1.2k" abbreviations). Volumes are small and records are official.

### 5.6 Optimistic UI
**Not allowed** for account, permission, review, clearance or financial actions. Update the UI only after the server confirms. Optimistic updates are allowed only for local view state (filters, appearance preferences, a collapsed panel).

## 6. Tables (Current: the registration review queue)

```tsx
<div className="overflow-x-auto">
  <table className="w-full min-w-[580px] text-left text-sm">
    <thead><tr className="dashboard-muted border-b text-xs uppercase tracking-wide">
      <th scope="col" className="px-2 py-3">CTU-G ID</th>…</tr></thead>
    <tbody><tr className="border-b last:border-0">
      <td className="dashboard-heading px-2 py-3 font-semibold">…</td>…</tr></tbody>
  </table>
</div>
```
The key column is first and `font-semibold`. Dates are muted. Actions are compact buttons in `flex gap-2` (primary first). Filters sit above the table in `flex flex-wrap gap-3` with labelled inputs. If a filter applies only to the current page, say so ("Filters search only the current page"). Server-side filters apply automatically (Current, 24 Nov 2026: Applicant reviews): dropdowns at once, search debounced ~300 ms, Enter immediately. There is no Apply button. Every change returns to page 1 and clears the row selection. While new results load, the previous rows stay visible but dimmed and inert, with an "Updating results…" status; an error replaces them, never leaving stale rows looking current.

**Row selection (Current, 24 Nov 2026: Applicant reviews).** A selection checkbox column comes **first**, before the key column, with a header checkbox ("Select all applicants on this page", indeterminate when partly selected). The column exists only when the server advertises an action the session can perform; otherwise the table has no checkboxes and a muted sentence says the actions are not available in this session. The action toolbar (`dashboard-panel rounded-xl border p-4`, a polite live count) appears **only while something is selected**: primary action, secondary action, "Select All" (until everything is selected) and "Unselect All". With nothing selected, the same panel shows a hint ("Select applicants to approve or reject them.") and "Select All". "Select All" selects every row matching the applied filters across **all pages** (read-only list requests, capped at 10 pages); the selection survives Previous/Next, and the count says how many are on other pages. Search, filter and sort changes clear it. Decisions on more than 20 rows go to the bulk endpoint in sequential groups of 20; the run stops at any interruption, uncertain group or refusal (including the 3-per-minute bulk limit), reports the rest as not attempted, and never retries. When every matching row is selected the actions read "Approve All" / "Reject All". One selected row uses the item's own endpoint; several use the bounded bulk endpoint. Every decision opens a confirmation dialog, and reject uses the destructive confirm style.

## 7. Permission-gated UI (project rule)

- Navigation items and module cards appear only when the session holds the item's **exact permission code** (`getVisibleDashboardItems`, `getVisibleNavGroups`). Never gate by role name. Groups follow Dashboard Shell v0.1 (Overview, Account management, Academic, Finance, Teaching, Clearance, Academic services, Financial management, Reports, Academic configuration, Clearance oversight, Campus, Access control, Security & audit, System operations, Account); a group with no permitted link is hidden, and a multi-role session sees each module once.
- A School Admin never sees Access control, Security & audit or System operations links: those groups use governance codes bound only to the Technical Super Admin role. A Super Admin sees School Admin operations only through the Admin role's grants.
- Inside a view, an action the user cannot perform is **disabled**, not hidden, when its presence matters for context. Hide it when it would only confuse. Example: the queue hides its selection column and decision toolbar when no decision is available in the session.
- Make it clear that UI hints are hints: "Role names and permission hints never authorize an API call. Django verifies access on every protected request."
- Planned or unconnected modules are labelled with text ("Soon") in the sidebar, the module cards and the page header, and open the `ModuleUnavailable` state, never a page that looks like it works. A direct URL to a module the session lacks shows `AccessDenied` with the neutral title "Section unavailable".
- Feature gates (`*_ENABLED` constants in `features/admin/*Gate.ts`) decide whether a view exists at all. Don't bypass them in UI work.

## 8. Accessibility (non-negotiable)

- Semantic elements: `<button>` for actions, `<a href>` for navigation, `<nav aria-label>`, `<main>`, `<header>`, `<footer>`, `<section aria-labelledby>`, `<dl>` for label/value lists, `<table>` with `scope="col"`.
- One `h1` per view, with no skipped levels. Dashboard: topbar `h1` → view `h2` → section `h3` → `h4`.
- Focus: visible on every interactive element (2px outline, 2px offset). After route-like changes, focus the result or the error. Escape closes menus, drawers and dialogs, and focus returns to the trigger. Dialogs trap focus.
- Live regions: `role="alert"` (assertive) for errors that need action, and `role="status"` / `aria-live="polite"` for confirmations. Announce once: don't pair a summary alert with per-field alerts.
- Icon-only buttons need an `aria-label`, and toggles use `aria-pressed` or `aria-expanded`. A button's visible text must equal (or start) its accessible name (WCAG 2.5.3). Put countdowns in `aria-describedby`, not in the label.
- Images: give meaningful ones `alt` text. Decorative images and logos next to the brand name get `alt=""`. Decorative SVGs are `aria-hidden`.
- Keep the public and dashboard skip links first in their tab order and focus the main landmark on activation. Keep focus targets clear of the sticky header. Use `tabIndex={-1}` on programmatic focus targets that are outside the sequential tab order.
- Check visible focus, target size, zoom and reflow in addition to composited text contrast in both Solid and Glass. Use the applicable WCAG 2.2 Level AA criteria. [WCAG 2.2](https://www.w3.org/TR/WCAG22/)
- Contrast and reduced motion: see TOKENS.md §1.5 and §8.

## 9. Content and microcopy

| Rule | Standard |
| --- | --- |
| Case | **Sentence case** for new headings, buttons, labels and menu items ("Verify your email", "Resend code", "View account details"). The existing public and registration Title Case labels ("Sign In", "Get Started", "Create Account", "First Name", "Proceed Email Verification") stay as they are until the owner approves a copy pass. Inside an existing screen, match that screen's case |
| Buttons | Start with a verb and name the result: "Refresh list", "Resend code", "Return to overview", "Confirm rejection". No "OK", "Submit" or "Yes" |
| In progress | Present participle + `…` (U+2026, not three dots): "Signing in…", "Requesting verification…" |
| Confirmations | Title phrased as a question ("Confirm approval?") + a consequence sentence |
| Product terms | **CTU-G ID** (all account roles), **School Admin**, **Workspace**, **CTU-G Workspace**, **sign in / sign out** (not log in or log out), "registration", "verification code" |
| Brand and campus | Import `BRAND_NAME` and `CAMPUS_NAME` from `utils/constants.ts`. Don't retype them |
| Tone | Plain, calm and factual. Second person ("your account"). No exclamation marks, jokes or blame |
| Security copy | Never confirm whether an ID or email exists. Reuse: "We could not complete this registration. Please check your information or contact support." Don't invent support contacts (the official contact is pending owner input) |
| Honesty | Never claim completion that has not been confirmed (for example, don't claim an email was "sent" until the backend accepts it) |
| Errors | What happened + what to do next. Include "Request reference: …" when one is available |
| Separators | `·` between metadata items ("Administration · UI rehearsal"). An em dash `—` in numbered legends |
