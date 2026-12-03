# CTU-G Workspace
## Dashboard Shell and Role-Based Navigation Design
**Document type:** UI/UX and Frontend Design Specification\
**Version:** 0.1 (revised 3 December 2026)\
**Status:** The frontend modernization is implemented. Physical campus LAN acceptance is pending.\
**Date:** December 3, 2026\
**Recommended repository path:** `docs/design/CTU-G_Workspace_Dashboard_Shell_and_Role-Based_Navigation_Design_v0.1.md`

> **Core architectural decision:** CTU-G Workspace uses **one reusable dashboard shell**, not five separate dashboard applications. Role labels guide the proposed navigation; the final visible pages and available actions are calculated from effective permissions and enabled services.

## 1. Purpose, Scope, and Authority
This design defines a consistent authenticated dashboard shell, suggested navigation hierarchy for Student, Instructor, Treasurer, School Admin, and Super Admin, plus responsive, accessibility, security, and acceptance requirements. It covers interface architecture and navigation presentation, not creation of new backend privileges or approval of pending workflows.

**Authority and dependencies:** the current System Workflow Catalogue, SRS, approved ERD, access-control implementation, and any approved architecture decisions take precedence where they conflict with this proposal. Section 2 records the current presentation. Section 3 preserves the original role proposals and carries no access authority.

## 2. Single Reusable Dashboard Shell
**Shell regions**

| Region | Purpose |
|---|---|
| Global header | CTU-G Workspace identity, academic period, Appearance and the account menu. |
| Sidebar navigation | Permission-filtered groups and links; active state; collapsed/expanded behavior. |
| Breadcrumb / context row | Current module/page, academic period context, and important workflow notices. |
| Main content outlet | Shared layout area that renders each module page, cards, tables, forms and empty states. |
| Footer / utilities | The footer continues the workspace canvas. Account utilities live in the header. |

**Desktop wireframe (conceptual)**
```text
┌────────────────────────────────────────────────────────────────────────┐
│ CTU-G Workspace  │ Academic period │ Search* │ Alerts │ Profile       │
├──────────────────┬─────────────────────────────────────────────────────┤
│ DASHBOARD SHELL  │ Breadcrumb / period / workflow notice              │
│                  ├─────────────────────────────────────────────────────┤
│ Dashboard        │ Page title + relevant quick action                  │
│ Role modules     │ ┌──────────────┐ ┌──────────────┐                  │
│ Grouped links    │ │ Summary card │ │ Summary card │                  │
│                  │ └──────────────┘ └──────────────┘                  │
│ Profile          │ Module table / form / activity / empty state        │
│ Settings         │                                                     │
│ Logout           │                                                     │
└──────────────────┴─────────────────────────────────────────────────────┘
```
* Search and alerts in the wireframe are conceptual. Future search must respect data-access permissions.

### 2.1 Shared component model
- `DashboardShell`: authenticated page frame, responsive layout and focus handling.
- `DashboardHeader`: brand, academic-period display, notifications, user menu.
- `PermissionAwareSidebar`: filters proposed menu registry against the server-authorized effective capability set.
- `Breadcrumbs` and `PageHeader`: consistent hierarchy and context.
- `ModuleOutlet`: route rendering with server-backed authorization checks.
- `DashboardWidgetGrid`: renders only permitted data widgets and quick actions.
- `AccessDenied`, `ServiceUnavailable`, `NotFound`, `Loading`, and `EmptyState`: shared states.

All users share these components. The shell changes its menu and content by capabilities; it does **not** switch between five unrelated dashboard applications.

### 2.2 Navigation hierarchy and dimensions

**Current shell.** At 1024px and above, the sticky header sits over a 252px sidebar that collapses to a 64px rail. Rail labels remain available to assistive technology and appear as tooltips on hover or keyboard focus. Below 1024px, the sidebar is a scroll-contained drawer with a scrim, trapped focus and Escape dismissal. The workspace uses 16px, 24px and 32px gutters across the mobile, tablet and desktop breakpoints.

**Current navigation.** The sidebar shows primary modules. The workspace shows horizontal secondary buttons for modules with multiple visible destinations. A module with one destination opens it directly. Optional tertiary tabs use an active underline. Keep functional actions with the controls they operate.

| Primary module | Existing secondary destinations |
| --- | --- |
| Dashboard | Dashboard overview |
| Account management | Applicant reviews, Account directory, Appointment evidence |
| Academic configuration | School years & semesters, Courses, Subjects, Class sections, Curriculum, Instructor subject assignments, Set organizational fee |
| Enrollment verification | Student enrollment verification and Student enrollment records for administrative verification |
| Academic services | My semester, My classes, Student lists |
| Group rating | Group rating, with its existing assigned-read permission and Soon state |
| Clearance | My clearance, Clearance reviews, Clearance monitoring |
| Financial management | Payments & receipts, Fee obligations, Student fee records, Payments, Receipts, Expenses |
| Announcements | Announcements, Notifications |
| Reports | Financial reports, with its existing Soon state |
| Access control management | Access control, Service management, Access audit logs, Access reviews, System health |

Account directory keeps Student and Instructor tabs. Enrollment history lists only school years returned by the existing records API. Access control keeps Roles, Role assignments, Role permissions, Account overrides and Permission catalogue. Assignment type and Allow/Deny selectors stay with their respective operations.

Existing dashboard routes and applicant/account detail links retain their query parameters. Directory categories, enrollment school years and Access control operation choices also retain their selection in the address. Academic records also accept a shareable tab on the existing academic references route. Former Access control addresses resolve to their existing tabs. After a confirmed role switch, the shell retains a permitted view and clears record-specific query parameters from the previous scope. The server still authorizes each read and action.

The header account menu retains My profile, My signature and Account settings according to current permissions, plus sign-out. The existing sidebar utilities and active role selector remain available. Appearance stays in its own header control.

## 3. Role Navigation Proposals
The groups below indicate default organization, subject to workflow and permission reconciliation. Navigation labels use sentence case, as required by `docs/design/PATTERNS.md` §9 (for example "Account operations", "Applicant reviews"); proper names and established institutional terms (CTU-G Workspace, School Admin, Super Admin, Student, Instructor, Treasurer) keep their capitals. This section preserves the original role proposals. Current Account utilities follow the permissions in the shared navigation registry.

### 3.1 Student
**Purpose:** Help students monitor academic-period requirements, subjects used for clearance, organizational fees, and campus notices.

| Sidebar group | Suggested links |
|---|---|
| Overview | Dashboard |
| Academic | Academic period; My subjects; My clearance; Clearance history |
| Finance | Organizational fees; Payments & receipts |
| Campus | Announcements; Notifications |
| Support | Account concerns |

**Dashboard widgets:** Current academic period; Clearance progress; Outstanding organizational fees; Announcements.

**Conditions and boundaries:** For a newly active semester, the student may be required to confirm period-specific details and submit subjects for clearance before ordinary dashboard access. Actual enrollment remains authoritative in CTU’s main system; verification/integration or approved manual confirmation is required. Prior-semester clearance requirements and fee-eligibility rules must follow their approved workflows.

### 3.2 Instructor
**Purpose:** Provide teaching references and only the academic or clearance actions explicitly delegated to the instructor.

| Sidebar group | Suggested links |
|---|---|
| Overview | Dashboard |
| Teaching | Assigned subjects; Student lists |
| Clearance | Clearance reviews; Review history |
| Academic services | Group rating |
| Campus | Announcements; Notifications |
| Support | Account concerns |

**Dashboard widgets:** Assigned subjects; Pending clearance reviews; Student summaries; Announcements.

**Conditions and boundaries:** Clearance Reviews and Group Rating are conditional modules, not assumed powers of every instructor. Display only when the workflow is approved, service enabled, and effective permissions allow access. Teaching or enrollment references must come from authorized records/integration rather than independent enrollment administration.

### 3.3 Treasurer
**Purpose:** Support organizational-fee receivables, collections, expense tracking, receipts, financial clearance and reports.

| Sidebar group | Suggested links |
|---|---|
| Overview | Dashboard |
| Financial management | Fee obligations; Student fee records; Payments; Receipts; Expenses |
| Clearance | Financial clearance; Clearance history |
| Reports | Financial reports; Export reports |
| Campus | Notifications |

**Dashboard widgets:** Total collected; Outstanding receivables; Pending payments; Financial clearance queue.

**Conditions and boundaries:** Obligations are period-specific and created/resumed only under verified-enrollment and approved fee-eligibility rules. No institutional enrollment management or access-control administration is exposed to the Treasurer. Sensitive financial exports require their own authorization.

### 3.4 School Admin
**Purpose:** Manage ordinary school operations while remaining outside technical access-control governance.

| Sidebar group | Suggested links |
|---|---|
| Overview | Dashboard |
| Account operations | Applicant reviews; Account directory; Account concerns |
| Academic configuration | School years & semesters; Academic references |
| Campus management | Announcements; Notifications |
| Clearance oversight | Clearance monitoring |
| Reports | Operational reports |

**Dashboard widgets:** Pending applications; Active academic period; Clearance progress; Account concerns.

**Conditions and boundaries:** School Admin can perform approved account-review operations but cannot manage roles, role assignments, role permissions, account-specific overrides, or the permission/service catalogue. Rejected-applicant handling must follow the separately approved notification-and-deletion workflow; this navigation document does not redefine it.

### 3.5 Super Admin
**Purpose:** Inherit all authorized School Admin operational functions and additionally administer protected technical access governance.

| Sidebar group | Suggested links |
|---|---|
| Overview | Dashboard |
| School operations — inherited | Applicant reviews; Account directory; Account concerns; School years & semesters; Academic references; Announcements; Notifications; Clearance monitoring; Operational reports |
| Access control | Role management; Role assignments; Role permissions; Account overrides; Permission catalogue; Service management |
| Security & audit | Access audit logs; Access reviews |
| System operations | System health; Integration status |

**Dashboard widgets:** School operations summary; Access-control activity; Security audit alerts; System health.

**Conditions and boundaries:** Super Admin is the second application-level admin tier, not a separate third Technical Super Admin tier. Inheritance must be implemented through explicit grants/role assignments, never a hardcoded role-name bypass. The Django framework superuser is a separate concept. System-health and integration functions are proposed and remain permission-gated.

## 4. Effective Permission-Driven Navigation
1. The backend remains the authority for the authenticated account, account approval/active state, active services, and effective permissions. UI hiding is not security enforcement.
2. Effective access derives from assigned active roles, permitted role grants and account-level overrides. Active Deny overrides a Grant. A requested role is not an assigned role.
3. A menu link is visible only when its route/module is enabled and the account satisfies the required effective capability check. The server must independently authorize every read, write, download and export.
4. Hide an expandable parent when all its permitted child links are hidden. Do not display inaccessible widget counts, links, notifications or sensitive summaries.
5. Multiple roles produce one deduplicated navigation tree. The same module should not appear twice. No frontend role-name bypass for Admin or Super Admin.
6. A workspace switcher may offer navigation context for multi-role accounts, but changing the displayed context can never add authorization.
7. Permission changes, account deactivation and disabled services must be reflected after appropriate revalidation. Any stale navigation must fail closed at the API/route boundary.
8. Route, menu, widget and action definitions should share one capability mapping. Final permission codes and route paths must be derived from the implemented catalogue; this document deliberately does not invent them.

### 4.1 Menu lifecycle
```text
Authenticated session -> authorized capabilities -> menu registry filtering
                      -> service-state filtering -> deduplication
                      -> responsive sidebar + dashboard widgets
User opens a module -> frontend route guard -> backend permission check
```

## 5. Academic-Period and Business-Rule Boundaries
- Display the active School Year and Semester in the shared header or page context where useful, sourced from approved academic-period configuration.
- Students may be directed through semester-specific subject and clearance information collection before normal dashboard access, **only** under an approved workflow.
- CTU-G Workspace must not become the authoritative enrollment management system. CTU’s main system is the source for verified enrollment; use an approved integration or authorized verification where direct integration is unavailable.
- Organizational-fee obligations are evaluated per academic period according to approved enrollment/eligibility rules, including newcomers, transferees, paused students and returnees.
- A disabled or unfinished module should not be represented as an active, working feature in production navigation.

## 6. Responsive UI and Accessibility
| Viewport | Navigation treatment |
|---|---|
| Desktop (large) | Persistent 252px sidebar with a 64px rail, sticky header and workspace context. |
| Tablet (medium) | Off-canvas navigation drawer and full-width workspace. |
| Mobile (small) | Accessible menu drawer with focus trap and close behavior; clear page heading and essential shortcuts. |

**Current visual foundation.** Light and System on a light OS use Ivory & Forest Green (`#F5F3ED`, `#FFFFFF`, `#174B38`, `#B58A42`, `#263D48`). System on a dark OS uses Emerald & Champagne Gold (`#0D1C19`, `#19382F`, `#267A60`, `#D8B878`, `#E8EDE9`). Explicit Dark uses Midnight Navy & Teal (`#0B1120`, `#172337`, `#25364A`, `#2DD4BF`, `#E2E8F0`). The selector keeps Light, System and Dark and follows OS changes in System.

**Current appearance.** The shared Appearance dropdown provides a Color theme group (Light, System, Dark) and a Visual style group (Solid, Glass). The defaults are System and Glass. The browser stores the independently validated preferences as `ctug-theme` and `ctug-style`. System follows the OS palette. `data-style` on the root selects the surface treatment and the existing `dark` and `theme-black` classes preserve palette compatibility.

Each palette supports both styles. Light and System on a light OS give Ivory Solid or Frosted Ivory. System on a dark OS gives Emerald Solid or Emerald Glass. Explicit Dark gives Midnight Solid or Midnight Glass.

Solid uses the approved opaque headers, sidebars, cards, panels and overlays. Glass uses a shared static canvas through the workspace and footer. The header and sidebar use 20px blur, and the role card shows the rail underneath. Outer content panels and overview cards use 14px blur with translucent edges, highlights and shadows. Fields keep tinted fills and visible outlines. Tables and dense records keep opaque fills inside the outer panels. Menus and dialogs use 20px blur, and dialog scrims use 8px. Engines without backdrop-filter use opaque fills. Decorative orbs and atmospheric motion are prohibited.

Public pages retain campus photography in both styles. Desktop presents the hero at left and the sign-in panel at right. Tablet and mobile stack them. Registration, verification and password recovery share responsive form framing. The dashboard keeps campus photography within the existing welcome banner, with color-backed data surfaces.

Functional motion is 450ms for hero entry, 350ms for login entry, 220ms for sidebar, drawer and dialog movement, 180ms for navigation states, 150ms for actions and dropdowns, 200ms for card and content changes, and 250ms for feedback. Reduced motion removes decorative movement and keeps loading and status feedback. Keep blur static. The dashboard header background and its menus filter independently. The header tint increases as content scrolls beneath it to keep text readable.

Clash Grotesk is the primary family at weights 400, 500 and 600. Geist Mono is used for statistics, IDs, codes, amounts, periods and timestamps. Dashboard module titles are 32px on desktop, 30px on tablet and 28px on mobile. Section headings are 22px on desktop and tablet and 20px on mobile. Card titles are 18px throughout. See `TOKENS.md` for the complete scale, exact token values and font preparation.

Keep keyboard navigation, descriptive labels, visible focus, screen-reader announcements and responsive tables and forms. Provide clear loading, empty and error states with text or icons. Respect reduced motion and maintain visible focus in both styles.

Both shells lead with a keyboard skip link to their main landmark. Keep focus visible below sticky headers. The account menu stays within the viewport and scrolls internally in short landscape windows. The directory, review queue and shared academic record tables have labelled keyboard-scrollable wrappers. Small-screen review cards preserve the available data and actions. Public password visibility controls and footer actions use the 44px coarse-pointer target.

Management actions use primary filled, secondary outlined, tertiary low-emphasis and destructive red treatments. Standard buttons use 40px on a fine-pointer desktop and 44px on touch layouts, with 8px corners, Clash Grotesk at 14px/600 and 150ms state transitions. Secondary navigation and tertiary underlines use 180ms. Tables use 13px/600 headers and 14px body text. Use Geist Mono for identifiers, codes and financial amounts.

Both appearances use the same controls and routes. Glass keeps the outer panels, fields and overlays translucent where appropriate, with the opaque data fill on tables and dense records. Reduced motion suppresses decorative transitions. Forms, confirmations and error text retain their existing workflow contracts.

## 7. Navigation States and Error Handling
| Situation | Expected behavior |
|---|---|
| Pending, rejected, or inactive account | Authenticated shell unavailable unless an approved, specific limited-status experience exists; never imply approved access. |
| Module not permitted | Hide from sidebar; direct URL is blocked by route guard and backend, with a safe access-denied experience. |
| Service disabled | Remove or disable according to approved UX rule; backend rejects the operation. |
| Permission revoked during session | Refresh capabilities and remove affected links; backend continues to deny stale requests. |
| No authorized modules | Show an explanatory minimal dashboard/empty state and Support where authorized. |
| Academic-period setup outstanding | Show only approved setup/review steps and essential help, without bypassing server-side requirements. |
| Backend/network failure | Show recoverable status and retry without leaking protected records or stale sensitive widgets. |

## 8. Design Acceptance Checklist
- [ ] Exactly one shared dashboard shell is used for every application-level role.
- [ ] Role navigation groups match approved workflow catalogue entries and authorized capabilities.
- [ ] School Admin has no Access Control Management links or corresponding API access.
- [ ] Super Admin inherits School Admin operations and additionally has protected technical governance access through explicit permissions.
- [ ] No third application-level Technical Super Admin role is introduced.
- [ ] Multi-role users see deduplicated navigation; account-level Deny and inactive services are enforced.
- [ ] Direct URLs and API operations are denied when the corresponding capability is absent.
- [ ] Dashboard widgets, notifications, counts, exports and quick actions are separately permission-filtered.
- [ ] Student semester onboarding does not create independent institutional enrollment authority.
- [ ] All layouts work with keyboard, mobile, tablet and desktop; no horizontal overflow for core navigation.
- [ ] Empty, loading, access-denied, expired-session and service-disabled states are designed.
- [ ] A workflow marked only Proposed/Draft is not shown as a completed/available function.

## 9. Dependencies, Decisions Pending and Implementation Order
**Dependencies:** current System Workflow Catalogue and human approvals; approved use cases/SRS; permission catalogue and evaluator behavior; active service rules; academic-period and finance-clearance workflows; implemented frontend route map and backend endpoints.

The current route registry defines the URLs, permission hints and enabled destinations. Workflow and feature releases still follow the existing approval and server authorization rules. Search, alerts and the workspace switcher in the conceptual wireframe remain proposals.

UI-09 provides the current primary, secondary and tertiary navigation. UI-10 standardizes management controls and states across Solid and Glass. UI-11 improves reflow, keyboard and touch access, and defers route code. The shell and access checks remain available during downloads. UI-12 exercises navigation, legacy URLs, authorization, existing workflows and the six appearances using local mocks.

The production entry fell from 631.59 kB (166.56 kB gzip) to 339.94 kB (102.69 kB gzip). Including the preloaded shared runtime, initial JavaScript is 348.21 kB (105.81 kB gzip). The final audit in AUDIT.md records the exact regression results, the 320 CSS pixel and 200% Edge zoom checks, and the outstanding physical campus LAN acceptance.

## 10. Document Control
| Field | Value |
|---|---|
| Owner | CTU-G Workspace design/development team |
| Status | Frontend implementation complete. Physical campus LAN acceptance pending. |
| Version | v0.1 |
| Scope of approval | UI shell and navigation information architecture only, not new workflow privileges |
| Change policy | Revise after reconciliation; preserve the workflow catalogue and ERD as separate sources of truth |
| Revision | 17 November 2026: navigation and widget labels converted to sentence case to remove the conflict with PATTERNS.md §9 (owner instruction). No structural, permission or workflow change. |
| Revision | 17 November 2026: §6 visual direction added after the approved dashboard visual refinement (three themes aligned with the public site). No structural, permission or workflow change. |
| Revision | 17 November 2026: §6 colour-depth refinement (gradients, layered surfaces, shadow and sheen tokens). Colour only; no layout, structure, permission or workflow change. |
| Revision | 2 December 2026: Batch 1 applied the approved palettes and typography. Approved dimensions and proposed module groupings are recorded for later shell and navigation work. |
| Revision | 3 December 2026: UI-07 and UI-08 implemented the shared Appearance control, both visual styles, responsive public layouts and the updated universal dashboard shell. |
| Revision | 3 December 2026: UI-09 and UI-10 implemented the primary module catalogue, feature and category navigation, and shared management controls. |
| Revision | 3 December 2026: UI-11 and UI-12 completed responsive and accessibility refinements, route code splitting and local regression. |

---
*End of design reference.*
