# Phase 7 — Parcel and GIS Module

Authorized 2026-09-26. Implementation and validation in progress. Phase 8 is not authorized or started.

Implementation session:

- Objective: provisional parcel CRUD, native polygon models, indicative area/perimeter, intersection/overlap preview, scoped parcel searches and bounded GeoJSON map APIs.
- Dependencies: existing FastAPI/Pydantic/SQLAlchemy, PostgreSQL/PostGIS, Keycloak and Phase 6 current identity boundary. No new package is needed. Authoritative CRS, legal numbering and survey/registration evidence remain LEGAL VALIDATION REQUIRED.
- Architecture: [ADR-026–ADR-028](../adr/phase-7-decisions.md); preserve accepted cadastral records and all previous phases' gates.
- Files: `apps/api/app/modules/parcels`, forward migration 0007/assets/tests, `docs/phase-7` and current status references.
- Database changes: two operational tables, provisional draft pointer, role revisions, indexes and restricted guarded entry points; no historical migration edits.
- API changes: parcel CRUD/history, geometry analysis/registry overlap preview, bounded map and search routes. Explicit private allowlist; no public/ownership response.
- Security: current scope, fresh write MFA, immutable history, expected-version/idempotency checks, safe hidden-conflict response, no unguarded accepted-boundary writes.
- Tests: real PostGIS topology/measurement/index queries, restricted-role HTTP integration, scope/replay/history/retirement/concurrent mutation cases.
- Running/expected result: preserving development runbook and actual evidence will be recorded after execution.
- Next step: complete the module and hand off registration only after further authorization. The accepted-geometry/legal workflow gates stay explicit.
