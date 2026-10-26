# ADR-0018 — PR2 authorization model: six roles, permission catalogue and database-held grants

**Status:** Accepted (PR2-M1 start, 2026-10-26), with the acceptance clarifications below.
Proposed at PR2-M0.
**Deciders:** PR2 project team; approver.
**Relates to:** ADR-0005 (Keycloak OIDC), ADR-0006 (modular monolith), ADR-0013 (realm
provisioning), ADR-0014 (audit), ADR-0019 (jurisdiction).
**Detail:** `docs/prototype/PR2-ROLE-PERMISSION-MATRIX.md`.

## Context

PR1 has five Keycloak realm roles and a code-only map `CAPABILITIES_BY_ROLE`
(`apps/api/app/services/authorization.py`). Every holder of a role has every capability of
that role. Several capabilities (`case:assign`, `district:*`, `audit:view_*`,
`user:manage`, `role:manage`) are declared and never checked by a router.

PR2 requires exactly six authenticated roles plus the public, and modular permissions
inside a role: a legal officer, a finance officer and an auditor share one role but hold
different permissions; only some surveyors may QA or certify; only some land officers may
give final approval. The prompt forbids "dozens of Keycloak roles".

## Proposed decision

1. **Six realm roles**: `citizen`, `surveyor`, `land_officer`, `district_admin` (display
   "District / Community Officer"), `legal_finance_compliance` (new), `national_admin`
   (display "National / System Administrator"). Technical ids of the PR1 roles are kept
   (decision D-01).
2. **Permission catalogue in code** (`app/authz/permissions.py`), PR1 `resource:action`
   syntax, every permission declared once with its role ceiling and baseline flag.
3. **Grants in PostgreSQL**, not Keycloak: `membership_permission_grants` rows attach
   optional permissions to a membership (ADR-0019). Grants are append-and-revoke with
   granter, reason and validity window; never edited or deleted.
4. **Effective permissions** = role baseline ∪ (active grants ∩ role ceiling). A grant
   outside the ceiling is refused at write time and ignored at read time.
5. **One enforcement entry point**: `authorize(principal, permission, resource)` in the
   service layer evaluates role → permission → organization → jurisdiction → case relation
   (ADR-0019) and writes `DENIED` audit rows through the existing `record_outside`
   path. `require_capability` stays as the coarse router gate.
6. **Keycloak stays the authentication authority** (ADR-0005). Tokens carry the realm role
   only; no permission or jurisdiction claim is trusted from a token (consistent with the
   PR1 rule in `core/security.py`).
7. **Administration**: memberships and grants are managed by `national_admin` through the
   API (audited; SoD-4: never one's own). The Keycloak provisioner (ADR-0013) creates the new
   realm role and synthetic users; it does not manage grants.

## Acceptance clarifications (PR2-M1)

Recorded at acceptance so the approved architecture is stated, not implied. They narrow
the proposal; none widens it.

- **Final role ids (D-01 approved):** `citizen`, `surveyor`, `land_officer`,
  `district_admin`, `legal_finance_compliance`, `national_admin`. Public stays
  unauthenticated.
- **Role alone authorises nothing for staff.** For `land_officer`, `district_admin`,
  `legal_finance_compliance` and `national_admin`, the role baseline and any grant take
  effect only through an **active membership** of that role in an organization, and only
  within that membership's **active scopes** (ADR-0019). A staff role with no active
  membership or no active scope holds no staff permission. Citizen permissions are
  relationship-scoped (own records), surveyor field permissions are assignment-scoped
  (own assigned surveys); both also require the account to be active.
- **Fail closed.** An unknown role, a disabled account, an ended membership, a revoked
  scope or grant, or a resource whose jurisdiction cannot be resolved grants nothing.
- **Effective permissions are computed from PostgreSQL on every request**, so a grant
  or revocation takes effect on the next API call. The token supplies identity and the
  realm role only.
- **Implementation location:** catalogue, effective-permission calculation and guards in
  `apps/api/app/authz/`; the PR1 `Capability` values are kept unchanged as permission
  names.
- **Administration (closes PR1 S-12).** `national_admin` manages user accounts (enable and
  disable), realm-role assignment for the six roles, memberships, scopes and grants
  through protected API endpoints. Keycloak changes are made **server-side only**, by
  the API through a dedicated confidential service-account client
  (`sl-dlrbvp-admin-service`) holding only the `realm-management` roles needed to view
  and manage users; its secret is an environment variable read by the API and the
  provisioner, never sent to a browser or mobile client. `district_admin` may view the
  staff of its own district and manage `surveyor` and `land_officer` memberships and
  scopes inside its own district office only. Nobody may change their own account,
  roles, memberships, scopes or grants (SoD-4).
- **Seeding.** The provisioner creates the sixth realm role, the service-account client
  and the synthetic users; the API's identity seed (`app.ops.identity_seed`) creates their
  accounts, memberships, scopes and grants. Neither stores a credential in Git.

## Alternatives considered

| Option | Why not |
|---|---|
| A Keycloak role per job title (registrar, cashier, mediator, auditor…) | Explicitly forbidden by the prompt; explodes the realm; mixes HR structure into authentication |
| Keycloak client roles or groups carrying permissions in the token | Token claims would become an authorization source the API cannot scope by jurisdiction or case; revocation waits for token expiry; contradicts the PR1 "no scope from token claims" rule |
| Policy engine service (OPA, Keycloak Authorization Services) | A new runtime component and policy language for a prototype; ADR-0006 prefers the modular monolith. Can be revisited after PR2 |
| Keep code-only role → capability map | Cannot express "some land officers approve"; fails prompt §9 modular permissions |

## Consequences

- A `users` concept finally exists (ADR-0019 `user_accounts`), closing the gap PR1 comments
  promised but never built.
- PR1 land officers keep approval powers through migrated grants (matrix §5); PR1 tests and
  the 36-step release demo must still pass.
- Every new endpoint needs an authorization test row (generated from the matrix).
- `audit_events` gains permission, organization and jurisdiction context (ADR-0029).
- Role display names change in web and mobile; technical ids do not.

## Open points

- Whether `national_admin` grants need maker-checker (`config.change` policy, D-05;
  PR2-M4).
- Which real office holds which power: **LEGAL VALIDATION REQUIRED**.
