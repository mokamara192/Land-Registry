# Phase 5 validation and Phase 6 handoff

Continuation note, 2026-09-26: [Phase 6 validation](../phase-6/traceability-and-handoff.md) records the now-completed development IAM work. The original Phase 5 results and pending status below remain an as-of-2026-09-24 historical record.

2026-09-24. [Index](README.md). User authorization covers Backend Foundation. The foundation is implemented and validated in isolated synthetic development. Phase 6 is not authorized or started. Institutional, legal, business-workflow and production acceptance remain distinct.

## Master deliverables

| Phase 5 item | Implementation | Evidence |
| --- | --- | --- |
| FastAPI project | Modular monolith under `apps/api/app` | Live Uvicorn HTTP checks and HTTP contract tests |
| Configuration | Typed explicit environment, secret file, fixed issuer/JWKS, TLS rules | Unsafe configuration rejection tests; real local environment starts |
| Database integration | Synchronous SQLAlchemy/Psycopg units, restricted runtime role | Real PostgreSQL identity/permission queries and readiness |
| Alembic migrations | Four forward-only revisions from frozen Phase 3 catalogue | Fresh database upgrades, 85 domain tables, 276 FKs, all 88 application/tooling tables forced RLS |
| Authentication | Cryptographic RS256 OIDC boundary | Wrong signature/algorithm/issuer/audience/type/time rejected; cache rotation/outage tests |
| Authorization | Current local identity and exact scoped grant, private signed context | Forged GUC, cross-connection/transaction replay, missing scope and policy disable tests |
| Logging | Dedicated JSON handler, route-template allowlist | Logs exclude tokens, query text, raw paths, private errors and invalid correlation input |
| Error handling | Safe envelope and dependency failures | 401/403/404/500/503 paths; no exception/SQL detail disclosure |
| API versioning | `/api/v1` identity and technical administration | Route/OpenAPI tests; domain endpoints unavailable |
| Health checks | Process liveness and database/schema/role readiness | Real HTTP 200; protected routes 401 without token |
| OpenAPI | Typed success/error schemas and bearer security | `/openapi.json` and `/docs` in development; disabled outside local environments |

## Executed development evidence

- Full suite: **51 tests passed**, including 29 real PostgreSQL/PostGIS tests, 16 cryptographic-token tests and six API/configuration tests. The final run completed in 11.07 seconds against fresh synthetic database `dlrbvp_test_e907cdb968da4cab`. No database test was skipped. Timing is an observation, not a service target.
- Actual PostgreSQL **18.6** / PostGIS **3.6.4** runs in the digest-pinned image; native Psycopg, Pydantic-core, cryptography and SQLAlchemy dependencies work on Python **3.14.7 / Windows x64**.
- `ruff check` passes; `pip check` reports no broken requirements. Hash-required wheel installation dry-run resolves all **37** pinned packages.
- A real loopback Uvicorn server returned expected status codes on five endpoints and shut down cleanly. Real authenticated endpoint integration used the real restricted database role and ephemeral RSA/JWKS fixtures; an actual Keycloak realm has not been deployed.
- Safe stop/resume and repeated `upgrade head` passed separately from a fresh install: credential files, database identity and context keys remained unchanged. After Docker Desktop became unavailable during final verification, it was restarted and the existing database resumed without state replacement; the final suite passed afterward. Backup restore remains a separate pending gate.
- One known test-tool deprecation warning remains for Starlette's HTTPX TestClient compatibility path. It is not suppressed or presented as a runtime failure.
- Documentation links, the foundation SQL/catalogue digest and original Phase 3 SQL/catalogue hashes match. Generated credentials, environment files, installation reports and virtual environments are ignored by Git. No secrets were staged or committed.
- The Phase 5 database was safely stopped after final validation. Its named volume, retained test databases and credentials remain available for the runbook's `up` command. The smoke API shut down cleanly; Fabric state was not modified.

Tests use clearly synthetic account/policy/evidence metadata. Positive privileged fixture inserts prove structural enforcement only, never verified documents, legally valid decisions or functioning external adapters. No real policy, human grant, parcel or certificate is seeded in the development database.

## DBI-01–DBI-22 disposition

The Phase 4 handoff requires each applicable guard before application access. This implementation enables only the foundation identity and technical-health reads; **all domain mutation paths remain closed**. The following register carries every obligation forward. A closed path is not a passing domain acceptance test. Opening any feature path requires its trusted mutation procedure, current authorization, shared transaction locks and adversarial workflow tests in the relevant authorized phase.

| Obligation | Foundation evidence | Remaining gate before enabling its feature |
| --- | --- | --- |
| DBI-01 Stable identity | UUIDs/unique identifiers migrated | Legal allocator/import policy, aliases and lineage |
| DBI-02 Parent/version ownership | Full FK graph; cross-document pointer rejection | State-specific required heads and atomic root/version commands |
| DBI-03 Immutable history | 59 history guards, nine sealed collection boundaries; signed-manifest append rejection and concurrent seal test | Complete-set validation and sealing before every accepted/reference transition; privileged maintenance audit |
| DBI-04 Current scope | Signed context, own-column RLS, exact technical grant, forged/replayed context rejection, no runtime domain writes | Domain-specific row/column/export policies; IAM revocation and shared principal/grant locking |
| DBI-05 Independent humans | Service accounts and duplicate accounts for one Person rejected; distinct-human structural fixture accepted | Verified canonical identity, current mandate/grants, fresh assurance and concurrent legal approval guards |
| DBI-06 Subtypes | Baseline typed FKs and kind checks migrated | Complete/exclusive case and party subtype mutation guards |
| DBI-07 Holder sets | Rational field constraints and holder-collection sealing boundary | Active set nonempty, exact rational totals and tenure-specific legal policy |
| DBI-08 Legal effect | Independent recording/operative pointers and history preserved | Pending-effect conflicts, current-guard promotion and authorized retrospective evidence |
| DBI-09 Transfer/hold races | Stable roots and expected-version columns present; runtime writes denied | Shared parcel/principal locks, multi-right transaction, history/audit/outbox atomicity |
| DBI-10 Spatial races | Geometry/SRID checks and GiST indexes migrated | Global cadastral mutex, fresh complete candidate snapshot and batch-pair tests |
| DBI-11 Accurate geometry | Spatial evidence/CRS references retained | Authoritative projected CRS/units, accuracy and legal topology validation |
| DBI-12 Immutable bytes | Exact version FKs/hash lengths; manifest membership freeze tested | Actual upload scan/finalize, exact bytes/content and availability verification |
| DBI-13 Signatures | Immutable signature/key/evidence structures retained | Cryptographic signer eligibility, key revocation, original manifest verification |
| DBI-14 Ordered publication | ADR-008 fields and coverage/proof collections retained | Complete covered rights, staged issuance, current authority and all proof prerequisites |
| DBI-15 Terminal lifecycle | Baseline event/result/parent constraints retained | Immediate-predecessor transition graph and rejection of terminal-state successors |
| DBI-16 Proof confirmation | Event/attempt/confirmation schema retained | Real private commitment verification, authenticated receipts and ambiguous submission reconciliation |
| DBI-17 Proof ordering | Stream/dependency FKs, no-self constraint and dependency seal available | DAG/immediate predecessor checks and no post-submission dependency changes |
| DBI-18 Idempotency | Principal/operation uniqueness and semantic fields retained | Current reauthorization, complete semantic equality and retained result replay |
| DBI-19 Offline sync | Base/accepted/receipt/cursor schema retained | Exact manifest, current device/assignment, durable receipt and preserved conflict tests |
| DBI-20 Cursor ordering | Per-survey root counter and sequence PK retained | Root-lock allocation plus delta in the same commit; scope-change re-snapshot |
| DBI-21 Worker leases | Stable event/consumer, lease generation/attempt fields retained | Generation-fenced result updates, duplicate/crash/reconciliation tests |
| DBI-22 Recovery | Recovery/checkpoint structures retained; normal stop/resume tested | Cross-store restore/fencing, current adverse-state reconciliation and lost-evidence handling |

## Open gates

All D-01–D-18 and institutional participation decisions remain open; LV-01–LV-08 remain **LEGAL VALIDATION REQUIRED**. No numerical test limit establishes an approved SLA, national CRS, survey accuracy or legal notice rule. Preserve Phase 4 P4-R01–P4-R08 and institutional gates as recorded; no Fabric source, identity, ledger or channel state changed in Phase 5.

Production approval still needs platform/dependency vulnerability/provenance review, managed credentials/rotation, TLS deployment, actual IAM integration, measured revocation, load/failure tests, backup restore, audit retention, operational monitoring and all applicable feature gates above. No migration permission or application-table ownership may be used to bypass these gates.

## Exact Phase 6 handoff

After user authorization, implement Identity and Access: validate and deploy Keycloak, realm/client settings and real access-token claims; login/refresh/logout and session revocation; MFA architecture and assurance rules; user provisioning and canonical-human linkage; approved role/permission/scoped-grant administration. Preserve the existing identity tables and technical token boundary.

Introduce narrowly granted provisioning/grant mutation entry points with durable audit and current principal/grant locking. Test alias accounts, disabled/revoked identities, token/session revocation, stale role claims, policy expiry, scope changes and separation of duties against the real issuer. Do not seed legal officer powers from development role strings or infer authority from Fabric identities. Close the relevant DBI-04/05 gates before opening those paths. Parcel/GIS and later legal workflow implementation remain subsequent phases.
