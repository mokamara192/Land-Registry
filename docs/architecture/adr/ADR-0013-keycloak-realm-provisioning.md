# ADR-0013 — Keycloak realm provisioning: import creates, reconciliation configures

**Status:** Accepted · **Date:** 2026-10-14 · **Milestone:** PR1-M2
**Related:** ADR-0005 (authentication model)

## Context

PR1-M2 was blocked by an identity provider that was structurally healthy and
functionally unusable. Keycloak started, reported itself ready, authenticated users and
issued tokens — and those tokens carried no `realm_access.roles`. Every role check saw a
user with no roles, so authentication worked and authorisation granted nothing.

### Root cause

The realm import file declared an empty array:

```json
"clientScopes": []
```

That instructs Keycloak to create **no** client scopes for the realm. The built-in scopes
`roles`, `profile`, `email`, `basic`, `acr` and `web-origins` were therefore never
created. The clients' own `defaultClientScopes` declarations then had nothing to link to,
and the links silently did not happen.

The diagnostic made it unambiguous:

```
--- client scopes that exist in the realm ---
offline_access
  roles: MISSING   profile: MISSING   email: MISSING

sl-dlrbvp-web
  default scopes : (NONE)
  evaluated granted realm roles: (none)
```

### This is not a Keycloak defect

Stated plainly, because an earlier working assumption was that the import was at fault:

- **Keycloak 26.8 honours `defaultClientScopes` correctly.** Once the empty
  `clientScopes` array was removed, the built-in scopes were created *and* the clients'
  declared default-scope links were applied by the import, verified on a clean volume.
- **No upstream defect is confirmed, and none is claimed.** The failure was caused by this
  project's realm representation, not by Keycloak.
- The misleading part was the *silence*: suppressing the scopes produced no import error,
  no warning, and perfectly valid tokens. Only the missing claims revealed it.

A second, separate lesson: two of the "failures" during diagnosis were bugs in our own
admin-API queries, not in Keycloak — the granted-roles evaluation endpoint needs the role
container in its path (`/evaluate-scopes/scope-mappings/{realm}/granted`), and the
evaluation representation's field is `mapperName`, not `name`. Both made correct
configuration look broken.

## Decision

**Realm import creates resources. An explicit, idempotent provisioning step configures
and verifies them. Keycloak is not considered ready until that step succeeds.**

### 1. Division of responsibility

| Stage | Owns | Mechanism |
|---|---|---|
| Import | Realm, roles, clients, protocol mappers, token policy | `--import-realm` from `realm-sl-dlrbvp.json` |
| Provisioning | Client-scope links, role scope mappings, client secrets, synthetic users, verification | `provision.py` over the Admin REST API |

The realm JSON remains the single declaration of realm *structure*, and still declares
`defaultClientScopes`. Provisioning does not replace it; it reconciles and then proves the
end state, so a representation that fails to produce the intended state cannot pass
unnoticed again.

### 2. Reconciliation, not blind application

`infrastructure/docker/keycloak/provision/` contains:

| File | Role |
|---|---|
| `kc_admin.py` | Admin REST client, standard library only |
| `desired_state.py` | Declarative desired state: roles, required scopes, client specs, users |
| `provision.py` | Reconciles desired versus actual, then asserts |
| `diagnose.py` | Read-only effective-configuration report |

For client scopes the sequence is exactly:

1. `GET /client-scopes` and resolve the real IDs of `roles`, `profile`, `email`
   (plus `basic`, `acr`, `web-origins`).
2. Resolve each target client's internal UUID from its `clientId`.
3. `GET /clients/{uuid}/default-client-scopes` to read **actual** state.
4. Compute the difference against desired state.
5. `PUT /clients/{uuid}/default-client-scopes/{scopeId}` for each missing scope only.
6. Re-read and assert the scope is attached.
7. Exit non-zero if any assertion fails.

Nothing is appended blindly, and nothing is assumed to have worked.

### 3. Idempotent and non-destructive

A second run applies no changes and reports no errors:

```
provision: changes applied: 0
provision: Keycloak provisioning verified. Identity provider is ready.
```

One deliberate exception: user passwords are written on every run. A password hash cannot
be read back, so there is nothing to compare and no way to detect drift. The write is
idempotent in outcome and is not reported as a change; the real-token verification in the
same run is what proves the credential works.

**Verification record (PR1-M2 final sweep, 2026-10-21).** `keycloak-init` was run twice in
succession against the live realm. Both runs exited 0, both reported
`changes applied: 0`, and both ended `Keycloak provisioning verified. Identity provider is
ready.` The `identity_usable` readiness check and the real-token API integration suite
passed against the same realm. This records evidence, not a change to the decision.

### 4. Least privilege retained — `fullScopeAllowed` stays off

`fullScopeAllowed` is `false` on every client. With it on, a client's tokens can carry
every realm role that exists, including any added later — the opposite of least privilege,
and a direction Keycloak itself is moving away from.

Instead each interactive client receives an explicit realm-role scope mapping for exactly
the five authenticated PR1 roles. Reconciliation both adds and removes mappings, so the
client converges on its declared privilege rather than only ever widening.

This does not widen any individual's access. A token still carries only the roles that
user actually holds; the scope mapping bounds what the client is *able* to represent. All
five roles are permitted on the web and mobile clients because different users of the same
client are legitimately citizens, surveyors, officers and administrators.

**There is no `public` Keycloak role, and there must never be one.** Public access is the
absence of authentication. The provisioner fails if a role named `public` appears.

### 5. The resource server is not configured like an interactive client

`sl-dlrbvp-api` is bearer-only: it validates tokens and never mints them. It therefore
receives no user-facing client scopes and no role scope mappings. It is verified to be
bearer-only and to have `fullScopeAllowed` disabled, and nothing more is applied to it.

### 6. Application code never fabricates claims

No workaround was introduced in FastAPI, Next.js or React Native. The API reads roles from
`realm_access.roles` and from nowhere else; it does not infer, default or synthesise a
role when the claim is absent. A token without roles authorises nothing, which is the
correct behaviour and the reason the defect was visible at all.

### 7. Readiness depends on functional usability

`identity_usable` is a **required** readiness dependency. It mints a real token for a
known synthetic user and asserts the claims authorisation depends on. A Keycloak container
answering its own health endpoint is explicitly not sufficient.

The probe deliberately holds **no Keycloak administrative credentials**. Granting the API
admin rights to introspect configuration would be a worse security position than the
problem it solves. A successful token probe functionally proves realm, clients, scope
links, roles and test users in one act, which is stronger evidence than reading config.

## Consequences

- Provisioning is a hard gate: `keycloak-init` exits non-zero and the identity provider is
  not treated as ready if the end state is wrong.
- The realm JSON and the provisioner must agree. They are both reviewed, and the
  provisioner asserts the result, so disagreement surfaces immediately rather than as
  missing claims weeks later.
- Changing realm *structure* still requires rebuilding the realm, because import does not
  overwrite an existing realm. The reset procedure is documented in
  `infrastructure/docker/keycloak/README.md` and in `docs/development/SETUP.md`.
- The provisioner needs admin credentials. It runs as a short-lived one-shot container and
  is the only component that holds them; the API never does.
- Regression protection is permanent: `tests/integration/test_token_claims.py` fails if the
  required scopes disappear, asserting `realm_access.roles` presence for every
  role-holding user and the `email`/`preferred_username` claims that prove the `profile`
  and `email` scopes are attached.

## Alternatives considered

- **Rely on the import alone.** Rejected: that is what failed, and it failed silently.
- **Patch missing claims in the API.** Rejected outright. Fabricating a role the identity
  provider did not issue destroys the trustworthiness of every authorisation decision.
- **Enable `fullScopeAllowed`.** Rejected: it would have masked the symptom while
  abandoning least privilege.
- **Require clients to request `roles` as an explicit OAuth scope.** Rejected: a default
  client scope is meant to apply automatically, and compensating client-side would hide a
  server misconfiguration.
- **Repair scope links from a shell script using `kcadm`.** Attempted and abandoned: CSV
  output parsing proved fragile, the image lacks `awk`, and the script could not assert
  its own result. The Admin REST API with explicit reconciliation is both clearer and
  verifiable.
