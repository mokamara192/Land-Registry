# Phase 7 — Parcel and GIS Module

Continuation note, 2026-09-27: the user subsequently authorized [Phase 8](../phase-8/README.md). Its registration implementation and validation supersede earlier statements that Phase 8 is unstarted; the Phase 7 results below remain historical preparation evidence.

Authorized 2026-09-26; completed for synthetic parcel preparation and preliminary GIS on 2026-09-27. **108 tests and the live Keycloak/API/PostGIS workflow passed.** Legal registration, accepted-boundary mutation, authoritative cadastral measurements and production acceptance remain gated. Phase 8 is not authorized or started.

- [Parcel API, GIS and security contracts](parcel-api-and-security.md)
- [Development runbook](development-runbook.md)
- [Data dictionary](data-dictionary.md) and [additions catalogue](schema-additions.json)
- [Validation, open gates and Phase 8 handoff](traceability-and-handoff.md)
- [ADR-026–ADR-028](../adr/phase-7-decisions.md)

Implementation session:

- Objective: provisional parcel CRUD, native polygon models, indicative area/perimeter, intersection/overlap preview, scoped parcel searches and bounded GeoJSON map APIs.
- Dependencies: existing FastAPI/Pydantic/SQLAlchemy, PostgreSQL/PostGIS, Keycloak and Phase 6 current identity boundary. No new package is needed. Authoritative CRS, legal numbering and survey/registration evidence remain LEGAL VALIDATION REQUIRED.
- Architecture: [ADR-026–ADR-028](../adr/phase-7-decisions.md); preserve accepted cadastral records and all previous phases' gates.
- Files: `apps/api/app/modules/parcels`, forward migrations 0007/0008 and frozen assets, `apps/api/tests/test_parcels.py`, live identity/parcel harness, `docs/phase-7` and current status references.
- Database changes: two operational tables, provisional draft pointer, role revisions, indexes and restricted guarded entry points; no historical migration edits.
- API changes: parcel CRUD/history, geometry analysis/registry overlap preview, bounded map and search routes. Explicit private allowlist; no public/ownership response.
- Security: current scope, fresh write MFA, immutable history, expected-version/idempotency checks, safe hidden-conflict response, no unguarded accepted-boundary writes.
- Tests: real PostGIS topology/measurement/index queries, restricted-role HTTP integration, scope/replay/history/retirement/concurrent mutation cases.
- Running/expected result: the runbook resumes preserved services and runs isolated tests; valid scoped draft commands append history, revoked/out-of-scope commands fail, and preview/map responses carry their limits. Normal development migration and HTTP smoke passed.
- Next step: Phase 8 Land Registration only after further authorization. Accepted-geometry/legal workflow gates stay explicit in the handoff.
