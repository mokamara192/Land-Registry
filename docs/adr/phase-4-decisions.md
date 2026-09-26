# Phase 4 network decisions

Version 1.0, 2026-09-23. Parent: [Phase 4](../phase-4/README.md). ADR-001–ADR-015 and the master remain unchanged. These decisions authorize no production participants, legal rules or later phase implementation.

## ADR-016 — Explicit development topology and governed pilot candidate

**Context.** A local network must exercise the two-endorsing-organization architecture without presenting one operator as independent institutions.

**Decision.** Use RegistryMSP and PilotDistrictMSP, a separate OrdererMSP, one Raft development orderer, one LevelDB peer per application organization, and one `registry-proof` application channel without a system channel. Pin Fabric 2.5.16 and CA 1.5.22 for Linux amd64. The candidate pilot has three Raft consenters in separate failure domains and redundant peers per organization. D-12 retains real membership and custody decisions.

**Alternatives.** Fabric 3 is not adopted merely to use a newer major; Solo/Kafka/system-channel bootstrap and a CouchDB dependency without query need are excluded. A third technical MSP does not imply a third land-approval institution.

**Consequences.** Development has no host/orderer fault tolerance. Both endorsing organizations remain necessary for writes; pilot Raft redundancy cannot compensate for loss of one required endorser. Resource/cost and support ownership need measurement and funding.

**Validation / migration impact.** Inspect generated channel policies and exercise TLS, joins, both endorsements and restart/recovery. The [runtime record](../phase-4/traceability-and-handoff.md) distinguishes observed development checks from remaining gates. Synthetic CA state, enrolled identities and genesis now exist and must be preserved. Promotion requires a new independently administered environment and approved trust configuration, never copying synthetic private keys or treating development blocks as official history.

## ADR-017 — Explicit administrative trust and preservation-first bootstrap

**Context.** Development needs repeatable CA enrollment without committing passwords or silently replacing keys beside an existing ledger.

**Decision.** Provide complete Python/Docker helpers, per-organization TLS CAs and a fourth issuer for orderer administrative TLS. Generate secrets into ignored files; keep peer/orderer mounts narrow. Verify the Fabric tools archive against its reviewed release SHA-256 and extract only allowlisted regular files. Preserve configuration/material fingerprints and reject uncertain partial enrollment or changed credentials; offer stop without destructive reset.

**Alternatives.** Committed sample passwords, public CA/admin ports, disabled TLS verification, mounting the Docker socket into peers, a shared ordinary-client admin TLS root and automatic volume/key cleanup are rejected. A general production CA or infrastructure orchestrator would exceed the development scope.

**Consequences.** The local tools operator still controls every development CA; pilot independent custody and protected key services remain necessary. Docker image tags/base packages are not complete supply-chain locks. Interrupted enrollment may require manual evidence-based recovery rather than automatic retries.

**Validation / migration impact.** Offline preservation/checksum tests and synthetic enrollment/CA TLS checks pass. Host isolation, CRL propagation, TLS rotation, image provenance and backups remain acceptance obligations. Pilot CA hierarchies and independent organizational custody are newly provisioned, not cloned from `.runtime`. Legitimate rotation needs a reviewed manifest/configuration update and historical verification retention. The handoff records the TLS-output and issuer-trust bootstrap corrections; existing keys were retained.

**Development access amendment, 2026-09-23.** Docker 29.8 retained the requested host-port settings but published no ports for nodes attached only to the internal network. Retain that internal network for CA traffic and administration, and add an ordinary bridge named `access` only to peers and the orderer so their explicit loopback port mappings work. CAs and tools remain solely on the internal network. This development bridge also permits node outbound traffic; it is not a pilot egress-control policy. The alternative of removing host access would break the documented development endpoints. Migration updates only Compose topology and the protected configuration fingerprint, with a preserved prior state record; stop/recreate containers against their existing keys, original genesis and named volumes. No channel configuration, ledger history or database schema changes.

## ADR-018 — Closed ledger projection and exact integer wire encoding

**Context.** The commitment design needs concrete allowlisted fields and cross-language encoding without introducing unsafe JavaScript number conversion or private evidence leakage.

**Decision.** Supply the `proof-schema-v1` public JSON Schema, full opaque references and string-encoded positive int64 stream sequences. Preserve ADR-009's exact private nonce/domain/UTF-8 bytes, canonical event names and legacy-ingestion mappings. Keep one coordinated TypeScript ProofRegistry/CertificateLifecycle package with external service deployment as the intended execution model; install no business chaincode during bootstrap.

**Alternatives.** Numeric bigint JSON fields, open extension properties, raw document hashes in place of commitments, on-chain private preimages, recursive DocumentHashAnchored events and silently renaming historical events are rejected.

**Consequences.** Contract/adapter validation must enforce numeric bounds, duplicate-key rejection, event/type combinations, deterministic ordering, stream binding and lifecycle dependencies beyond structural JSON Schema. Independent byte fixtures do not prove canonicalizer conformance or live chaincode safety.

**Validation / migration impact.** Python/Node vectors and the acyclic certificate graph are executable checks. There is no SQL change: Phase 3 bigint and private evidence fields remain intact. Future typed adapter DTOs serialize bigint as decimal strings. The reviewed v1 wire proposal has no deployed data; incompatible later changes require a new schema version and preserved historical readers/bytes.

## ADR-019 — Separate deliverable completion from network and business acceptance

**Context.** The master requests network architecture and development Docker configuration, while ADR-003/ADR-008 also require transaction, timeout, upgrade and certificate-race evidence. At initial delivery the Docker engine was unavailable. Subsequent development-network execution can establish bootstrap/security results, while the unimplemented business package still cannot supply transaction evidence.

**Decision.** Deliver the design, configurations, bootstrap implementation, public contract and offline tests now. Keep explicit Phase 4 runtime gates for Fabric bootstrap/security/recovery, and preserve the cross-phase contract tests required before Phase 12 integration acceptance. Do not mark those tests passed or silently waive the earlier requirements. Phase 5 starts only on subsequent user authorization.

**Alternatives.** Treating Compose parsing as a live channel pass, graph ordering as a transaction-race test, or mocked submissions as validated ledger confirmations is rejected.

**Consequences.** The package is reviewable and has a concrete run path, but runtime and institutional acceptance are incomplete. Later integration must consume the retained gates, exact fixtures and original acceptance identities.

**Validation / migration impact.** The [handoff register](../phase-4/traceability-and-handoff.md) records evidence and remaining work. No baseline requirement, schema or legal rule is removed. New runtime evidence updates status and recorded results, not the original acceptance semantics.
