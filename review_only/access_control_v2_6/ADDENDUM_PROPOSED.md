# Permission Catalogue v2.6 addendum (PROPOSED): MT-03 per-service delegation of ordinary self-service codes

Status: candidate 1, prepared 3 December 2026. Independent review: OPEN. This addendum confers no authority.
Provisioning on `ctug_workspace` requires the project owner's explicit approval of the consolidated scope.

## Change to the catalogue

Exactly one operation on top of the reviewed v2.5 effective catalogue:

| Operation | Role | Permission code |
| --- | --- | --- |
| `add_default_binding` | Technical Super Admin | `access_control.delegate.academic` |

The definition `access_control.delegate.academic` already exists unchanged since catalogue v2.0 (service
`access_control`, scope GOV, protection GOV, readiness F). No definition, role, service, blocker, gate or catalogue
`delegation` setting changes. No other `access_control.delegate.*` code gains a default binding (finance,
group_rating, announcements, notifications and reports stay unbound). School Admin gains no `access_control` code.

## Reviewed server delegation policy (configuration, never request data)

| Service | Authority | Delegable codes | Eligible predefined roles (per code) |
| --- | --- | --- | --- |
| clearance | `access_control.delegate.clearance` | `clearance.signatures.self.manage` | Student, Instructor |
| clearance | `access_control.delegate.clearance` | `clearance.assignments.self.read` | Instructor |
| clearance | `access_control.delegate.clearance` | `clearance.requests.assigned.read` | Instructor |
| academic | `access_control.delegate.academic` | `academic.catalogue.read` | Student, Instructor |
| academic | `access_control.delegate.academic` | `academic.profile.self.read` | Student |
| academic | `access_control.delegate.academic` | `academic.semester_onboarding.self.submit` | Student |

Student is named for `clearance.signatures.self.manage` so that a Student holding a custom role with that code can
receive an Explicit Deny (and its removal); a grant to the whole Student role is possible but has no signing effect
(no clearance signing route exists). Active custom roles may additionally hold every listed code (owner decision 3
of 2 December 2026: ordinary codes the catalogue binds by default to Student or Instructor). The per-code role list
only narrows the service list.

## Exclusions

- Governance namespaces (`access_control`, `accounts`, authentication, security) are never delegable.
- Codes whose runtime authorization also requires the School Admin role (`academic.courses.manage`,
  `academic.sections.manage`, `academic.periods.manage`, `academic.enrollment_verifications.record`,
  `academic.historical_participation.correct`, `clearance.subjects.manage`, `clearance.teaching_assignments.manage`,
  `finance.fee_schedule.manage`) are not delegable: their only effective holder is the reserved Admin role, so a
  grant to any other role would have no effect and a change to Admin is prohibited.
- Treasurer and SSG Advisor (D-100 appointment roles) are not named; accounts holding them are not override targets.
- Admin and Technical Super Admin are reserved; accounts holding them are never targets.
- Unregistered services (group_rating, announcements, notifications, reports) have no stored codes and no policy.
- No wildcard. Every code and every role is listed explicitly.
