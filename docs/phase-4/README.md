# Phase 4 — Hyperledger Fabric Network

Version 1.1, 2026-09-23. The user authorized Phase 4. Its design, development configuration and offline checks are delivered. The synthetic network passes enrollment, channel joins, generated-block policy/trust inspection, live TLS and access checks. Remaining recovery, business integration, supply-chain and institutional gates are recorded separately. Phase 5 has not started.

The [master](../../Master_prompt.md), [Phase 2 contracts](../phase-2/contracts-and-data-ownership.md), [ADR-001–ADR-015](../adr/phase-3-decisions.md), and [Phase 3 handoff](../phase-3/traceability-and-handoff.md) govern this package. Earlier phase documents remain historical records, including their statements that later phases had not yet started.

## Deliverables

| Master requirement | Artifact |
| --- | --- |
| Network topology, organization design, peer structure, ordering service | [Network and governance](network-and-governance.md) |
| CA configuration and custody | [Identity and operations](identity-and-operations.md), [CA template](../../blockchain/network/dev/ca-template.json) |
| Channel strategy, private-data strategy, endorsement policies | Network and governance; [channel configuration](../../blockchain/network/dev/configtx.yaml) |
| Chaincode architecture | [Contracts and reconciliation](chaincode-architecture.md), [closed ledger schema](../../blockchain/contracts/proof-schema-v1.public.schema.json) |
| Development-network Docker configuration | [Compose](../../blockchain/network/dev/compose.yaml), [tools image](../../blockchain/network/dev/Dockerfile.tools), [entry point](../../blockchain/network/dev/dev.py), [runbook](development-runbook.md) |
| Decisions, validation and next phase | [ADR-016–ADR-019](../adr/phase-4-decisions.md), [traceability and handoff](traceability-and-handoff.md) |

The development profile uses two application MSPs, a separate ordering MSP, four CAs, two peers, one Raft orderer and one application channel. The fourth CA isolates orderer administrative TLS credentials. All participants and subjects are synthetic. No institution's participation, independent operation, legal mandate or production membership is implied.

## Development-session record

**Current phase / objective:** Phase 4; make the proof network and its boundaries concrete and reviewable. **Dependencies:** Python 3.10+, Docker Compose, a Linux amd64 Docker engine, and network access for the explicitly invoked image/tool build. Node is needed only for the independent fixture check. No WSL shell or host Fabric installation is assumed.

**Architecture decisions:** retain the operational database as the authority for current rights; use two-organization endorsement, Raft, LevelDB, a private channel, no initial private-data collection, and future external TypeScript chaincode. See the ADRs for migration impacts and validation conditions.

**Files / implementation:** complete development helpers and declarative configurations are under `blockchain/network/dev`; review schemas and synthetic fixtures are under `blockchain/contracts` and `blockchain/fixtures`; executable offline checks are under `blockchain/tests`. These are network tools, not a FastAPI/Next.js/mobile scaffold or a deployed business chaincode.

**Database changes:** none to PostgreSQL/PostGIS or the Phase 3 catalogue; no migrations or seeds were applied. Fabric CA's local SQLite databases are internal synthetic enrollment stores. **API changes:** no application endpoint was implemented; ledger transaction and receipt interfaces are design contracts.

**Security review:** private CA/key storage, authenticated channel access, TLS, dedicated administrative TLS trust, restricted mounts, checksum verification, secret redaction and preservation checks are included and the stated live access probes pass. The node access bridge enables loopback publication and permits node outbound traffic; CAs remain internal. Development custody is still a single local operator; signed image provenance, production host hardening, independent custody, rotation and business authorization remain gates.

**Tests:** 26 Python offline tests, three independent Node proof vectors with mutation checks, and Compose configuration parsing pass. The test suite verifies the certificate dependency graph, not the actual crash/race outcomes of an unimplemented service. Live checks are recorded in the handoff. **Running / expected result:** follow the runbook; `up` reports matching original genesis content, peer/orderer heights and actual chaincode inventory. Both peers and the orderer reached height 1; package/definition inventories are empty. That establishes network bootstrap only, not business transaction acceptance.

**Next step:** resolve and record network runtime gates; Phase 5 Backend Foundation requires subsequent user authorization. All D-01–D-18 remain OPEN, LV-01–LV-08 remain **LEGAL VALIDATION REQUIRED**, and T-01–T-10 remain proposed targets.
