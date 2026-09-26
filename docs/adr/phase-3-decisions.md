# Phase 3 database design decisions

Version 1.0, 2026-09-23. Parent: [Phase 3 design](../phase-3/README.md). ADR-001–ADR-012 remain unchanged. The records below refine the authorized schema design; none constitutes institutional validation or a deployed migration.

## ADR-013 — Stable roots, immutable snapshots and independent effect

**Context.** Account identity, legal parties, rights holders, evidence versions, current pointers and legal-effective history cannot share one mutable ownership row.

**Decision.** Use ten module namespaces with stable UUID roots, immutable snapshots and typed relationships. Keep all 46 master concepts through [explicit mappings](../phase-3/entity-relationship-model.md), including shared specializations for Sale, Lease, Mortgage, Caveat, DocumentHash, OwnershipHistory and Payment evidence. Separate record_head_id and operative_version_id on a LandRight. Append legal-effect/correction events; preserve original snapshots and both recording/effective time.

**Alternatives.** One owner_id on Parcel, global percentages, destructive history updates and separate speculative mortgage/payment services are rejected. Pure event sourcing for every read is not required: current roots are guarded pointers alongside immutable evidence.

**Consequences.** Composite FKs prevent pointers into another parent's history. Cross-row state, complete holder sets, canonical human identity and legal-effective promotion still require guarded transactions. A partial transfer creates a full new holder snapshot preserving unaffected interests. Party personal data stays in private evidence manifests; unrestricted text identity search is not enabled.

**Validation/migration impact.** DBI-01–DBI-09 and DBI-18 require schema and race tests. No production data exists to migrate. Future imports need explicit provenance, alias mapping and authorized current/effective selection. Historical references are not renamed in place.

## ADR-014 — Explicit mixed-CRS accepted geometry and conservative spatial writes

**Context.** No approved national/pilot cadastral CRS or control set was supplied. One blind national SRID or one bounding-box overlap rule would be unsafe.

**Decision.** Preserve raw numeric source observations and native proposed geometry. Store accepted polygonal 2D geometry with an explicit reviewed SRID, required transformations and a separately indexed valid WGS 84 search representation. Use a constrained mixed-SRID column initially, with explicit filters/common analysis transformation in every operation. Retain the exclusive cadastral mutex and READ COMMITTED protocol from ADR-006.

**Alternatives.** Storing legal boundaries as strings, treating display coordinates as authoritative measurement, assigning a universal zone, and using bounding-box exclusion as legal overlap enforcement are rejected. SRID partitions/typed per-CRS tables may be introduced after actual CRS and scale evidence.

**Consequences.** Row constraints check native geometry consistency, while the guarded acceptance process checks approved projected units/control, transformed equivalence and complete candidate sets. Search envelopes must account for nonlinear projection and uncertainty. Optional rings/multipart remain policy controlled.

**Validation/migration impact.** DBI-10/11, AC-11/12 and LV-03/LV-04 apply. A later CRS/partition change must reproduce source evidence, migrate derived geometry with checksums/control comparisons and preserve original accepted versions; no silent relabeling.

## ADR-015 — Review DDL with explicit enforcement and activation gates

**Context.** Phase 3 must produce concrete keys, constraints/indexes and a migration plan without implying that SQL alone enforces legal policy or that a database has been deployed.

**Decision.** Deliver a structured schema catalogue, matching DDL reference and human-readable dictionary. Use explicit PK/FK/unique/row checks, append-only row guards and forced default-deny RLS. Defer actual runtime roles/policies, mutation entry points, complete collection-seal/deferred checks, migration packaging and engine execution evidence to the authorized implementation steps. All such obligations are enumerated in [DBI-01–DBI-22](../phase-3/constraints-and-transactions.md).

**Alternatives.** Invented cross-table CHECK functions, blanket permissive RLS policies, silently granting the API table ownership, and claiming unexecuted migrations passed tests are rejected. A conceptual-only list of table names would not meet this phase's schema requirement.

**Consequences.** The reference is inspectable but deliberately not a production-ready migration. Ordinary runtime access remains denied until reviewed policies exist. Unique principal/operation identity is the database replay key; action, target and digest are additionally compared, so a reused operation ID cannot be retargeted. This refines the Phase 2 binding contract without changing original outcome semantics.

**Validation/migration impact.** Static reference/DDL/catalogue checks are distinct from PostgreSQL execution. Phase 5 derives ordered Alembic revisions and demonstrates both schema and adverse transaction tests in a disposable instance with a verified supported PostgreSQL/PostGIS/PROJ pair. Retention/privacy policies and official seeds require competent approval; no applied database changes exist now.
