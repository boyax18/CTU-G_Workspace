# MT-03 delegation provisioning (catalogue v2.5): decision and prepared implementation

3 December 2026. **Owner decision recorded: custom roles only. Tested on disposable MySQL and, on the owner's
instruction, provisioned on `ctug_workspace` in the 3 Dec 2026 maintenance window** (rehearsed first on an
independently restored backup; see the activation runbook, section 10). Locally active in LOCAL mode only.
Independent catalogue review stays **OPEN**; this is not an independent review or a production approval.

**Superseded in scope on 4 December 2026** by catalogue v2.6 (owner-approved, provisioned): the running policy now
also covers eligible predefined roles, five more self-service codes and Allow/Deny overrides. See
[MT03_V2_6_Consolidated_Approval_Package_2026-12-03.md](MT03_V2_6_Consolidated_Approval_Package_2026-12-03.md).

## Why delegation is needed

Every ordinary permission change runs `delegation.require_delegation`. It needs:

- a reviewed per-service entry in `ACCESS_CONTROL_DELEGATION_POLICY`;
- the actor holding that service's `access_control.delegate.<service>` code through the composite Technical Super
  Admin profile.

`ctug_workspace` has no policy and no `access_control.delegate.*` permission (read-only inspection, 3 Dec 2026).
Until both exist, role-permission grants and revocations, Allow and Deny overrides and giving any permission to a
custom role are refused by the server, by design. Custom role creation, assignment and revocation, School Admin
assignment and the Permission Catalogue do not depend on delegation.

## Limitation found and the owner's decision

Candidate 1 proposed `role_names: ["Student", "Instructor"]`. In the delegation architecture that list does two
jobs: it names the predefined roles whose bindings may be granted or revoked, and it decides which accounts may
receive Allow/Deny overrides. It also had to contain at least one name. Candidate 1 would therefore have let the
Technical Super Admin grant the code to the Student role or revoke it from every Instructor.

The owner decided (3 Dec 2026) that delegation is for **custom roles only** and that predefined Student and
Instructor bindings must not become modifiable. The architecture was narrowed accordingly:
`delegation.approved_scope` accepts an empty `role_names` list, which names no predefined role and no account.

## Prepared implementation

| Item | Exact content |
| --- | --- |
| Catalogue | v2.5 candidate 2: one `add_default_binding` (Technical Super Admin, `access_control.delegate.clearance`) on top of v2.4. Delta SHA-256 `a0a6d8075c518e75abfc53b4d3dca4d5db8f1ed4f6d3568c77234348340a8299`, addendum SHA-256 `0c0e015cdd286fba64ecf21c4f8b36a9d3c2323274a52cd32df295f7b3ebb982`, effective digest `8b34f74e8c4798438e2952ec9e58d01624907e04eefafc51131dc8da322d4f82`. Validator `catalogue/validation_v2_5.py`: no definition, role, service, blocker, gate or catalogue delegation setting changes; no other delegate default; no Admin `access_control` default. |
| Owner record | `docs/security/MT03_V2_5_Owner_Local_Development_Authorization_2026-12-03.md` (local development only; independent approval OPEN). |
| Permission row | `access_control.delegate.clearance` exactly as catalogue v2.0 defines it (GOV, readiness F). New on `ctug_workspace`. |
| Role binding | Technical Super Admin only. Effective only with active Admin and Technical Super Admin roles; an account Deny wins. |
| Delegation policy (local profile only) | `{"clearance": {"authority_permission": "access_control.delegate.clearance", "permission_codes": ["clearance.signatures.self.manage"], "role_names": []}}` plus `ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED = True`, both only with the launcher marker `CTUG_MT03_DELEGATION_LOCAL_ACK=LOCAL_V25_CLEARANCE_CUSTOM_ROLES` (feature `mt03.custom_role_delegation`, LOCAL only, available only when its R1 check passes). |
| Provisioning | `provision_access_control_v2_5_delegation_local_dev`: local or disposable settings only, every MT-03/MT-04 switch and the policy off, protected writer off, exact confirmation, Admin actor without Technical Super Admin, MT-03 and MT-04 verified first; +1 definition, +1 binding, +2 append-only receipts; nothing else may change. |
| Framework superuser | `framework_roles.AUTHORIZED_EXTRA_BINDINGS` gains `access_control.delegate.clearance` → `catalogue-v2.5`, verified against that revision and its authorization only. |
| Audit | Fixed reason codes, plus one receipt for the definition and one for the binding. |

### Effect once provisioned and enabled

- **Role permissions.** The Technical Super Admin may grant or revoke exactly `clearance.signatures.self.manage` on
  active custom roles.
- **Unchanged predefined bindings.** Student, Instructor, Treasurer, SSG Advisor, Admin and Technical Super Admin
  bindings cannot be changed through delegation; every Instructor keeps the catalogue default.
- **Account overrides.** Allow and Deny overrides of this code are refused through delegation. An Explicit Deny
  recorded earlier still overrides every grant at evaluation.
- **Still refused:** every other code and service, including the other custom-role-eligible clearance codes;
  governance codes; reserved roles; the actor's own roles.
- **Unchanged:** D-100 appointment evidence, the protected writer, the protected-executor refusal, active role
  context, session revocation and fixed audit reason codes.

### Evidence (disposable MySQL)

`apps.access_control.test_v25_clearance_delegation` and `apps.access_control.test_mt03_activation_readiness`. A
mutation probe with the candidate-1 policy made the predefined-role and account-override tests fail, as intended.

## Remaining steps

1. ~~Owner instruction to provision v2.5 on `ctug_workspace`~~ Done 3 Dec 2026 (+1 permission, +1 binding, +2
   receipts; VERIFIED).
2. ~~Rehearsal, provisioning, `-CheckOnly`~~ Done: the launcher reports the delegation available.
3. Independent review of v2.1–v2.5 (still OPEN) before any production use.
