# MT-03 delegation provisioning proposal (for owner decision)

3 December 2026. **PROPOSED, not provisioned.** The owner asked (3 Dec 2026) for functional Access Control Management
in which a Technical Super Admin can create a custom role, configure its permitted capabilities, assign it to an
eligible account and grant Signature Management through the established HDAC rules, and for the exact plan to be
presented before any grant beyond the earlier authorization. Independent catalogue review stays **OPEN**; this is not
an independent review or a production approval.

## Why delegation is needed

Every ordinary permission change runs `delegation.require_delegation`. It needs:

- a reviewed per-service entry in `ACCESS_CONTROL_DELEGATION_POLICY`;
- the actor holding that service's `access_control.delegate.<service>` code through the composite Technical Super
  Admin profile.

`ctug_workspace` has no policy and no `access_control.delegate.*` permission (read-only inspection, 3 Dec 2026). Until
both exist, these operations are refused by the server, by design:

- role-permission grants and revocations (WF-03.02);
- Allow and Deny overrides (WF-03.03/03.04);
- giving any permission to a custom role.

Custom role creation, assignment and revocation, School Admin assignment and the Permission Catalogue do not depend on
delegation.

## Proposed minimum (one service, one code, two base roles)

| Item | Exact proposal |
| --- | --- |
| Catalogue | v2.5 candidate: one `add_default_binding` (Technical Super Admin, `access_control.delegate.clearance`) on top of v2.4. Files: `review_only/access_control_v2_5/ADDENDUM_PROPOSED.md` (SHA-256 `bf03fd6c2a53faf7ce949aa42805acacb05f1c0327509b75d245d31826d5acaf`) and `v2_5_delta.json` (SHA-256 `bc852341e37530ac42be2626bd96e4530badba14c056c6aa69642dc934112578`). A dry run against the validated v2.4 catalogue adds exactly that binding; no definition, role, service, blocker, other delegate default or Admin `access_control` default changes. |
| Permission row | `access_control.delegate.clearance` exactly as catalogue v2.0 defines it (GOV, readiness F). It is new on `ctug_workspace`. |
| Role binding | Technical Super Admin only. It is effective only with active Admin and Technical Super Admin roles; an account Deny wins. |
| Delegation policy (local profile only) | `{"clearance": {"authority_permission": "access_control.delegate.clearance", "permission_codes": ["clearance.signatures.self.manage"], "role_names": ["Student", "Instructor"]}}` |
| Custom-role boundary | `ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED = True`. A custom role may still receive only ORD codes that the catalogue default-binds to Student or Instructor (owner decision 3). Inside this policy that is exactly `clearance.signatures.self.manage`. |
| Audit | Fixed reason codes, plus one append-only receipt for the definition and one for the binding. |

### Effect once provisioned

- **Role permissions.** The Technical Super Admin may grant or revoke `clearance.signatures.self.manage` for the
  Student and Instructor roles and for active custom roles. Revoking it from Instructor removes a catalogue default
  for every Instructor, so it should be done only deliberately.
- **Account overrides.** It may Allow (role-scoped) or Deny that one code for accounts whose non-custom roles are
  Student and/or Instructor. An Explicit Deny still overrides every Grant.
- **Outside the scope, still refused:**
  - every other code and service;
  - Treasurer and SSG Advisor (D-100 appointment evidence unchanged);
  - Admin and Technical Super Admin holders;
  - governance codes;
  - the actor's own account.
- **Unchanged:** the protected writer, the protected-executor refusal, role context and session revocation.

### Implementation needed after approval (not started)

1. A v2.5 validator that pins both files and checks the chain and the guarantees, like v2.4. It needs an owner
   local-development authorization record for the pins.
2. A local-only provisioning step for the one definition and binding, with the same refusals as the MT-03/MT-04
   command: the actor must not hold Technical Super Admin, every switch must be off, and the target must be local
   only.
3. Add `access_control.delegate.clearance` to `framework_roles.AUTHORIZED_EXTRA_BINDINGS` (catalogue v2.5). Without
   it, the Django Superuser's Technical Super Admin grant refuses again.
4. The policy above in `config/review_local_settings.py` behind its own process-only marker, set only by the
   launcher's LOCAL mode.
5. Isolated tests, then a rehearsal on the maintenance window's fresh backup, then provisioning.

## Alternatives for the decision

- **Broader clearance scope.** Also delegate the custom-role-eligible signing codes `clearance.subject_requests.sign`
  and `clearance.organization_requests.sign`. Not recommended: they have no route before WF-06.03.
- **Defer.** Keep delegation absent. Custom roles can be created and assigned, but they hold no permissions.
