# Permission Catalogue v2.7 addendum (PROPOSED): MT-03 ordinary-permission management by catalogue classification

Status: candidate 2, prepared 4 December 2026. Independent review: OPEN. This addendum confers no authority.
The project owner authorized the policy below for local development (instructions of 4 December 2026, "Full
Technical Super Admin Authority" and "Final Access Control Management Simplification"); provisioning and activation
on `ctug_workspace` follow the validated window.

## Why

Catalogue v2.5 and v2.6 let the Technical Super Admin change permissions only through a per-service, per-code
allowlist (six codes, Student and Instructor only, never a role the acting account holds, never an account holding
School Admin or Technical Super Admin). Every additional code, role or service needed another catalogue revision.
v2.7 replaces that allowlist with one durable rule: the effective catalogue's own classification decides.

Candidate 2 also reconciles two governance rules the owner reviewed:

- ordinary school account-management codes were classified as governance only because they live in the `accounts`
  service; they are ordinary school operations;
- the Treasurer and SSG Advisor appointment (D-100) required three-person independent evidence that the application
  cannot produce; the owner simplified it into an explicit, audited Technical Super Admin appointment decision.

## Changes to the catalogue

Exactly three operations on top of the reviewed v2.6 effective catalogue, in this order:

| Operation | Effect |
| --- | --- |
| `set_ordinary_management_model` | Adds the `ordinary_management` section below; sets `composition.application_super_admin.per_service_delegation_required` to `false` and `composition.authorization.self_and_assigned_role_ordinary_mutations_allowed` to `true`. |
| `reclassify_ordinary_permissions` | Grant protection `GOV` -> `ORD` for the nine `accounts` codes below, each with readiness `P`, own or school scope and no blocked entry. |
| `set_appointment_eligibility` | Replaces the Treasurer and SSG Advisor `role_eligibility` text with the appointment rule below. |

Nothing else changes: 99 definitions, 112 default bindings, the same roles, services, blockers, gates and
`delegation` entry. Classification after v2.7: 66 ordinary, 30 governance, 3 blocked.

### Reclassified ordinary school account-management codes

| Code | Scope | Note |
| --- | --- | --- |
| `accounts.authentication_events.school.read` | EVENT_SCHOOL | School sign-in events (the governance-event code stays GOV) |
| `accounts.profile.self.read` | OWN | Own profile |
| `accounts.profile.self.update` | OWN | Own profile |
| `accounts.registration_requests.read` | SCHOOL | Registration review |
| `accounts.registration_requests.approve` | SCHOOL | Registration review |
| `accounts.registration_requests.reject` | SCHOOL | Registration review |
| `accounts.school_accounts.read` | SCHOOL | Account directory |
| `accounts.school_accounts.suspend` | SCHOOL | Account status |
| `accounts.school_accounts.activate` | SCHOOL | Account status |

Still governance: every `access_control` code, `accounts.authentication_events.governance.read`, and the blocked
`accounts.school_accounts.provision` and `accounts.school_accounts.recover`. Each service keeps its own object-level
checks (for example registration review and account status still require the School Admin role and never
touch reserved accounts), so an ordinary grant never bypasses them.

## The `ordinary_management` model

| Key | Value |
| --- | --- |
| `model` | `ordinary_catalogue_classification` |
| Authority | `access_control.role_permissions.manage` (role permissions); `access_control.account_permissions.manage` (Allow and Deny overrides), each exercised through the composite Technical Super Admin profile |
| Ordinary (manageable) | grant protection `ORD`, readiness `P`, not in `blocked_permissions`, outside the root governance namespaces, and the stored row's service equals the catalogue definition's service |
| Root governance namespaces | `access_control`, `admin`, `auth`, `authentication`, `authorization`, `governance`, `security`: a service, module or code prefix here is governance whatever the definition says (backstop) |
| Protected (never manageable) | grant protection `GOV`; the root governance namespaces; readiness `B` or a `blocked_permissions` entry; any stored row the catalogue does not define, or defines under another service (unclassified: fails closed) |
| Framework-only roles | Technical Super Admin: granted, revoked and configured only by the Django framework superuser procedure |
| Eligible roles | every active role except the framework-only roles: Student, Instructor, Admin, Treasurer, SSG Advisor and active custom roles, including roles the acting account holds |
| Own-role restriction | removed |
| Overrides on the acting account | allowed (ordinary codes only) |
| Override targets | approved, active accounts holding at least one active role; never a framework account (`is_staff` or `is_superuser`) |
| Appointment roles | Treasurer (base role Student) and SSG Advisor (base role Instructor); a role-scoped Allow under them needs a valid appointment |
| Explicit Deny | wins over every grant, unchanged |
| Reasons | fixed audit reason codes, one append-only receipt per change, unchanged |
| Per-code allowlist | none: a permission later added to the catalogue as ordinary (for example by a reviewed `add_permission` revision) and stored in an active service becomes manageable without another delegation revision |

## Appointment of Treasurer and SSG Advisor (D-100, simplified)

| Key | Value |
| --- | --- |
| Method | `technical_super_admin_decision`: the Technical Super Admin records an explicit appointment decision |
| Authority | `access_control.role_assignments.ordinary.manage` (catalogue v2.0 definition, default-bound to Technical Super Admin only), through the composite profile |
| Eligibility | the target is approved and active, holds the base role (Student for Treasurer, Instructor for SSG Advisor) and no conflicting role, including dormant School Admin or Technical Super Admin; never the acting account |
| Confirmation and reason | an explicit confirmation and one fixed audit reason code are required |
| Receipts | one `account.appointment.decide` receipt naming the new assignment and one `account.role.assign` receipt, in the same transaction; the target's sessions end |
| Validity | until revoked; revoking deletes the assignment, so a reassignment needs a new decision |
| Runtime | every request re-checks the base role, conflicts and the decision receipt of the current assignment (D-111 enforcement on) |
| Independent evidence | a verified D-110 record is still accepted, never required; a decision is never recorded as, or counted as, independent verification |

The previous policy (three distinct people across submission, review and assignment) is NOT satisfied by a
decision. It is replaced only for local development by the owner's decision; production still requires the
independent review of this addendum (`validation_v2_7.require_independent_approval()`, OPEN).

## Server policy (configuration, never request data)

`ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY` must equal exactly:

```
{"revision": "catalogue-v2.7", "model": "ordinary_catalogue_classification",
 "framework_only_roles": ["Technical Super Admin"]}
```

Absent or empty: the v2.5/v2.6 per-service policy applies unchanged and appointments need D-110 evidence. Any
other value, an unvalidated catalogue, a missing owner authorization or the protected executor: every ordinary change
and every appointment decision is refused (fail closed, never a fallback).

## Unchanged protections

- Only the Django framework superuser grants or revokes Technical Super Admin (and its bindings stay exactly the
  authorized governance set).
- Governance, blocked and unclassified permissions cannot be granted, revoked, overridden or held by custom roles.
- The Technical Super Admin cannot change the governance permissions that define its own authority.
- Active role context, object-level authorization in every service, the last-Technical-Super-Admin protection,
  backend authorization of every request inside the locked mutation services, and the immutable audit with fixed
  reason codes.
- Local development only. LAN, production and the protected executor stay refused.
