# Migration, privileges and recovery plan

Version 1.0, 2026-09-23. [Index](README.md). The [schema design](schema-design.sql) is a review reference. It has not been applied and is not an Alembic migration. Phase 5 introduces the backend migration environment; Phase 4 uses this model to design Fabric without creating an alternative registry schema.

## Preconditions for executable migrations

Confirm a supported PostgreSQL/PostGIS/PROJ combination on the selected host, required extension permissions, backup/key custody, encoding/timezone and deployment roles. Record actual versions and extension installation evidence; the current docs do not pin a package pair.

The blueprint assumes PostGIS types/functions and spatial_ref_sys exist in public. If the supported provider installs the extension elsewhere, explicitly adapt qualified references and test restore/upgrade; do not silently add an untrusted schema to search_path. Revoke untrusted CREATE in executable search paths under the approved deployment role. Extension/schema ownership never belongs to API/worker accounts.

Use a disposable isolated database with synthetic data for first execution. No production connection or credentials are needed for schema acceptance. Do not create any live policies, officer grants, official geography/numbering or legal-effect defaults without the associated D/LV evidence.

## Ordered migration units

| Design unit | Contents | Acceptance before advancement |
| --- | --- | --- |
| M3-01 Environment/extension ownership | Approved PostGIS extension, namespace owners and runtime/maintenance role separation | Supported pair, extension restore and fixed search paths; no live data |
| M3-02 Roots/reference/identity | ref, iam, party roots and version contracts; synthetic bootstrap mechanism | UUID/unique identity, scoped grant constraints and verified party/account distinction |
| M3-03 Evidence and workflow | Immutable objects/manifests/signatures, policies/cases/decisions and typed application/dispute evidence | Complete evidence linkage, independent-human approval checks, kind consistency |
| M3-04 Spatial and field records | Source points/proposals, accepted boundary representation, CRS/provenance, survey/sync records | Valid/invalid geometry, CRS/control fixtures, per-survey cursor ordering |
| M3-05 Rights and certificates | Rights snapshots/effect lineage, restrictions/transfer scope, issuance/lifecycle/publication | Parent/version FKs, fractional/undivided cases, terminal lifecycle and concurrency guards |
| M3-06 Proof and operations | Events/attempts/confirmations, jobs/idempotency, audit/notification/recovery | Matching receipt constraints, replay/timeout and ordered dependencies |
| M3-07 Cross-domain FKs/indexes | Add complete FK graph after referenced tables exist; targeted B-tree/GiST paths | No orphan/mismatched-parent data, all constraints validated, justified plans |
| M3-08 Mutation/security boundary | History/collection seals, deferred subtype/cross-row checks, RLS/context/column grants and trusted commands | Negative bypass tests and complete DBI suite; no temporary permissive policy |
| M3-09 Seed and readiness evidence | Only reviewed technical/synthetic or explicitly approved reference packages | Manifest/version/checksum provenance, zero live legal defaults, clean restore and test report |

These are dependency groups, not a claim that every FK can be added within its table's first group. Several roots reference later versions and evidence. Create required roots/tables first, then resolve the explicit FK graph; never weaken final integrity just to force a linear table order. The reference SQL deliberately adds FKs after all tables.

## Bootstrap and policy activation

A synthetic non-human bootstrap principal may populate a disposable test database with clearly labeled evidence. It must never act as an official approver. Human identity and mandated reviewers must be provisioned through the real approved process before enabling any live legal workflow.

Cycle resolution permits creating roots with null current pointers, then complete versions/evidence, then setting pointers in the same transaction before deferred FK checks. Required state-specific cardinality and collection sealing are checked before official acceptance. Do not disable all FKs/triggers or grant SUPERUSER to the application for convenience.

Policy/reference revisions append. Existing cases retain their recorded policy version unless an independently reviewed migration changes it with impact evidence and renewed checks. Creating an ENABLED activation for synthetic/unvalidated policy cannot authorize live handling.

## Upgrades after initial deployment

Use expand/contract changes: add compatible structures, deploy readers that understand both, backfill in bounded resumable batches with recorded checksums, validate constraints, then retire obsolete write paths after all supported clients are handled. Never rewrite signed survey bytes, immutable proof preimages, certificate artifacts or ledger event semantics as a backfill shortcut.

For populated tables, plan table/row locks, statement/lock timeouts and failure recovery. Large indexes may require separate concurrent index operations; those cannot be treated as ordinary statements inside the reference transaction. Validate this when converting design into migrations. [PostgreSQL CREATE INDEX](https://www.postgresql.org/docs/current/sql-createindex.html).

Before a migration, record schema/release, backup-set and object/key/proof watermarks. Verify that current mobile queued work and previous API clients either remain supported or have an explicit recovery/upgrade path. A migration cannot delete unsynchronized device work.

## Rollback and restore

For an empty disposable bootstrap failure, discard or repair only that explicitly isolated test environment through the approved test workflow. No destructive command is prescribed here.

After authoritative events exist, prefer roll-forward correction with history preserved. Rolling application binaries back is safe only if they can read the expanded schema and event versions. A down migration that drops legal history or proof dependencies is not a valid routine rollback.

A consistent recovery set includes database base/WAL state, exact object versions, key/trust recovery material, policy/reference versions, command/outbox/sync identities and ledger receipts/checkpoints. Fence writers and suppress fully verified publication until restored current rights/lifecycle and ledger-ahead cases are reconciled. Missing off-chain evidence cannot be reconstructed from hashes.

Rehearse restoration into isolation, check FK/collection integrity and exact object/preimage bytes, then exercise rights/holds/certificate/verification/sync journeys. Record achieved RPO/RTO against approved targets, not the current proposals.

## Deferred execution tests

Required before accepting executable migrations: clean bootstrap; repeated upgrade/no-op migration behavior; failed-unit recovery; FK cycles/ownership; row/collection immutability; direct unauthorized SQL; two-account same-person approval; exact fractions; duplicate commands; transfer versus hold insertion; two absent overlapping polygons; delayed certificate publication; ledger confirmation mismatch; reordered sync commits; restore with missing object/key and newer ledger state.

No database/migration/security/recovery tests were run in Phase 3. Structural design checks are recorded in the handoff. Applied database changes, API endpoints and runtime setup commands are not part of this phase.
