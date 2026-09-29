# Phase 8 — Land Registration

Authorized and completed for synthetic backend development on 2026-09-27. **133 tests, the live Keycloak registration workflow, real API smoke checks and database/identity restart preservation passed.** Legal/institutional, real evidence/signature/provider and production acceptance remain gated. Phase 9 is not authorized or started.

Implementation session checklist:

- Objective: implement the guarded registration lifecycle from assisted draft intake through review, survey/evidence validation, notice/objections, independent approval and atomic synthetic registration, preserving correction and terminal/history paths.
- Dependencies: existing FastAPI/Pydantic/SQLAlchemy, PostgreSQL/PostGIS, Keycloak and immutable evidence/party/survey references. No new package is planned. Real evidence-provider, legal policy, signature/qualification and survey-control acceptance remain explicit gates.
- Architecture: [ADR-029–ADR-031](../adr/phase-8-decisions.md), WF-01/WF-02 and DBI-01–DBI-22; preserve Phase 7's preparation boundary and Phase 6 live identity checks.
- Files: `apps/api/app/modules/registration`, forward migrations 0009–0011 and assets, registration tests/live harness, `docs/phase-8` and baseline references.
- Database changes: additive policy/coordination/submission/review/receipt tables, narrow NOLOGIN function owner, new sealed role revisions, guarded writes to existing canonical entities. Preserve applied migrations and all credentials/volumes.
- API changes: typed registration commands, private detail/history/search and separate pending follow-up status. No public API or direct domain-table writes.
- Security: current scope/MFA, canonical-human independence, sealed evidence, version-bound reviews, retained replay, ordered principal/parcel/case locks and final cadastral mutex. Development/test gate remains enforced.
- Tests: state graph, wrong scope/role, stale and changed replay, revoked authority, correction invalidation, notice/objection guards, missing/stale evidence, signature/survey provenance, fractions/holders, competing registrations and atomic history/outbox.
- Running/expected result: follow the preserving [runbook](development-runbook.md); the 133-test suite and live Keycloak registration workflow passed. See [validation/handoff](traceability-and-handoff.md) for evidence and limits. Synthetic test fixtures are not accepted institutional evidence.
- Next step: Phase 9 React Native survey capture only after further authorization; preserve the explicit offline, provider, legal and later Fabric/certificate/notification gates.

Package:

- [API, state, evidence and security contracts](registration-api-and-security.md)
- [Data dictionary](data-dictionary.md) and [additive schema/hashes](schema-additions.json)
- [Development and preserving recovery runbook](development-runbook.md)
- [Requirements, executed validation, open gates and Phase 9 handoff](traceability-and-handoff.md)
