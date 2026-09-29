# Phase 6 validation and Phase 7 handoff

Subsequent status, 2026-09-27: Phase 7 was authorized and completed for synthetic parcel preparation/preliminary GIS. See the [Phase 7 validation and current handoff](../phase-7/traceability-and-handoff.md). The dated Phase 6 findings and then-current authorization statements below are preserved as history.

2026-09-26. Identity and Access is complete for isolated synthetic development. This record supersedes the earlier Phase 5 pending-IAM status for the checks listed here, while preserving its historical results. Production, legal/institutional and later feature acceptance remain separate. Phase 7 has not been authorized or started.

## Master deliverables

| Phase 6 item | Delivered implementation | Executed evidence |
| --- | --- | --- |
| Keycloak | Digest-pinned 26.7.4, separate PostgreSQL database, protected secrets, retired temporary bootstrap, preserving configuration | Live realm/client checks; temporary bootstrap credential rejected; restart preservation |
| Roles | Nine sealed revision-1 registry templates and coarse IAM category labels | Migration/template and live role configuration checks; labels confer no grants |
| Permissions | Current explicit grant versions, exact jurisdiction/administration policy, restricted API/function roles | Forged contexts, scope escalation, current revocation and local-user tests |
| Login | Actual Keycloak forms, authorization code/S256, state/issuer/ID-token nonce validation | Real public mobile and confidential web flows, wrong OTP/code replay/PKCE rejection |
| MFA architecture | Mandatory synthetic password+TOTP, server-derived AMR, fresh sensitive-command assurance; recovery and stronger-factor gates documented | Actual enrollment followed by fresh OTP authentication; stale/missing assurance and canonical-alias rejection |
| Access tokens | Signature/issuer/audience/type/time/client validation plus uncached live session introspection | Crypto tests, actual signed claims, revoked sessions, malformed/unavailable introspection |
| Refresh tokens | Keycloak rotation with zero permitted reuse; bounded sessions and logout | Real refresh rotation, old refresh rejection and post-logout inactive access token for both clients |
| User provisioning | Canonical Person mapping with independent proposal/review/approval, local disable and leased remote logout | Real HTTP/Keycloak/PostgreSQL workflow; reviewed proposal access, canonical separation and outage/lease tests |
| Government-officer permissions | Scoped role expansion, current policy/mandate checks and immutable grant/revoke history | Live scoped surveyor grant/revoke; jurisdiction/administration escalation denial, concurrency, idempotency and privilege tests |

## Observed development results

- **80 tests passed**, no database tests skipped, in 27.36 seconds against fresh retained database `dlrbvp_test_28c32f2ef0554f53`: 29 foundation database tests, 19 identity administration database tests, 16 token tests, six introspection tests, seven API/configuration tests and three bootstrap tests. Timing is an observation, not an SLA. The existing Starlette HTTPX TestClient deprecation warning remains visible; no unnecessary dependency was added to suppress it.
- Real protocol validation passed for `sl-dlrbvp-mobile` and `sl-dlrbvp-web`: OTP enrollment and subsequent password/OTP authentication, wrong OTP rejection, exact callback/state/issuer, signed ID-token nonce, API audience/session claims, authorization-code replay denial, wrong PKCE verifier, refresh rotation/reuse denial, disabled password grant and logout/introspection revocation.
- Eight additional live authorization-request rejection checks passed: untrusted callback, implicit response type, plain PKCE and missing PKCE for both clients. No remote callback was followed.
- Real Uvicorn HTTP integration passed against retained database `dlrbvp_test_29dbe03680374306`: initially unmapped account denied, distinct humans review/provision it, no implicit grant, exact scoped surveyor permissions, append-only revocation, immediate local 403 on disable, dedicated worker performs actual Keycloak logout, old access token then receives 401, reactivation still denies the old session, fresh login succeeds. The test server stopped cleanly.
- Concurrent commands against the same target version allow exactly one effect; old worker leases cannot acknowledge a newer lease; a revocation outage preserves local denial and retry state. Production context keys cannot use the synthetic administration mutation boundary.
- Normal development database upgraded to `0006_identity_review` through the reviewed migrator role; no normal development user/mandate/grant fixture was inserted. Earlier applied revisions/assets were preserved. The additive SQL/catalogue/dictionary record their hashes and migration impact.
- IAM stop/resume preserved realm/client IDs, public signing keys, user count and all private runtime files. Actual flow, PKCE, callback, service-role and token mapper checks pass after restart; the temporary bootstrap credential is disabled. This is not a backup restore test.
- Real API smoke returned 200 for liveness, database/schema/runtime-role readiness and development OpenAPI; unauthenticated protected identity/health routes returned 401. Smoke server shut down cleanly. `ruff check` and `pip check` pass.
- Runtime credentials, OTP secrets, tokens and fixture reports remain private/ignored. Ad hoc probe files found at the start were preserved and explicitly ignored. No commit/staging/reset operation was performed. Existing unrelated staged/working-tree history is retained.

The database and Keycloak were already running when completion work resumed; they remain running after preservation checks. Temporary acceptance servers stopped. Fabric was inspected only for container status; its existing containers, credentials, volumes and ledgers were not changed by this work.

## DBI and acceptance limits

DBI-04/05 are validated for the development identity boundary: current scoped authority, fresh issuer assurance, sorted principal locks and independent canonical humans. They remain open for real identity/mandate validation and later domain commands. DBI-03/18 are exercised for immutable access proposals/decisions/grant history and retained replay semantics; this does not accept every future legal mutation. DBI-21 is exercised for this logout worker's lease generation/outage behavior, not all external adapters.

All other DBI-01–DBI-22 obligations remain as recorded in the [Phase 5 register](../phase-5/traceability-and-handoff.md), including domain guards, evidence verification, legal history, proof confirmation and restore. Forced RLS and denied writes are not passing parcel, rights, certificate or survey acceptance. Phase 4 P4-R01–P4-R08, chaincode/adapter and institutional membership gates retain their recorded disposition.

The following are explicit pending gates, not missing claims of implemented production behavior:

| Gate | Requirement before the corresponding deployment/use |
| --- | --- |
| P6-G01 Institutional identity/authority | Verified canonical identity, real mandate/evidence bytes and approved scoped policy; D-01–D-18 and LV-01–LV-08 retained; **LEGAL VALIDATION REQUIRED** |
| P6-G02 Government MFA/recovery | Approved phishing-resistant factor standard, independent recovery procedure/custody, factor-change incident handling; no silent reset or emergency legal override |
| P6-G03 Product clients | Next.js BFF cookie/CSRF/refresh serialization in Phase 11; React Native system-browser, secure storage, callback ownership and offline logout/sync handling in Phase 9 |
| P6-G04 Production identity operations | TLS, proxy/cookie deployment tests, fine-grained service custody/rotation, audit export/retention, external-admin incident reconciliation, measured T-05 revocation and IAM outage/load/HA testing |
| P6-G05 Recovery/supply chain | Encrypted coordinated registry/IAM backup restore, deny/cutoff reconciliation, key recovery, dependency/container vulnerability/provenance acceptance and independent security assessment |
| P6-G06 Broader authorization | Party/case/institution assignment workflows, real government delegation policy and all later domain transaction/row/export guards; existing templates alone enable no legal operation |

The development-only mutation guard cannot be removed by changing an environment flag. Its removal requires a reviewed forward migration after the relevant acceptance gates. No unvalidated numerical timeout constitutes approved legal policy or a service commitment.

## Exact Phase 7 handoff

After explicit authorization, implement Parcel and GIS using the existing PostGIS model: parcel CRUD through guarded commands, geometry models, polygon creation, area calculation, intersection checks, overlap detection, map APIs and parcel searches. Preserve canonical parcel identifiers, recording/operative rights pointers, accepted-survey history and all Phase 3 parent/version FKs.

Opening parcel/spatial writes requires applicable DBI guards and tests: current scoped authority/independent human approval where required, shared principal/parcel/global cadastral locking, immutable geometry versions, complete fresh overlap candidate snapshots, consistent CRS/units, idempotency and atomic audit/outbox. Authoritative cadastral CRS, accuracy and legal topology remain validation gates; do not infer them from synthetic coordinate examples. Keep public output allowlisted, sensitive evidence private, offline surveys durable, and legal title/certificate/Fabric proof workflows in their authorized phases.
