# Phase 6 — Identity and Access

Subsequent status, 2026-09-27: Phase 7 was authorized and completed for synthetic parcel preparation/preliminary GIS. See the [Phase 7 validation and current handoff](../phase-7/traceability-and-handoff.md). The dated Phase 6 findings and then-current authorization statements below are preserved as history.

Authorized 2026-09-24; completed for synthetic development on 2026-09-26. Actual Keycloak login/MFA, tokens, current session validation, scoped identity administration and revocation integration are implemented and validated. Institutional and production acceptance remain separate gates. Phase 7 is not authorized or started.

## Package and evidence

- [Identity/API/security contracts](identity-api-and-security.md): login/session architecture, roles, permissions, provisioning, human review and MFA/recovery boundaries.
- [Development runbook](development-runbook.md): preserving bootstrap, configuration, API startup, real identity tests, worker reconciliation and safe stop.
- [Validation and Phase 7 handoff](traceability-and-handoff.md): all nine master deliverables, executed evidence and carried-forward gates.
- [ADR-023–ADR-025](../adr/phase-6-decisions.md): architecture and reviewed completion corrections.
- [Additive schema catalogue](schema-additions.json) and [dictionary](data-dictionary.md): two immutable operational tables, session cutoff and forward-only migrations 0005/0006.
- [Pinned Keycloak profile](../../infrastructure/development/identity/versions.json), [API identity module](../../apps/api/app/modules/identity/administration.py) and [role templates](../../apps/api/migrations/assets/identity-role-templates.json).

Validation: **80 automated tests passed**, real web/mobile OIDC flows passed, eight additional client-policy rejection checks passed, actual HTTP provisioning/revocation integration passed, and IAM restart preservation passed. Lint, dependency consistency and live API smoke checks passed. These results do not approve real officer mandates or legal workflows.

## Implementation session

- Objective: actual Keycloak/OIDC authorization-code login with PKCE, MFA, access/refresh/logout/session controls, scoped registry grants, independently reviewed user provisioning and government permission templates.
- Dependencies: existing Python API/locked dependencies and PostgreSQL foundation; a reviewed Keycloak image; synthetic local accounts only. Real institutional identity/mandate policy remains LEGAL VALIDATION REQUIRED.
- Architecture: [ADR-023–ADR-025](../adr/phase-6-decisions.md). Keycloak authenticates; registry grants authorize. No password grant or browser-localStorage token scheme. Next.js/native product interfaces remain their later phases; real protocol flows were exercised against the Keycloak login pages.
- Files: `infrastructure/development/identity`, API identity module/tests and new migrations, `docs/phase-6`, ADRs and current status references.
- Database changes: additive access-change request/decision records; fixed role/permission templates; narrow SECURITY DEFINER mutation boundary and immutable audit. Preserve existing schema/migrations and all land-record history. No parcel/rights/certificate writes.
- API changes: authenticated permission introspection and independently reviewed identity/grant administration; current issuer session assurance for protected requests; local denial precedes external revocation reconciliation.
- Security review: code/PKCE/state/nonce, refresh reuse, OTP assurance, introspection outage/revocation, canonical-person separation, scope delegation, idempotency and concurrent grants/disables; no authority from JWT role claims.
- Tests: unit/adversarial PostgreSQL tests plus real Keycloak login/refresh/logout/MFA and cross-boundary verification; existing realm/client IDs, users, signing keys and credential files survive restart. Details and limitations are recorded in the validation document.
- Running/expected result: use the runbook's commands; health/readiness succeed, protected routes require current sessions and grants, and reviewed changes preserve audit/history. No real users or legal authority are seeded.
- Next step: Phase 7 Parcel/GIS only after further authorization. DBI and institutional/production gates remain explicit; web BFF and native product integration retain their Phase 11/9 assignments.
