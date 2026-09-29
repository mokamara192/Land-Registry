# Phase 8 validation and Phase 9 handoff

2026-09-27. User authorization covers Land Registration. This phase implements the complete backend state graph for synthetic development; legal/institutional acceptance and later clients/providers remain distinct. Phase 9 is not authorized or started.

## Coverage and limits

| Baseline | Delivered in Phase 8 | Remaining acceptance |
| --- | --- | --- |
| WF-01, REQ-1.02.1–12, AC-04–06 | Attributed assisted draft, immutable submission, private tracking/history, review assignment, corrections, approval, rejection, withdrawal, suspension and policy-controlled notice/objections | Verified representation/identity/consents, applicant-facing reason/referral presentation, upload/provider byte verification, citizen/government clients, institutionally approved policy |
| WF-02, REQ-1.03.1/3/6/8 | Current survey assignment and exact sealed professional-version acceptance; device/signature/point/accuracy metadata guards | React Native capture/sync, actual signatures, device custody, licensing and authoritative control/CRS evidence |
| REQ-1.04.2/3, AC-11/12 | Final global cadastral mutex and complete common-frame checks across jurisdictions; stable synthetic numbering | Institutional CRS/topology/numbering, national data reconciliation, performance and real survey acceptance; these ACs are not unconditionally closed |
| REQ-1.05.1–4, AC-13/14 | Exact sole/fractional/undivided/collective holder snapshots, parent/version ownership, sealed holders, recorded/operative pointers and immutable effect history | Validated tenure/legal-effect policy, retrospective claims and later rights/transfer workflows |
| Phase 2 transaction/outbox and ADR-008/009 | Atomic case/parcel/right/audit/receipt/events/jobs; canonical event names and separate pending external statuses | Actual private proof preparation/Fabric confirmation (Phase 12), ordered certificate issuance/publication (Phase 16), delivery (Phase 18), worker/recovery acceptance |

The Phase 5 [DBI register](../phase-5/traceability-and-handoff.md) remains the complete obligation catalogue. Phase 8 validates scoped development paths for DBI-02/03/04/05/06/07/08/10/15/18, with the explicit synthetic evidence limits above. DBI-01/11/12/13 still require authoritative numbering, geometry, bytes and cryptographic/institutional evidence. DBI-09 later transfer/hold writers, DBI-14 certificate publication, DBI-16/17 proofs, DBI-19/20 offline synchronization, DBI-21 consumer leases and DBI-22 coordinated restore remain open. No closed endpoint is counted as a passed future workflow. No unsupported tenure is silently converted to sole ownership.

## Executed evidence

The registration-specific tests exercise the state graph and immutable snapshots; authority/scope/role denial; canonical-human alias rejection; changed and exact replay; current revocation; correction/suspension invalidation; exact fractions and party parent links; missing/expired/held/failed evidence; inaccurate surveys and self-review; notice timing and objections; terminal paths; fresh MFA and production-key denial; pending legal effect; separate-jurisdiction concurrent overlapping registrations; and rollback after a deliberately late right-UUID collision. Test fixtures supply synthetic metadata only.

The live Keycloak → HTTP API → restricted PostgreSQL workflow passed against `dlrbvp_test_8c19cdfd8c1548d2`. It used six real synthetic MFA sessions, required independent role review, proved revision 2 did not gain registration powers, explicitly assigned revision 3, registered a fractional right, retained history/receipts, and denied a final retry after registry grant revocation. The temporary server stopped cleanly. No Fabric transaction, certificate or notification delivery was claimed.

The full suite passed **133 tests** (25 registration tests and all 108 earlier tests), without skips, in 128.82 seconds. The general retained test database was `dlrbvp_test_8cf7fbba7210406e`; the suite provisions another isolated registration database for complete common-frame comparisons. Timing is an observation, not an SLA. Ruff passed across the API and development helpers; pip reported no broken requirements. The known Starlette HTTPX TestClient deprecation remains visible; no dependency was changed to hide it.

The preserved normal development database upgraded from 0008 through `0011_registration_proof_read` without seeding legal policy, people, user grants or trusted evidence. Real HTTP smoke returned 200 for liveness/readiness/OpenAPI and 401 for anonymous identity/admin/parcel/map/application routes. The temporary API stopped cleanly.

Database stop/resume and repeated upgrade preserved database identity, context keys and all protected credential files. Keycloak stop/resume preserved realm/client IDs, signing keys, user count and protected files. PostgreSQL and Keycloak remain running for development; temporary test/smoke APIs are stopped. Retained test databases and synthetic IAM accounts remain available for diagnosis. Coordinated backup restoration remains an open gate.

Ruff and formatting checks passed, Git reports no diff whitespace errors, 97 local baseline/package links resolve, and frozen Phase 3/7/8 catalogue/migration hashes match their recorded inputs. No applied migration was normalized or rewritten during documentation cleanup.

0009 was preserved once applied to retained tests. Test-discovered corrections use 0010 (qualified task action column) and 0011 (internal proof-schema visibility only). An overlong draft revision identifier failed transactionally before 0011 applied and was shortened. The original migrations, dictionaries and evidence records remain historical baselines. No secrets are staged or committed.

## Open release gates

All carried-forward discovery decisions and legal questions remain explicit. Real registration authority, applicant representation, tenure/consent models, public notice rules, cadastral CRS/control, accuracy, legal numbering and rights-effect dates are LEGAL VALIDATION REQUIRED. Synthetic bounds in tests are engineering fixtures, not Sierra Leone policy or service targets.

Provider authentication/custody and actual immutable object bytes, cryptographic survey signatures/key lifecycle, licensing/qualification, genuine external clearance evidence, incident and adverse-state coordination, privacy/disclosure review, production credentials/TLS, dependency provenance, load/failure tests, operational monitoring and coordinated restore remain required before pilot/production acceptance. Preserve all Fabric P4-R01–P4-R08 and institutional gates. No future writer may bypass the principal/parcel/case/cadastral protocols with table ownership or permissive runtime policies.

## Exact Phase 9 handoff

After explicit user authorization, implement the Surveyor Mobile Application in mandatory React Native/TypeScript: authentication, assigned surveys, GPS/source observations, maps, boundary capture, photos, notes, offline storage and synchronization. Validate current native dependencies and encrypted storage compatibility before installing them. Follow the [offline architecture](../phase-2/offline-mobile-architecture.md) and preserve original unsynchronized observations/files.

Introduce narrowly reviewed survey/device/evidence ingestion and synchronization entry points. Bind device key, exact assignment/base version, manifest, signature, operation ID and current authorization. Reauthorize on synchronization; retain exact accepted/rejected/conflict receipts and allocate ordered deltas under the survey root lock. Quarantine and verify bytes before accepting referenced evidence. Route material boundary/assignment/authority conflicts to humans; never overwrite unsynchronized work or accept a phone-accuracy default.

Registration's assigned survey root and version-bound review are the integration point. New intake/provider writers must lock principals, parcel and case/survey roots consistently, and final accepted changes must take the global cadastral mutex. Validate offline crash/retry/revocation, signature/device custody, evidence loss, conflict resolution and revocation races before opening those paths. Keep government/citizen client, Fabric, certificates and notifications within their sequenced phases.
