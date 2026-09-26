# Indexes and query acceptance plan

Version 1.0, 2026-09-23. [Index](README.md). The [SQL](schema-design.sql) and [catalogue](schema-catalog.json) contain explicit definitions; no query plan or latency is claimed from static design.

## Access paths

Primary keys and unique constraints already supply their uniqueness access paths. The design adds three GiST indexes and targeted B-tree indexes for bounded workflows, plus child-FK access paths not already covered by a leading key/index. Indexes do not enforce visibility or legal eligibility.

| Query | Leading access path | Required condition / later evidence |
| --- | --- | --- |
| Exact official parcel/certificate/reference lookup | Unique official_number or verification_reference | Authorize before returning fields/existence; current status from primary |
| Scoped review queue | ix_cases_work_queue, ix_tasks_assigned_open | Bound jurisdiction, status, page size and stable created_at/id cursor |
| Holder-related rights/history | ix_interests_party, ix_rights_parcel, ix_right_effect_time | Current verified party relationship and allowed fields; no unrestricted name directory |
| Transfer eligibility | ix_restrictions_parcel plus restriction version PK | Under parent parcel lock, inspect all relevant current assessments/effective holds and external evidence |
| Current boundary candidates | ix_boundary_search; join current parcel pointer | Conservative common-CRS envelope first, then full exact classification; include other districts |
| Same-SRID detailed spatial work | ix_boundary_native plus explicit SRID predicate | Never compare mixed-SRID native rows without filtering/transformation |
| Licensed map pack lookup | ix_map_pack_coverage | User/assignment/license/expiry/classification checks independent of bbox intersection |
| Upload cleanup and integrity | ix_upload_expiry, ix_documents_digest, ix_document_checks_latest | Respect active leases/holds; raw hash lookup remains private and is not proof confirmation |
| Worker queue | ix_jobs_due, ix_jobs_expired_leases | Bounded SKIP LOCKED claiming; expired-lease reconciliation, not unconditional duplicate effects |
| Proof retry/reconciliation | ix_proof_due and stream/sequence unique key | Respect predecessor/dependency confirmations and uncertain attempts |
| Notifications and audit | ix_notifications_recipient, ix_audit_resource, ix_audit_correlation | Current recipient/purpose controls; bounded exports and protected evidence |
| Session cleanup | ix_sessions_expiry | Revocation/expiry removes access, not unsynced field evidence |

Additional ix_fk_* indexes support joins and referenced-history integrity checks. They are a reviewable starting set, not a mandate to retain redundant indexes after measured workloads show otherwise. Do not add duplicate indexes for existing leading PK/unique paths. Capture size, insert cost and usage before pruning; preserve essential FK and security-query performance.

## Pagination, plans and capacity evidence

Use keyset cursors over the authorized filter and deterministic ordering, such as (created_at, id); bind opaque cursors to subject, scope and filter version. Reauthorize every page. Avoid unbounded OFFSET, unbounded feature geometry and count queries that disclose inaccessible records.

When a disposable PostgreSQL/PostGIS environment is authorized, load approved synthetic T-01 shapes and realistic history/holders/holds. Record EXPLAIN (ANALYZE, BUFFERS) for safe SELECT fixtures at representative selectivity, cold/warm cache, small and large viewports, and concurrent reads/writes. ANALYZE executes its query; never run it on a mutation or production workload by copying a design example.

Assess index/bitmap scans, rows removed by recheck, estimates versus actual rows, lock waits, I/O and sort/temp spill. A sequential scan can be correct for a small or unselective fixture. No specific plan node is an acceptance result on its own.

T-01–T-03 and proposed server latency remain unapproved. Benchmark evidence must record hardware, Postgres/PostGIS/PROJ versions, dataset/geometry distribution, policy filters, failure rates and latency. Use separate measurements for official cadastral lock contention and external signing/Fabric time.

## Spatial index limitations

The common search index includes historical boundary rows; join parcels.current_boundary_id to retain only the current conflict set. Measure historical selectivity before adding a maintained current-boundary projection. A partial index cannot safely depend on another table's mutable current pointer. Do not encode “active now” with a time-varying predicate.

A bounding-box hit is a candidate, not a prohibited overlap. Geometry equality/containment/shared-edge and policy-approved layered rights require exact analysis and human-reviewed policy. See [GIS queries](gis-models-and-queries.md).
