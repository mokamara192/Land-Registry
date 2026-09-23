# Sierra Leone Digital Land Registry & Blockchain Verification Platform

**SL-DLRBVP** — Secure Land. Verified Ownership. Transparent Transactions.

The platform will support legally authorized land registration, cadastral management, offline surveying, ownership history and transfers, and certificate verification. Hyperledger Fabric will provide tamper-evident proofs of authorized records and events. Legal determinations remain with authorized institutions and people.

## Project status

Phases 0–3 discovery, requirements, architecture and database/GIS design are complete as documentation. Phase 4 Hyperledger Fabric Network is authorized: its ten design/configuration deliverables, synthetic development bootstrap, proof schema/fixtures and offline checks are delivered as of 2026-09-23. Compose validation, 19 Python tests and three independent Node commitment vectors pass. Fabric runtime acceptance remains pending because the local Docker Linux engine is unavailable; no CA/channel or business chaincode has been deployed. Institutional/legal approval remains open. Phase 5 Backend Foundation has not been authorized or started.

## Governing documents

- [Master development specification](Master_prompt.md): enduring project requirements and Phases 0–24.
- [Repository instructions](AGENTS.md): persistent guidance for subsequent development sessions.
- [Phase 0 project foundation](docs/phase-0/project-foundation.md): all 30 requested discovery deliverables, diagrams, technology decisions, roadmap, MVP success criteria, and exact Phase 1 handoff.
- [Discovery and reconciliation register](docs/phase-0/discovery-register.md): unanswered institutional questions, legal validation, and conflicts found in existing drafts.
- [Phase 1 SRS and package index](docs/phase-1/software-requirements-specification.md): 84 functional requirements across 17 areas, with links to all nine Phase 1 artifacts.
- [Phase 1 traceability and release gates](docs/phase-1/traceability-and-release-gates.md): source-to-requirement/story/rule/workflow/acceptance mappings, corrected invariants and exact Phase 2 handoff.
- [Current discovery decisions](docs/phase-1/discovery-decisions.md): carried-forward questions, validation owners/gates and disposition of prior-draft contradictions.
- [Phase 2 architecture index](docs/phase-2/README.md): context, containers, components, deployment, security, blockchain, GIS and offline mobile.
- [Architecture decision records](docs/adr/phase-2-decisions.md): twelve consequential choices with alternatives, conditions and migration impacts.
- [Interface and state contracts](docs/phase-2/contracts-and-data-ownership.md): component ownership, durable commands/events, certificate publication and proof semantics.
- [Phase 2 traceability and Phase 3 handoff](docs/phase-2/traceability-and-handoff.md): requirement coverage, open decisions, verification record and database/GIS design deliverables.
- [Phase 3 database and GIS index](docs/phase-3/README.md): current schema/ERD/spatial design and all eleven required deliverables.
- [Schema design reference](docs/phase-3/schema-design.sql), [catalogue](docs/phase-3/schema-catalog.json) and [dictionary](docs/phase-3/data-dictionary.md): matching typed definitions; no migration has been applied.
- [Database design decisions](docs/adr/phase-3-decisions.md): ADR-013–ADR-015 and their validation/migration conditions.
- [Phase 3 traceability and Phase 4 handoff](docs/phase-3/traceability-and-handoff.md): coverage, validation limits, open gates and exact Fabric network deliverables.
- [Phase 4 Fabric network index](docs/phase-4/README.md): topology, organizations, CAs, peers/orderer, channel/privacy/endorsement and chaincode contracts.
- [Network decisions](docs/adr/phase-4-decisions.md): ADR-016–ADR-019, development limitations and migration impacts.
- [Development configuration](blockchain/network/dev/compose.yaml) and [runbook](docs/phase-4/development-runbook.md): explicit synthetic setup, offline checks and safe stop/recovery instructions.
- [Phase 4 validation and Phase 5 handoff](docs/phase-4/traceability-and-handoff.md): observed results, unexecuted runtime gates and Backend Foundation scope.

The existing `.kiro/specs/sl-dlrbvp-phase0` and `.kiro/specs/sl-dlrbvp-phase1` files are retained as prior drafts. Their implementation tasks and claims of authority require reconciliation with the master specification and the current scope. Their presence does not mean those phases were approved or implemented.

## Technical direction

A modular FastAPI backend will serve a Next.js/React/TypeScript web portal and an Android-first React Native/TypeScript application. PostgreSQL/PostGIS will hold operational and spatial records; private S3-compatible storage will hold documents; Keycloak will manage identity. A background anchoring path will connect to permissioned Hyperledger Fabric. Offline survey capture, restricted public verification, multiple ownership interests, and immutable history are baseline requirements.

Phase 2 selects a Node.js/TypeScript Fabric Gateway adapter, a PostgreSQL outbox with background workers, shared concurrency controls, and Expo development builds with encrypted SQLite/files as the native baseline. These decisions retain explicit validation conditions and a bare React Native fallback. Supported object-storage provider, authoritative cadastral CRS, legal policy, hosting and measured service commitments remain open; see the ADRs.

## Reviewing this phase

Open the Phase 4 index and runbook, then inspect `blockchain/network/dev`. The development profile uses two endorsing application organizations, a separate ordering MSP, four synthetic TLS CAs, two peers, one Raft orderer and one proof channel. It stores private evidence off-chain, uses an explicit AND endorsement policy and preserves existing keys/ledgers across normal restarts. Business chaincode and backend/Gateway integration remain unimplemented; the delivered chaincode interface is a design contract.

No PostgreSQL/PostGIS migrations or application API changes were made. The Phase 3 SQL/catalogue remains a review reference, not an executable Alembic migration or a production authorization implementation. Use the runbook's offline checks now; network bootstrap and runtime security/recovery/transaction acceptance require the recorded prerequisites and gates. The next phase is Phase 5 Backend Foundation after subsequent user authorization. Open legal/policy decisions and proposed service targets remain explicit constraints.
