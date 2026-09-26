# SL-DLRBVP — Phase 3 database and GIS design

Version 1.0, 2026-09-23. Status: Database and GIS Design documentation complete; institutional and runtime acceptance remain pending. Governing inputs: [master](../../Master_prompt.md), [foundation](../phase-0/project-foundation.md), [requirements](../phase-1/software-requirements-specification.md), [Phase 2 architecture](../phase-2/README.md) and [handoff](../phase-2/traceability-and-handoff.md#exact-phase-3-handoff).

## Design package

| Master deliverable | Review artifact |
| --- | --- |
| ERD and relationships | [Entity model and all 46 master concept mappings](entity-relationship-model.md) |
| PostgreSQL schema | [DDL design reference](schema-design.sql), [structured catalogue](schema-catalog.json), [data dictionary](data-dictionary.md) |
| PostGIS models | [Geometry, CRS, transformations and query design](gis-models-and-queries.md) |
| Primary keys, foreign keys, unique and check constraints | DDL plus [enforcement and transaction contracts](constraints-and-transactions.md) |
| Ordinary and spatial indexes | [Index/query plan](index-and-query-plan.md) and explicit DDL indexes |
| Migration plan | [Sequencing, validation, privileges and recovery](migration-plan.md) |
| Seed-data structure | [Synthetic fixture structure and activation rules](seed-data-structure.md) |
| Decisions and phase handoff | [ADR-013–ADR-015](../adr/phase-3-decisions.md), [traceability and Phase 4 handoff](traceability-and-handoff.md) |

The schema reference defines 85 normalized tables in ten module namespaces. Roots, immutable snapshots, junctions, technical processing records and audit evidence are separated because they have different mutation and retention rules. These are data responsibilities within the existing modular monolith, not new services or approval of later MVP features.

## Selected model

Accounts and legal parties are separate. Approved evidence and decisions bind immutable versions; current roots carry coordinated pointers. A LandRight is the stable right/right-set for one parcel and can have many holder interests. Several rights may coexist on a parcel; only a validated fractional right-set can require a total of one. Recording head, operative rights, certificate preparation/lifecycle/publication and proof confidence are distinct.

Accepted boundaries use native PostGIS geometry with an explicit reviewed SRID and provenance. A separate WGS 84 representation supports common candidate search; measurements use the approved projected analysis system. Unknown or invalid proposals remain evidence and never become accepted boundaries merely by import.

The schema catalogue and SQL are review artifacts. They are not an Alembic revision, a deployed database or a complete authorization implementation. The SQL includes conservative default-deny row security and history guards; runtime policies, trusted mutation entry points and cross-row/legal checks must be implemented and tested before services can use it.

## Current limits

All D-01–D-18 remain open, and LV-01–LV-08 remain **LEGAL VALIDATION REQUIRED**. No official CRS, numbering scheme, legal fraction rule, mandate, certificate effect, retention duration, public disclosure or production seed policy is invented. No supported database/PostGIS version pair is pinned or installed.

No migration was applied, database started, infrastructure provisioned or API/mobile service created. Read the Markdown with Mermaid support and inspect SQL/catalogue as design text. The [validation record](traceability-and-handoff.md#validation-record) states what was checked and which execution evidence remains outstanding. Phase 4 is handed off, not started.
