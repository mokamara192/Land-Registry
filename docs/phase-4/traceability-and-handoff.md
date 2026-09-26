# Phase 4 traceability, validation and Phase 5 handoff

Version 1.1, 2026-09-23. [Index](README.md). Phase 4 is authorized. Its ten requested artifacts and synthetic development bootstrap/security validation are delivered. Remaining recovery, business integration, supply-chain and institutional gates stay open. Phase 5 is not authorized or started.

Subsequent status, 2026-09-24: the user authorized Phase 5. Its implementation, executed foundation evidence and carried-forward DBI obligations are recorded in [the Phase 5 handoff](../phase-5/traceability-and-handoff.md). The Phase 4 closeout and remaining gates below are preserved as historical evidence.

## Required deliverables and checks

| Master Phase 4 item | Delivered artifact | Acceptance evidence |
| --- | --- | --- |
| Network topology | Development/pilot topology and Mermaid view | Configuration review; pilot failure domains/funding remain open |
| Organization design | Three symbolic MSPs, two legal-workflow endorsing roles, separate admin TLS issuer | Explicit custody and D-12 gate; no claimed institutional participation |
| CA configuration | TLS template, generated secret/config and registration/enrollment helpers | Actual synthetic enrollment and CA TLS checks pass; rotation remains pending |
| Peer structure | Two peers, Gateway endpoints, LevelDB and persistent volumes | Both peers joined at height 1; TLS, loopback access and preservation checks pass |
| Ordering service | Raft, no system channel, unpublished mutual-TLS admin endpoint | Active consenter at height 1; wrong administrative issuer rejected; quorum/restore exercises pending |
| Channel strategy | `registry-proof` profile, capability/MSP/ACL policies | configtxgen, decoded policy/trust inspection, live joins and original genesis-content checks pass |
| Private data strategy | Closed proposed proof schema, off-chain evidence, no PDC | Allowlist checks; institutional metadata/privacy review pending |
| Endorsement policies | Explicit two-organization AND and separate configuration/lifecycle approvals | Static policy checks; actual chaincode/lifecycle enforcement pending |
| Chaincode architecture | ProofRegistry, CertificateLifecycle, immutable stream/dependency/replay rules | Frozen-byte interoperability and DAG fixture; business runtime unimplemented |
| Development Docker configuration | Compose, pinned releases, checksum-verifying tools image and complete bootstrap/runbook | Build/pull, versions, enrollment, channel validation, loopback TLS and safe stop/resume pass |

Primary artifacts: [network/governance](network-and-governance.md), [identity/operations](identity-and-operations.md), [chaincode contracts](chaincode-architecture.md), [runbook](development-runbook.md), [ADR-016–ADR-019](../adr/phase-4-decisions.md).

## Requirement and architecture routes

| Requirements / acceptance | Phase 4 responsibility | Remaining implementation/evidence |
| --- | --- | --- |
| REQ-1.17.1–REQ-1.17.3; AC-32/AC-33; NF-14 | Event vocabulary, stream order, commitment, endorsement, attempts and confirmations | Durable outbox/adapter/chaincode; real valid/invalid commits, duplicates and reconciliation |
| REQ-1.16.3/REQ-1.16.4; AC-30/AC-31 | Bind exact private file evidence through the preserved nonce/preimage commitment | Storage/scan/signature authorization and full canonicalizer/domain schema tests |
| REQ-1.07.1–REQ-1.07.5; REQ-1.10.1/REQ-1.10.2; AC-18–AC-20/AC-36 | Acyclic evidence → issuance → proof → guarded release; terminal/adverse lifecycle rules | Transaction, transfer, revocation, delayed-worker and public-projection tests |
| REQ-1.06.3/REQ-1.06.4; AC-16/AC-17 | OwnershipTransferred dependency and immediate certificate invalidation/supersession | Current human authority, restriction/rights locks and complete transfer workflow |
| REQ-1.12.2/REQ-1.12.5/REQ-1.12.6; AC-24–AC-26; NF-03/NF-04/NF-08/NF-10 | MSP/admin separation, private access, recovery and observable pending states | Measured operations, incident/restore exercises, lawful retention and independent custody |
| IF-03/IF-05/IF-08/IF-11; ADR-003/ADR-008/ADR-009; DBI-14–DBI-18/DBI-21/DBI-22 | Preserve operational ownership, exact proof bytes, publication guards and checkpoints | Database enforcement, adapter/signing services and cross-system recovery under their authorized phases |

All 84 requirements and their M/C/S classification remain in the unchanged [Phase 1 register](../phase-1/traceability-and-release-gates.md) and [Phase 3 coverage](../phase-3/traceability-and-handoff.md). This table maps the network subset; it does not claim implementation of all requirements. Optional encumbrance/dispute proof names do not authorize those later modules.

## Runtime and institutional gates

| Gate | Required evidence | Status / owner |
| --- | --- | --- |
| P4-R01 | Build/pull reviewed images, pin resolved digests, verify tool versions and provenance | PARTIAL: built/pulled, binary versions and resolved digests recorded; immutable deployment locks, scan/provenance and reproducible-build acceptance remain pending; Fabric/security |
| P4-R02 | Actual CA enrollment, expected attributes/NodeOUs, no leaked secrets, TLS hostname validation and rejected wrong admin issuer | PASS for stated synthetic development checks; institutional custody/host isolation remain separate gates; Fabric/security |
| P4-R03 | configtxgen acceptance; inspect decoded genesis MSPs, capabilities, ACLs and mod_policy hierarchy; join orderer and both peers; matching genesis | PASS: active orderer and both peers at height 1, original header/transaction bytes match; Fabric |
| P4-R04 | Stop/resume without identity replacement; peer catch-up; verified backup restore; expiry/CRL/rotation behavior | PARTIAL: container recreation and normal stop/resume preserve credentials, original genesis and height 1; traffic catch-up, restore, expiry/CRL/rotation remain pending; Fabric/operations |
| P4-R05 | Both endorsements required, unauthorized client rejected, changed-content replay rejected, identical replay has one accepted effect, ordered dependencies and invalid MVCC commit handling | PENDING; contract/adapter team, retained from ADR-003; requires business chaincode |
| P4-R06 | Timeout reconciliation, attempt/confirmation separation, stale/contradictory receipts and restore mismatch | PENDING; backend/Fabric, retained through Phase 12 acceptance |
| P4-R07 | Every ADR-008 crash/race boundary, including transfer before/after issuance, adverse status during outage, delayed receipts and reinstatement | PENDING; registry/backend/Fabric; graph fixture is not a substitute |
| P4-R08 | Independent lifecycle approvals, controlled upgrade/rollback, historical readers, no policy weakening during outage | PENDING; participating organizations/security |
| P4-I01 | Real membership, institutional independence, endorsement/config governance and custody | OPEN D-12; sponsor/registry/Fabric/security |
| P4-I02 | Metadata/disclosure/retention, signature and legal-effect rules | OPEN D-09/D-10/D-11 and LV-06/LV-07: **LEGAL VALIDATION REQUIRED** |
| P4-I03 | Hosting, measured workload, funded availability/recovery and support ownership | OPEN D-06/D-07/D-08/D-18; sponsor/ICT/operations |

Other D-01–D-18 and LV-01–LV-08 remain open under the [discovery register](../phase-1/discovery-decisions.md). Synthetic local configuration does not close D-12's production configuration gate. No authoritative CRS, new legal mandate, official numbering, notice period, retention duration, public field disclosure or T-01–T-10 service target is approved.

## Validation record

Runtime correction: the first CA startup exposed that explicitly configuring an empty TLS certificate output path overrides Fabric CA's default. The template now specifies `tls-cert.pem`. Before any enrollment or channel creation, repair is limited to that output path in generated CA configurations and the corresponding configuration fingerprint, with protected backups. Existing CA roots, keys, databases and enrollment secrets are retained; no PostgreSQL/schema migration or legal-history change is involved.

The resumed readiness check also exposed a trust-path error: the generated TLS leaf is signed by the preserved `ca-cert.pem` issuer. OpenSSL verified that chain and the `ca.registry` hostname. Readiness and enrollment now use the issuer as their trust anchor; certificate and hostname verification remain enabled. This helper correction replaces no credential, ledger or channel configuration. Cached tools are reused only after manifest and binary-version checks; an explicit rebuild selects Docker's default builder.

Direct peer fetch exposed Fabric's addition of a `VALID` transaction filter to genesis metadata. Comparing whole-file SHA-256 values alone incorrectly rejected a valid joined peer. Verification now compares the original serialized header and transaction data exactly and accepts only that specific metadata addition; changed content, signatures, invalid validation codes and malformed blocks fail regression tests. The preserved bootstrap file is never rewritten. This changes diagnostic comparison only, not proof commitment/canonicalization rules or ledger history.

The ADR-017 development access amendment adds a separate bridge only to peers/orderer because Docker did not publish their requested loopback ports from an internal-only network. The prior configuration fingerprint was backed up before updating it. Material verification passed before and after the amendment; node containers were recreated against their existing volumes and identities. TLS connections through `127.0.0.1:7051`, `:9051` and `:7050` matched the preserved node certificates. CAs remain solely on the internal network; administrative ports remain unpublished and require their dedicated client TLS trust. The node access bridge permits outbound traffic and is not a pilot egress policy.

Offline checks passed on 2026-09-23: 26 Python unittest cases, three Node commitment vectors and changed nonce/domain/byte/version cases, and Docker Compose configuration parsing. The tests cover closed-schema/privacy boundaries, explicit policies, local exposure, preservation of existing material, partial-enrollment refusal, tools-image reuse/version checks, archive checksum/symlink rejection, precise genesis comparisons and the acyclic issuance fixture. They do not contact a network or execute Fabric. Markdown fence/local-reference and Python/JSON syntax checks also pass. Mermaid diagrams were reviewed as text, not rendered.

SHA-256 comparison confirms all 44 governing/historical files remain unchanged: the master, Phase 0–3 packages, previous ADRs and prior `.kiro` files. The Phase 3 catalogue, SQL and dictionary were not modified. New work is confined to `blockchain`, the Phase 4 package/ADR and root README/AGENTS updates.

The first Python run was blocked by Windows sandbox access to its temporary directory; the same suite passed when rerun with the required temporary-directory access. No application dependency was installed for these checks. Docker's Linux engine was initially unavailable and was subsequently started. The observed engine is Linux x86_64, Docker server 29.8.0; running node binaries and tools report Fabric 2.5.16, and the CA client reports 1.5.22. All four synthetic CAs enrolled their intended identities. Live TLS checks accept correct CA/node hostnames and reject wrong hostnames. The nine live audit groups pass, including decoded membership/trust/policies, modification authorities, NodeOUs/submitting attributes, rejection of ordinary node TLS credentials at the admin API and rejection of OrdererMSP at the application peer-query ACL. The generated audit record is retained under ignored `.runtime/artifacts/runtime-audit.json` (audit observed at 23:18:05 UTC).

Both peers and the active orderer reached height 1 on `registry-proof`. Direct peer fetches contain the original genesis header/transaction bytes. Installed package and committed definition queries return empty inventories on both peers; no business endorsement/replay/lifecycle behavior is implied. A subsequent normal `stop`/`up` reused complete enrollment material and the original channel, with identical heights and fingerprints. Finally `stop` succeeded for all seven services; the network is stopped, with CA stores, keys, genesis and all three ledger volumes retained.

| Recorded artifact | SHA-256 / resolved repository digest |
| --- | --- |
| Preserved bootstrap genesis file | `b5b4d127ac536595451372f7c17a916d8ee407b95737fbaf1d09fb4c2e0e72db` |
| Genesis file fetched from either peer, including VALID metadata | `0d10330a99204ca67eebac2a77469392eb24def10e89325f80ec1810dbd166f5` |
| `hyperledger/fabric-ca:1.5.22` | `sha256:a70b6ba64a08b4d856802fe1fa66af9f2e03a26a63ceaff0de7c852ca7178b72` |
| `hyperledger/fabric-peer:2.5.16` | `sha256:09ee75042de9983bfde31ca88a5bf033386351f10a990e4c48264ee50172dee0` |
| `hyperledger/fabric-orderer:2.5.16` | `sha256:e322c57331d37e0a35ffae3cb3d3265a0e852211c0f801f2514cc15b964ffc93` |
| Locally built `sl-dlrbvp-fabric-tools:2.5.16-ca1.5.22` | `sha256:050b40f345f9837627e933202d7b8bff2ddaffdf3fb9a574fe6c7ff7878304eb` |

Image entries record observed repository digests, not completed signature/provenance review or a published reproducible tools image. Compose still uses reviewed version tags; P4-R01 remains partial.

Generated CA keys/databases, enrolled identities, the original genesis and preservation manifests exist under ignored `.runtime`. They must be retained. No business chaincode, production credentials or real registry data is present. No PostgreSQL/PostGIS migration, schema change or application API implementation occurred. Live channel bootstrap does not establish business transaction acceptance.

## Exact Phase 5 handoff

After subsequent user authorization, Phase 5 builds Backend Foundation:

1. FastAPI modular-monolith structure with explicit configuration, environment separation and dependency/version validation.
2. PostgreSQL/PostGIS integration and ordered Alembic migrations derived from the existing catalogue/DDL/dictionary, not a competing data model.
3. Implement runtime roles/default-deny RLS, trusted mutation entry points, sealed evidence collections, canonical-human separation of duties and DBI-01–DBI-22; test them with adversarial database transactions before granting application access.
4. Authentication/authorization boundaries consistent with Keycloak/OIDC and current scoped registry authority. Do not turn bootstrap Fabric identities into human application identities.
5. Structured redacted logging, stable error contracts, API versioning, health/readiness and OpenAPI.
6. Preserve durable outbox/proof stream/dependency/attempt/confirmation structures, bigint string conversion at the future adapter boundary, immutable private bytes/nonces and the certificate publication protocol. Do not connect a fake-success Fabric adapter.
7. Record compatible runtime versions, meaningful tests and safe run/migration instructions. Database and API changes become applicable in that authorized phase.

The remaining Phase 4 runtime gates stay open even if the user authorizes independent backend foundation work. Phase 12 connects real backend proof flows and must close the retained chaincode/adapter gates before acceptance. Phase 5 does not authorize transfers, public certificate release, real institutional participation or production deployment.
