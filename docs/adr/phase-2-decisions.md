# Phase 2 architecture decision records

Version 1.0, 2026-09-23. Parent: [architecture package](../phase-2/README.md). Authority: [master specification](../../Master_prompt.md), [Phase 1 requirements](../phase-1/software-requirements-specification.md) and the user's authorization to complete Phase 2.

These twelve records are **selected for the architecture design baseline**. They are not institutional approval, legal validation, procurement approval or evidence of working software. Conditions below remain open. A later decision must name the superseded ADR, preserve its history and assess affected contracts, data and operations before changing implementation.

## ADR-001 — Modular monolith and repository boundaries

**Context.** Pilot workflows share rights, restrictions, evidence and authorization invariants. Premature distributed ownership would make consistency and support harder. React Native, PostGIS and the master stack remain mandatory.

**Decision.** Use a FastAPI modular monolith with separate API and worker entry points, Next.js/React/TypeScript web, React Native/TypeScript mobile, PostgreSQL/PostGIS and a narrow TypeScript Fabric adapter. Follow CMP-01–CMP-12 module ownership. Use the Phase 0 proposed monorepo boundaries for web, mobile, backend, Fabric, infrastructure and shared contracts; Phase 2 creates no directories for executable applications. Share generated contract types rather than Python domain internals or server authorization decisions with clients.

**Alternatives.** Microservices were rejected for the initial pilot because cross-service transactions and operations add cost without demonstrated independent scaling needs. A web-only/PWA field application does not replace mandatory React Native.

**Consequences.** Domain modules share a release/database while retaining explicit interfaces. API and worker capacity can scale separately. Extraction requires an evidenced load/ownership boundary and a new ADR; it cannot break a current atomic registry command.

**Validation and migration.** Review module dependency rules and contract ownership in Phase 5; validate version support before installation. No current code migration exists. Later service extraction must address outbox ownership, historical reads, authorization and recovery. Views: [containers](../phase-2/container-architecture.md), [components](../phase-2/component-architecture.md).

## ADR-002 — Operational transactions and durable asynchronous work

**Context.** Database writes, object storage, signatures, provider delivery and Fabric cannot form the promised single local transaction. Losing intent after a successful transfer is unacceptable.

**Decision.** Commit affected rights/current pointers, history, immediate certificate non-current state, audit and outbox intents together in PostgreSQL. Run leased, bounded background jobs with durable attempts, dependencies and idempotency. Use the database outbox as the initial queue; no mandatory Kafka or Redis dependency. Reconcile uncertain external outcomes before repeating effects. Preserve the original approval/evidence rather than attributing it to the worker.

**Alternatives.** Fire-and-forget tasks lose work on crashes. Synchronous remote calls under database locks create long failure-sensitive transactions. A distributed transaction across all providers is not a valid assumption. A dedicated broker can later be added behind the outbox when measured needs warrant it.

**Consequences.** Pending, rejected and reconciliation-required states are visible. Operators need queue-age, lease-expiry and permanent-failure alerts. Delivery is at least once; uniqueness/idempotency controls accepted logical effects, not the number of physical attempts.

**Validation and migration.** Exercise crash boundaries, same/changed-payload retries, ledger-success/database-timeout and provider deduplication limits through AC-17/AC-23/AC-30–AC-33/AC-36. Phase 3 models durable identities, leases and results. A later queue change must drain or translate outstanding jobs without losing ordering or original payloads. Views: [components](../phase-2/component-architecture.md), [contracts](../phase-2/contracts-and-data-ownership.md).

## ADR-003 — Fabric Gateway and proof contract boundaries

**Context.** Fabric provides a permissioned proof layer, while legal evidence and decisions remain in the operational system. The Gateway client integration must have supported language/runtime options.

**Decision.** Use a narrow internal Node.js/TypeScript Fabric Gateway adapter with organization-scoped submitting identities. Start with TypeScript chaincode in one coordinated package containing ProofRegistry and CertificateLifecycle boundaries. Require validated commit evidence and matching immutable event content. Use full opaque references and stream sequence/predecessor guards. Go is a retained alternative if support/performance validation requires a change. The official Gateway documentation describes supported Go, Node and Java client APIs. [Fabric Gateway](https://hyperledger-fabric.readthedocs.io/en/latest/gateway.html).

**Alternatives.** Do not presume an equivalent maintained Python Gateway client or put Fabric SDKs in mobile/web clients. An all-purpose land-adjudication contract would duplicate policy, expose private evidence and incorrectly promote ledger state into legal truth.

**Consequences.** One additional internal runtime must be patched and monitored. Adapter capabilities must be narrow and authenticated. A valid endorsement demonstrates deterministic rules and approved submitter access, not that peer operators individually reviewed hidden legal evidence.

**Validation and migration.** In Phase 4 test endorsements, rejected commits, timeout reconciliation, duplicate event effects, dependency ordering and upgrades. Pin supported runtimes only then. Schema/chaincode changes retain historical readers and require governed definitions; no deployed chaincode currently needs migration. View: [blockchain](../phase-2/blockchain-architecture.md).

## ADR-004 — Authentication, current authority and client sessions

**Context.** Account authentication, a role string and verified authority to affect land records are different facts. Offline devices cannot observe immediate remote revocation.

**Decision.** Keycloak supplies OIDC identity/assurance; registry grants, jurisdiction, assignments, party relationships and verified mandates determine access. Use authorization code with PKCE. Keep browser tokens in the Next.js server session boundary and issue an opaque secure HttpOnly cookie with CSRF defenses. Use the mobile system browser/public-client flow and protected native credential storage. Recheck current local authority under the shared principal/grant coordination protocol for sensitive writes; obtain time-bounded IAM assurance outside the transaction.

**Alternatives.** Long-lived role claims alone, browser localStorage bearer tokens, implicit/password grant flows and “national administrator can approve anything” are rejected. Making an IAM network call while holding parcel locks is also rejected.

**Consequences.** Registry-initiated revocation denies locally before identity-provider follow-up. Out-of-band IAM changes have a measured observation bound; no false claim of atomicity with the database. Offline unlock is a separately provisioned, limited capability and never an API bearer credential.

**Validation and migration.** D-02/D-14 and LV-01/LV-06 govern mandate/assurance policy. Test stale tokens, revoked grants, changed assignments, session fixation/CSRF and recovery through AC-01–AC-03/AC-29. Future identity-provider changes require stable account mapping and session/grant revocation, not rewriting legal party identity. View: [security](../phase-2/security-architecture.md).

## ADR-005 — Private immutable object versions with vendor selection open

**Context.** Plans, identity evidence and signed certificates are sensitive, large and versioned. Database metadata must identify exact bytes through outages and recovery.

**Decision.** Use private S3-compatible storage behind CMP-07 with quarantine, scanning, exact SHA-256 fingerprints, immutable object-version linkage, controlled download authorization, encryption and recoverable retention/holds. Object storage and database finalization reconcile separately. Keep product/provider procurement open under D-07/D-17.

**Alternatives.** Public buckets, mutable same-key document replacement and keeping large file bodies as the default relational storage are rejected. Do not adopt the older draft's Community MinIO default without a support review: its upstream repository was archived on 2026-04-25 and states it is no longer maintained. This source observation requires rechecking at procurement, not an assumption that every commercial offering has identical support status. [MinIO repository](https://github.com/minio/minio).

**Consequences.** Procurement must prove versioning, legal-hold/retention behavior, scan integration, encryption/key custody, multipart limits, restore/export and support. Compatibility with an S3 API alone does not establish those capabilities. Long-lived object URLs must not bypass document revocation/disclosure controls.

**Validation and migration.** Exercise corrupt/incomplete uploads, orphan reconciliation, inaccessible keys and consistent object/database restore using AC-30/AC-31/AC-35/AC-36. Future provider migration must compare byte digests, retain original evidence IDs and map version references explicitly. Views: [security](../phase-2/security-architecture.md), [deployment](../phase-2/deployment-architecture.md).

## ADR-006 — Shared parcel locks and conservative cadastral coordination

**Context.** A transfer can race a new restriction, certificate publication can race a transfer, and two new polygons can overlap even when neither row exists at the other's first check.

**Decision.** Every mutation of affected rights, holds, accepted boundaries or certificate state locks the common parent parcel coordination row with SELECT FOR UPDATE. Final accepted-boundary mutations also acquire an exclusive registry-wide transaction-scoped advisory mutex for the pilot, then inspect the complete current spatial candidate set. Use READ COMMITTED and the uniform order: cadastral mutex if needed, sorted stable principal/grant coordination rows, sorted parcel roots, then case/issuance rows. Run conflict queries in a fresh statement after obtaining the mutex. Include all affected parcels and require expected versions.

**Alternatives.** Locking only existing hold/polygon rows misses phantom inserts. Client-side validation, a uniqueness check on polygon hashes and district-only spatial checks cannot enforce the full invariant. A more granular spatial locking scheme or serializable retry protocol may replace the global mutex after evidence and review.

**Consequences.** Final cadastral writes serialize; drafts, field capture and ordinary reads remain concurrent. All writers, including admin/correction/import tools, must use the protocol. Database permissions and constraints supplement it; arbitrary privileged SQL remains an operational trust boundary.

**Validation and migration.** AC-12/AC-17 and CP-10/CP-13/CP-14/CP-20 must test disjoint actors, absent child rows, cross-district overlaps and publication races. Measure wait time against approved load. Replacing the mutex requires adversarial equivalence tests and deployment coordination so old/new writers cannot bypass each other. Views: [components](../phase-2/component-architecture.md), [GIS](../phase-2/gis-architecture.md).

## ADR-007 — Source, accepted and display spatial representations

**Context.** Survey observations, legal cadastral geometry and browser maps have different provenance and accuracy. No authoritative national CRS/control policy was supplied.

**Decision.** Preserve source coordinates, CRS/datum/axes/units, instrument/method, accuracy and observation evidence. Store accepted versioned PostGIS geometry in a validated projected cadastral reference system with transformation provenance. Derive EPSG:4326 exchange/search/display geometry; do not treat browser area estimates as authoritative. Use GiST candidate filtering followed by exact topology classification in a common validated analysis CRS. Never silently repair an approved boundary.

**Alternatives.** A universal EPSG:32629 assumption, assigning a new SRID without transformation, using only ST_Overlaps, and silently adopting buffer/repair output are rejected. Zone selection alone is not survey-authority approval.

**Consequences.** Multiple representations and historical transformation metadata need schema support. Equality, containment, partial overlap and touching require separate policy decisions. Accepted rights can layer on a parcel; geometry alone cannot adjudicate ownership.

**Validation and migration.** D-04/D-05/D-15 and LV-03/LV-04 remain open. Phase 3 requires control-point fixtures, cross-zone/district cases, units/round-trip tolerances and topology expectations through AC-11/AC-12. A CRS change creates explicit derived/accepted versions with reviewed legal implications, never relabels old coordinates. View: [GIS](../phase-2/gis-architecture.md).

## ADR-008 — Certificate issuance and publication

**Context.** Final signed bytes must be committed before fully verified release, but an event cannot require its own future publication as a prerequisite. Transfers and adverse lifecycle actions must immediately prevent stale validity.

**Decision.** Follow the three-stage [issuance contract](../phase-2/contracts-and-data-ownership.md#event-envelope-and-vocabulary): confirm finalized evidence and rights prerequisites; under current guards record the operational issuance plus CertificateIssued outbox intent with release withheld; confirm that lifecycle event and recheck before publication. Publication creates no second issuance event. Preserve separate preparation, issued lifecycle, publication eligibility, legal-effect and proof-confidence fields.

**Alternatives.** Treating a submitted transaction as confirmed, publishing a pending artifact as an issued download, regenerating signed bytes to embed their own hash, or leaving the old certificate valid until its replacement is ready are rejected.

**Consequences.** There are two proof dependencies and two guarded local transitions, with explicit recovery. A transfer invalidates preparation or supersedes an affected issued record even if it has never been published. Terminal revocation/supersession cannot reactivate. Suspension blocks valid results immediately; reinstatement requires new authority and confirmed proof. Public output preserves known adverse status when proof services are unavailable. QR possession is not permission to see private documents or proof that surrounding bytes are authentic.

**Validation and migration.** D-11 and LV-06 are **LEGAL VALIDATION REQUIRED** for the actual issuance/effect/signature policy. AC-18–AC-20/AC-33/AC-36 must test each crash/race boundary, corrupted signed bytes and proof freshness. Later policy changes preserve historical signatures, eligibility decisions and certificate lineage; new bytes mean a new version. Views: [components](../phase-2/component-architecture.md), [blockchain](../phase-2/blockchain-architecture.md).

## ADR-009 — Versioned private commitments and canonical event names

**Context.** Hash verification needs exact reproducible bytes. Unsalted commitments to predictable private data can leak information. Prior drafts also contain conflicting event spellings.

**Decision.** Freeze schema-validated canonical envelope bytes and a unique private 32-byte nonce once per proof. Use the domain-separated v1 SHA-256 encoding in [blockchain architecture](../phase-2/blockchain-architecture.md#commitment-format-and-privacy). Keep raw file hashes, preimages and nonces off-chain. Preserve original signed survey/evidence representations. Use the canonical semantic event table in [contracts](../phase-2/contracts-and-data-ownership.md#event-envelope-and-vocabulary), with explicit CertificateSuperseeded → CertificateSuperseded and EncumbranceDischarged → EncumbranceReleased ingestion aliases.

**Alternatives.** Arbitrary JSON serialization, hashing mutable SQL rendering, truncated identifiers, publishing private file fingerprints indiscriminately, and silent event renaming are rejected. Nonces reduce guessability but do not establish legal anonymization.

**Consequences.** Proof verification requires authorized access to preserved evidence and nonce/key custody. Proof schema, event semantics, algorithms and canonicalization versions must be stored independently of software release versions. Ledger-visible metadata still needs privacy approval.

**Validation and migration.** Cross-language fixtures must reproduce exact commitments and detect single-byte changes, wrong nonce/domain and changed semantic versions. AC-10/AC-31–AC-33 apply. No current runtime migration exists; future legacy ingestion records the source alias and mapping version without rewriting signed or ledger history. A new algorithm/profile coexists with historical readers.

## ADR-010 — React Native development builds and explicit offline synchronization

**Context.** Surveyors need real offline evidence survival, encrypted files, signatures, permitted map packs and resumable synchronization on actual field devices.

**Decision.** Select Expo development builds/prebuild as the initial React Native build approach, SQLCipher-backed SQLite for local structured data, separately encrypted attachments and native protected keys. Use an explicit durable operation queue, immutable evidence manifests, scoped provisioning/cursors, resumable uploads and per-operation receipts. Retain bare React Native as the documented fallback if required native capabilities cannot be supported reliably. SQLCipher requires native configuration and is not supported in Expo Go. [Expo SQLite](https://docs.expo.dev/versions/latest/sdk/sqlite/).

**Alternatives.** Expo Go, a PWA substitute, unverified assumptions that any local database is encrypted, and automatic last-write-wins synchronization for legal boundaries are rejected. WatermelonDB remains a possible future library, not a requirement or a proven SQLCipher integration.

**Consequences.** Native rebuilds and device testing are necessary. Offline grant expiry/logout/revocation locks protected data while preserving unsynchronized evidence for authorized recovery. Database encryption alone does not encrypt attachments. OS background scheduling is best effort; visible foreground resume is required. No local system guarantees recovery after total unsynchronized device loss.

**Validation and migration.** D-14/T-10 must approve devices, keys, signature policy and offline authorization duration. Phase 9 tests restart, interrupted uploads, expiry, user separation, storage exhaustion, map licensing, upgrade and conflict paths under AC-07–AC-10/AC-29. A library/build change must preserve old encrypted records, files, operation IDs and recovery paths. View: [offline mobile](../phase-2/offline-mobile-architecture.md).

## ADR-011 — Separated environments and recoverable operations

**Context.** A successful demo is not a supportable district pilot. Database-only backup cannot recover document versions, trust material and ledger reconciliation state.

**Decision.** Separate local, development/test, staging and production-pilot identities, data and secrets. Use containerized deployments and a supported managed Kubernetes platform as a conditional pilot operating candidate, with private stateful networks and independently recoverable storage. Keep sizing/provider choice contingent on D-06–D-08. Use OpenTelemetry instrumentation, Prometheus/Grafana metrics and a private centralized log backend; confirm Loki suitability during operations implementation. Back up a consistent recoverable set covering PostgreSQL, object versions, keys/trust, policy and event/proof checkpoints.

**Alternatives.** Production on the illustrative developer Compose topology, one shared credential set, untested snapshots and “restore the DB then trust old VALID caches” are rejected. A supported simpler orchestrator may be selected through a revised ADR if it meets measured recovery/security/support needs.

**Consequences.** Recovery must reconcile ledger-ahead-of-database cases and current revocation/publication state before reopening sensitive operations. Redundant services/orderers do not by themselves satisfy an SLA or independent governance. T-07/T-08 remain proposals.

**Validation and migration.** AC-26/AC-34–AC-36 require measured availability/load, alert/runbook exercises and restore into an isolated environment with missing/corrupt components. Phase 22 consolidates deployment automation; basic CI/security start with implementation. Later infrastructure migrations require restore rehearsal, object/key continuity and a rollback/cutover plan. View: [deployment](../phase-2/deployment-architecture.md).

## ADR-012 — Governed trust, privacy and conditional legal workflows

**Context.** The repository contains no verified institutional sign-off for mandates, certificate effects, public disclosures, retention, hosting or Fabric membership. Architecture must expose those dependencies.

**Decision.** Treat RegistryOrg/PilotDistrictOrg as symbolic roles until named mandates are validated. Propose one minimized proof channel, both-organization endorsement, separately controlled MSP/CA/key custody and no initial private-data collection. Keep full personal/evidence data off-chain. Enable only validated case/tenure policies, public allowlists and integrations. Preserve eight legal validation items and all eighteen discovery decisions in the handoff; no engineering ADR closes them by assertion.

**Alternatives.** A single operator masquerading as independent institutions, placing sensitive content on-chain because the network is permissioned, implied legal approval from an IAM role, and permissive defaults to unblock a pilot are rejected.

**Consequences.** Some live capabilities remain disabled until evidence arrives. Minimum restriction/dispute holds still protect transfers before broader later modules. The MVP remains a controlled district/community pilot; cryptocurrency, speculative NFTs, autonomous legal decisions, national rollout and unvalidated live integrations remain outside its boundary.

**Validation and migration.** Named accountable owners must approve applicable LV-01–LV-08/D-01–D-18 decisions and document sources/effective dates. Governance changes require key/channel/policy transition and historical verification plans; retention actions cannot silently destroy proof dependencies or override legal holds. Views: [context](../phase-2/context-architecture.md), [security](../phase-2/security-architecture.md), [handoff](../phase-2/traceability-and-handoff.md).
