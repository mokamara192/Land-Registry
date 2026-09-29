# Phase 7 validation and Phase 8 handoff

Continuation note, 2026-09-27: the user subsequently authorized [Phase 8](../phase-8/README.md). Its registration implementation and validation supersede earlier statements that Phase 8 is unstarted; the Phase 7 results below remain historical preparation evidence.

2026-09-27. Phase 7 is complete for **synthetic parcel preparation and preliminary GIS**, under ADR-026–ADR-028. It does not accept legal registration, authoritative cadastral measurements or production operations. Phase 8 is not authorized or started. Earlier phase results remain historical baselines.

## Deliverable coverage

| Master Phase 7 deliverable | Implemented behavior and evidence | Boundary |
| --- | --- | --- |
| Parcel CRUD | Guarded create/read/update/retire; expected-version checks; retained receipts; immutable history/audit/private events; real HTTP workflow | Only unregistered, unlinked provisional preparation; delete preserves history |
| Geometry models | Native PostGIS Polygon/MultiPolygon drafts, parent/version FK, GiST index; independent API/database validation | Existing professional observations and accepted geometry remain separate |
| Polygon creation | Closed 2D bounded GeoJSON; holes/multipart; coordinate preservation; invalid topology rejected on save | No claim of instrument accuracy or approved survey |
| Area calculation | Indicative WGS84 spheroid area/perimeter, numeric-string units and method | Legal measurement CRS/control oracle remains LEGAL VALIDATION REQUIRED |
| Intersection checks | Equality, containment both ways, touching, positive-area intersection and disjoint comparison | Shared edges are classified, not automatically prohibited |
| Overlap detection | Current geometry candidates across jurisdictions; restricted matches are opaque; duplicate detection, bounded incomplete indication | Preview never reserves land or provides final clearance |
| Map APIs | Scoped FeatureCollection, bounded bbox/page/vertices, keyset cursor, explicit omission/display flags | Private display geometry only; no web/mobile UI, basemap or public tiles |
| Parcel searches | Scoped UUID detail/history and exact official-number/state search, bounded cursor pagination | No official-number allocation, holder data or public disclosure |

Implementation: [parcel module](../../apps/api/app/modules/parcels), [database migration assets](../../apps/api/migrations/assets), [API/security contract](parcel-api-and-security.md), [dictionary](data-dictionary.md), [additions catalogue](schema-additions.json), [runbook](development-runbook.md).

## Executed evidence

All runs used existing pinned local dependencies and synthetic data. No new package, external provider, production credential, legal policy or blockchain transaction was introduced.

| Check | Observed result |
| --- | --- |
| Initial real database suite | 92 passed / 9 failed; failures exposed unqualified PostGIS bbox operators under the secure search_path. Retained database `dlrbvp_test_b08d8e0c488642ba` records the applied 0007 state |
| Forward correction | 0008 added without rewriting 0007. Intermediate fresh suite: 101 passed, retained database `dlrbvp_test_e2d84677a65a4c0e` |
| Expanded regression and adversarial suite | **108 passed**, 39.17 seconds, retained database `dlrbvp_test_a5598ca8daec4e2d`; 80 prior tests plus 28 parcel cases |
| Live IAM → HTTP → database | **Passed** in `dlrbvp_test_38d64e0fb44b49cf`: actual Keycloak login/OTP, independent provisioning/role review, old/new role revisions, CRUD/history, geometry/map/search, stale edit, scope denial and current grant revocation |
| Spatial budgets/index | 210 clustered candidates produce an incomplete preview capped at 200; eleven 497-point features paginate 10 then 1; a selective query over a 1,400-feature grid actually uses `ix_parcel_draft_geom` under EXPLAIN ANALYZE, without forcing the planner |
| Accepted record boundary | Structural synthetic accepted fixture uses current accepted search geometry for preview; current detail suppresses old draft metrics; original draft remains readable; UPDATE/RETIRE are denied |
| Preserved normal development database | `up` checks existing role/credential invariants; forward migration to 0008 succeeds. No real policy, human or grant fixtures are seeded there |
| Actual HTTP smoke after migration | Live/ready/OpenAPI 200; anonymous identity/admin/parcel/map calls 401; temporary server stopped |
| Static/dependency/document review | Ruff passed; `pip check` found no broken requirements; git whitespace check passed; 106 local documentation links resolve; frozen Phase 3 catalogue and Phase 5/6/7 migration-asset hashes match |

The suite also tests missing MFA/current scope, malformed GeoJSON at both API and database entry points, holes/multipart/self-intersections, hidden intersections, same-content retry versus changed replay, concurrent edits with exactly one succeeding version, linked-record retirement denial, immutable history, direct-write/helper denial and DELETE request-body limits. Tests seed synthetic metadata with an administrator only in isolated test databases; this is not an alternative provisioning or acceptance procedure.

One existing Starlette warning reports deprecated use of httpx in TestClient. It remains visible; no dependency was added to silence it. Test databases, generated synthetic IAM users and protected reports/credentials are retained. No recovery/reset/destructive command was run. The Phase 6 restart-preservation evidence remains historical; this phase's smoke/forward migration is not a backup-restore drill.

## Requirements and gates

REQ-1.04.1–REQ-1.04.7 / US-07 gain operational preparation, native topology checks, indicative measurements, private mapping and history support. **AC-11 and AC-12 remain partially open**, because they require approved survey-control/tolerance fixtures, real accuracy rejection, concurrent final registration, numbering and authorized legal corrections. Passing WGS84 preview fixtures or a draft edit race does not satisfy those acceptance criteria.

DBI-03/04/05/18 are exercised narrowly for immutable draft/receipt records, current authority, fresh assurance and command serialization. Existing parent/version constraints and frozen schema enforcement remain active. This does not close the entire DBI-01–DBI-22 register: accepted geometry, sealed professional evidence, canonical-human legal approval, rights/effect history, issuance/release, proof confirmation, cross-provider reconciliation and recovery remain at their earlier gates. See [Phase 5 DBI register](../phase-5/traceability-and-handoff.md) and [Phase 6 disposition](../phase-6/traceability-and-handoff.md). Phase 4 P4-R01–P4-R08 retain their recorded status.

| Gate | Required next evidence |
| --- | --- |
| P7-G01 — Authoritative GIS | Validated CRS/control data and approved transformations/measurement/topology policy, multipart/holes/accuracy decisions; LEGAL VALIDATION REQUIRED |
| P7-G02 — Final acceptance concurrency | Complete candidate set in an approved common analysis frame under cadastral → principal → parcel/case lock order; cross-jurisdiction races and boundary corrections |
| P7-G03 — Legal parcel lifecycle | Approved numbering/tenure/registration policy, professional evidence and decisions, linked-case handoff, rights/lineage history; LEGAL VALIDATION REQUIRED |
| P7-G04 — Institutional authority/privacy | Real identity/mandate/evidence verification, removal of dev gate only via reviewed migration, approval of private map fields and opaque conflict disclosure |
| P7-G05 — Operations and clients | Representative performance/abuse tests, rate limiting, TLS/key custody, backup restore, basemap licensing and later web/React Native/offline workflows |

No open gate has been silently marked accepted. Map/page limits and five-second database statement/two-second lock timeouts are development safeguards, not approved service commitments. The private API still requires operational abuse controls before pilot.

## Exact Phase 8 handoff

After authorization, implement the full land registration lifecycle from the master specification and WF-01. Start by documenting the lifecycle and evidence/authority contracts against the frozen case/application/decision/rights/survey model. Then add reviewed forward migrations and domain entry points for intake, submission, assignments, document/survey checks, corrections, objections/notices where validated, independent approval and final registration. Preserve later-phase client ownership and institutional gates; do not create legal defaults to make a demo pass.

Before any new writer links a draft parcel to a case, survey, right, restriction, certificate or proof stream, coordinate through the shared locks and make the preparation guard aware of that link. Reauthorize at handoff and pin exact draft/survey/evidence versions. Keep professional survey observations distinct from preliminary drawn coordinates. Extend accepted writes only after DBI/GIS evidence is implemented and tested, including simultaneous neighboring/cross-jurisdiction acceptance.

Final registration must allocate validated references, preserve legal/operative rights pointers and history, append immutable decisions/audit/events/outbox work atomically, and reconcile storage/signing/Fabric separately. It must not emit ParcelRegistered from a draft edit, treat submission as ledger confirmation, publish an unconfirmed certificate, or expose holders through Phase 7 map/search responses. Later mobile capture must retain offline work and route material conflicts to human review.
