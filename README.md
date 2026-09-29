# Sierra Leone Digital Land Registry & Blockchain Verification Platform

**SL-DLRBVP** — Secure Land. Verified Ownership. Transparent Transactions.

The platform will support legally authorized land registration, cadastral management, offline surveying, ownership history and transfers, and certificate verification. Hyperledger Fabric will provide tamper-evident proofs of authorized records and events. Legal determinations remain with authorized institutions and people.

## Project status

Phases 0–3 discovery, requirements, architecture and database/GIS design are complete as documentation. Phase 4 delivered its synthetic Fabric development network and bootstrap/TLS/access validation; recovery, business integration, supply-chain and institutional gates remain open. Phase 5 delivered the FastAPI/PostgreSQL/PostGIS backend foundation. Phase 6 Identity and Access is complete for synthetic development: actual Keycloak login/MFA, token/session validation, reviewed provisioning, scoped grants and revocation reconciliation. Its 80-test suite, live OIDC/API workflows and restart preservation checks passed. Institutional, domain and production gates remain explicit. Phase 7 is complete for synthetic parcel preparation and preliminary GIS: guarded parcel CRUD/history, native polygons, indicative measurements, overlap previews and private map/search APIs. Its 108-test suite and live Keycloak/API/PostGIS workflow passed. Accepted-boundary, legal and production gates remain open. Phase 8 Land Registration is complete for synthetic backend development: immutable applications, assigned survey/document review, notices/objections, independent approval and atomic boundary/rights recording. Its 133-test suite and real Keycloak/API registration workflow passed. API smoke and database/identity restart preservation checks also passed. Real legal policy, provider/signature verification and institutional gates remain open. Phase 9 has delivered the shared React Native Android/iOS surveyor application and guarded evidence/synchronization backend. Its 149 backend tests, 10 mobile logic tests, both mobile bundles and live identity/storage/scanner workflow pass; native build/device acceptance remains open; see [the Phase 9 package](docs/phase-9/README.md). Phase 10 has not started.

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
- [Schema design reference](docs/phase-3/schema-design.sql), [catalogue](docs/phase-3/schema-catalog.json) and [dictionary](docs/phase-3/data-dictionary.md): preserved design definitions, frozen into Phase 5's executable migrations with separately documented technical additions.
- [Database design decisions](docs/adr/phase-3-decisions.md): ADR-013–ADR-015 and their validation/migration conditions.
- [Phase 3 traceability and Phase 4 handoff](docs/phase-3/traceability-and-handoff.md): coverage, validation limits, open gates and exact Fabric network deliverables.
- [Phase 4 Fabric network index](docs/phase-4/README.md): topology, organizations, CAs, peers/orderer, channel/privacy/endorsement and chaincode contracts.
- [Network decisions](docs/adr/phase-4-decisions.md): ADR-016–ADR-019, development limitations and migration impacts.
- [Development configuration](blockchain/network/dev/compose.yaml) and [runbook](docs/phase-4/development-runbook.md): explicit synthetic setup, offline checks and safe stop/recovery instructions.
- [Phase 4 validation and Phase 5 handoff](docs/phase-4/traceability-and-handoff.md): observed results, unexecuted runtime gates and Backend Foundation scope.
- [Phase 5 backend foundation](docs/phase-5/README.md): implemented scope, architecture, migrations, API contracts and security boundaries.
- [Backend development runbook](docs/phase-5/development-runbook.md): dependency lock, isolated database, migrations, API startup, tests and preserving stop/resume.
- [Phase 5 validation and Phase 6 handoff](docs/phase-5/traceability-and-handoff.md): executed evidence, all DBI-01–DBI-22 obligations and remaining IAM/domain/production gates.
- [Phase 6 identity and access](docs/phase-6/README.md): completed development scope, MFA, government permission templates and reviewed user administration.
- [Identity development runbook](docs/phase-6/development-runbook.md): preserving Keycloak setup, current API environment, live validation and safe stop.
- [Phase 6 validation and Phase 7 handoff](docs/phase-6/traceability-and-handoff.md): actual results, institutional/client/production gates and Parcel/GIS handoff.
- [Phase 7 Parcel and GIS](docs/phase-7/README.md): implemented preparation, contracts, additive schema and preserved history.
- [Parcel development runbook](docs/phase-7/development-runbook.md): migrations, explicit role revisions, current API environment and live workflow checks.
- [Phase 7 validation and Phase 8 handoff](docs/phase-7/traceability-and-handoff.md): executed evidence, authoritative-GIS/legal gates and registration handoff.

- [Phase 8 Land Registration](docs/phase-8/README.md): guarded lifecycle, exact holder sets and separately recorded/operative rights.
- [Registration runbook](docs/phase-8/development-runbook.md) and [contracts](docs/phase-8/registration-api-and-security.md): migrations, roles, API and preserving validation.
- [Registration validation and Phase 9 handoff](docs/phase-8/traceability-and-handoff.md): actual results, explicit legal/provider gates and mobile integration boundary.

The existing `.kiro/specs/sl-dlrbvp-phase0` and `.kiro/specs/sl-dlrbvp-phase1` files are retained as prior drafts. Their implementation tasks and claims of authority require reconciliation with the master specification and the current scope. Their presence does not mean those phases were approved or implemented.

## Technical direction

A modular FastAPI backend will serve a Next.js/React/TypeScript web portal and one React Native/TypeScript application for Android and iOS. PostgreSQL/PostGIS will hold operational and spatial records; private S3-compatible storage will hold documents; Keycloak will manage identity. A background anchoring path will connect to permissioned Hyperledger Fabric. Offline survey capture, restricted public verification, multiple ownership interests, and immutable history are baseline requirements.

Phase 2 selects a Node.js/TypeScript Fabric Gateway adapter, a PostgreSQL outbox with background workers, shared concurrency controls, and Expo development builds with encrypted SQLite/files as the native baseline. These decisions retain explicit validation conditions and a bare React Native fallback. Supported object-storage provider, authoritative cadastral CRS, legal policy, hosting and measured service commitments remain open; see the ADRs.

## Reviewing this phase

Open the Phase 8 index and runbook, then inspect `apps/api/app/modules/registration`, migrations 0009–0011 and the live registration harness. Eleven forward-only revisions preserve the original model and earlier identity/parcel history. Runtime roles are not table owners. Registration commands require current scope, fresh MFA, independent canonical humans and the development/test key gate. Final recording uses a complete common-frame cadastral check and commits immutable boundaries/rights, history, audit and outbox together. Normal migration seeds no legal profile, user grant or accepted evidence. Real authority, evidence providers and legal policy remain institutional gates.

The database profile uses a digest-pinned PostgreSQL 18/PostGIS 3.6 image on loopback. Follow the runbook to resume it, apply migrations, run tests or start the API. Preserve its `.runtime` credentials and named volume. Fabric identities and ledgers are unchanged; its separate runbook remains authoritative. Institutionally validated legal workflows, public certificate release, evidence providers and business Fabric integration remain open. Open institutional/legal decisions and proposed service targets remain explicit constraints.
