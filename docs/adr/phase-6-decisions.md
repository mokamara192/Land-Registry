# Phase 6 identity and access decisions

2026-09-24. Implements authorized Identity and Access, preserving ADR-004 and ADR-020–ADR-022.

## ADR-023 — Actual Keycloak with isolated durable state

Use the reviewed Keycloak 26.7.4 release in a digest-pinned local container and a separate Keycloak-owned PostgreSQL database. Its account cannot access registry data. Reuse the development database server/network without altering the Phase 5 Compose configuration or volume. Bootstrap uses a temporary service account rather than an application password grant; replace it with an isolated realm operator and disable the bootstrap client after successful setup. Secrets remain in protected ignored files; restarting never resets the realm, signing keys, users or credentials.

Create separate confidential web and public mobile clients with exact development callbacks, PKCE S256, explicit API audience, no implicit/direct-password grant, no wildcard redirects and rotating refresh tokens. Keycloak hosts the login/MFA UI. The Phase 6 protocol harness exercises real browser-form/code flows without becoming a product login form. Next.js encrypted cookie-session integration and native secure storage/system-browser integration remain Phase 11/9 client deliverables under ADR-004; they are not replaced with FastAPI cookie sessions.

Use named category roles as coarse IAM labels only. MFA enrollment is mandatory for synthetic privileged users and registry privilege checks require server-derived OTP assurance plus recent authentication. Recovery is an audited administrative process; no silent factor removal or emergency legal override.

Migration impact: a new isolated IAM database and Keycloak realm/clients; no existing issuer/subject mappings rewritten. The existing local issuer URL remains stable. Image/identity custody and production TLS/HA/backup are separate acceptance gates.

2026-09-26 validation correction: Keycloak 26.7 copies a `Conditional 2FA` subflow, not the older `Conditional OTP` name. Configure that subflow and OTP as REQUIRED; disable its conditions and unused organization/federation alternatives. Update existing authenticator AMR configuration by ID on retry. Validate the actual graph as well as the realm binding. This is a preserving realm configuration update, not a realm/account/key reset. Existing synthetic sessions are not evidence of the corrected flow; validation creates fresh accounts and sessions. The recovery factors remain disabled in this local profile.

## ADR-024 — Current session assurance before database work

Validate JWT signature/issuer/audience/type/time and approved client, then call the configured issuer's introspection endpoint with a narrowly configured confidential client. Initially do not cache positive introspection responses. Inactive/expired/revoked sessions fail closed; an unavailable IAM dependency returns a safe 503. No IAM call occurs under database coordination locks.

Carry verified session, authentication-method, authentication-time and assurance-observation data in the existing transaction-bound signed database context. Sensitive mutations recheck freshness after acquiring locks. Normal JWT role strings and caller-supplied MFA flags never authorize a mutation. Local user disable denies immediately while any external session revocation remains separately reconciled; offline device evidence is preserved.

Migration impact: additive signed context fields and new guard functions; historical legal/proof bytes are unchanged. Phase 5 cryptographic unit tests may explicitly disable introspection only in test/development settings; real development configuration enables it. A live session check reduces exposure but is not a proof of an approved T-05 bound or atomic IAM/database revocation.

## ADR-025 — Independently reviewed, narrowly granted identity changes

Add immutable `iam.access_change_requests` and `iam.access_change_decisions` as operational identity administration records, separately catalogued with SQL and dictionary. Requests bind an operation UUID, immutable typed action/target/payload, current policy and sealed evidence manifest. Approval locks involved principals in UUID order, rechecks both actors' current scopes, freshness, target version and distinct canonical Persons, and atomically applies the approved identity/grant change with immutable decision and `ops.audit_entries` evidence. Neither requester nor approver may approve a grant for their own canonical Person. A request replay with changed content is rejected.

Reuse `iam.users`, `iam.roles`, `iam.permissions`, `iam.grants` and append-only `iam.grant_versions`; do not invent a competing authorization model. Grant roles expand to explicit permission versions scoped to the exact requested jurisdiction or administration boundary. Government grants require a sealed mandate and applicable validated policy; synthetic fixtures may exercise SYNTHETIC_ONLY policies only in development/test. Fixed capability templates are not institutional approval. No general INSERT/UPDATE privilege is granted to API users, and no land-record mutation is enabled.

A separate NOLOGIN identity mutator owns only fixed-search-path entry points and has narrowly scoped RLS/table privileges. The API can execute reviewed entry points only. Privileged bootstrap fixtures are explicit, synthetic and not a production user-provisioning bypass. Real private evidence verification and institutional mandate acceptance remain required before live authority is provisioned.

Until the identity/evidence validation pipelines and institutional approvals exist, mutation entry points additionally require a development/test context key. This permits real protocol/database validation with synthetic accounts while preventing these metadata-only checks from granting live officer authority. Removing that restriction requires a reviewed forward migration and the evidence gates, not an environment bypass flag.

Migration impact: new forward-only revisions and two operational tables, without editing applied Phase 5 migrations. Additive technical permission definitions and immutable role revisions carry no user authority until explicitly granted. Current grant/policy and shared principal-lock requirements remain applicable to every later protected domain operation.

2026-09-26 completion review: add a protected immutable-request review read and correct scope checks for replay of jurisdiction grant revocations. Add `iam.users.session_cutoff_at`; disable and re-enable advance this cutoff under the principal lock. The signed database context must carry an authentication time strictly after the cutoff, so old sessions cannot regain registry access on reactivation, including sessions created while locally disabled. Local disable still precedes asynchronous Keycloak logout. These are forward migration 0006; applied revisions 0001–0005 and their assets remain unchanged. No legal or proof history is rewritten.
