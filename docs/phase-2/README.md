# SL-DLRBVP — Phase 2 architecture

Version 1.0, completed 2026-09-23 (drafting began 2026-09-22). Status: architecture documentation complete under the user's Phase 2 authorization. Institutional validation, native compatibility, deployment funding and service targets remain open. Governing inputs: [master](../../Master_prompt.md), [Phase 0](../phase-0/project-foundation.md), [Phase 1 SRS](../phase-1/software-requirements-specification.md).

## Architecture package

| Deliverable | Document |
| --- | --- |
| Context architecture | [Actors, institutions and trust boundaries](context-architecture.md) |
| Container architecture | [Runtime responsibilities and communication](container-architecture.md) |
| Component architecture | [Modules, ownership and transactions](component-architecture.md) |
| Deployment architecture | [Environments, operations and recovery](deployment-architecture.md) |
| Security architecture | [Identity, authorization, keys and threat model](security-architecture.md) |
| Blockchain architecture | [Governance, contracts, commitments and reconciliation](blockchain-architecture.md) |
| GIS architecture | [CRS, geometry pipeline and concurrency](gis-architecture.md) |
| Offline mobile architecture | [Native builds, encryption and synchronization](offline-mobile-architecture.md) |
| Cross-cutting contracts | [Interfaces, state axes and event vocabulary](contracts-and-data-ownership.md) |
| Formal decisions | [ADR-001–ADR-012](../adr/phase-2-decisions.md) |
| Traceability and next phase | [Coverage, open decisions and Phase 3 handoff](traceability-and-handoff.md) |

## Selected design direction

Use one FastAPI modular monolith with separate API and background-worker processes. Next.js provides browser portals and a browser session boundary; React Native provides the Android-first field/citizen application. PostgreSQL/PostGIS owns operational state, scoped grants, temporal evidence and a transactional outbox. Private S3-compatible storage owns immutable file versions. A narrow Node.js/TypeScript Fabric Gateway adapter handles approved ledger proofs. Keycloak supplies identity and assurance; registry grants and verified mandates determine legal action authority.

Use shared parcel transaction locks for rights/restriction/certificate mutations, a conservative registry-wide cadastral write lock for final boundary acceptance in the pilot, and explicit version checks. Upload finalization, signing and Fabric confirmation are recoverable external operations; they do not belong to a distributed database transaction. Keep official record state, certificate lifecycle and proof confidence separate.

Prefer Expo development builds/prebuild, encrypted SQLite, protected attachment storage and explicit synchronization, with a documented bare React Native fallback if native evidence requires it. Use source/accepted/display geometry representations with validated transformations instead of assuming one national UTM zone.

## Status and limits

These are concrete engineering decisions for review, not claims of approved law, deployed infrastructure or passing application tests. ADRs identify conditions and alternatives. The user has authorized this documentation phase; that does not establish an institution's mandate, ownership of a domain, a hosting contract, legal effect of certificates or an SLA.

No application scaffold, package install, database migration, chaincode or deployment is produced in Phase 2. No real secrets, registry data or accounts are created. Phase 3 will translate these boundaries into the ERD, PostgreSQL/PostGIS schema, constraints/indexes, migrations and seed-data design after that phase is authorized.
