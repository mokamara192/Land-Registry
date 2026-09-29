# Phase 7 data dictionary

2026-09-27. Additive catalogue for [ADR-026?ADR-028](../adr/phase-7-decisions.md). The original Phase 3 catalogue and migrations 0001?0006 remain frozen. Definitions below reference [parcel-tables.sql](../../apps/api/migrations/assets/parcel-tables.sql); [schema-additions.json](schema-additions.json) records the exact migration asset hashes. No new legal entity or accepted-boundary writer is introduced.

## New tables

### `gis.parcel_draft_versions`

Immutable pre-survey geometry snapshots, including retirement; never professional survey evidence.

| Column | SQL definition |
| --- | --- |
| `id` | `id uuid PRIMARY KEY` |
| `parcel_id` | `parcel_id uuid NOT NULL REFERENCES registry.parcels(id)` |
| `revision` | `revision bigint NOT NULL CHECK(revision>0)` |
| `predecessor_id` | `predecessor_id uuid` |
| `action` | `action text NOT NULL CHECK(action IN ('CREATE','UPDATE','RETIRE'))` |
| `jurisdiction_id` | `jurisdiction_id uuid NOT NULL REFERENCES ref.administrative_units(id)` |
| `land_use_type_id` | `land_use_type_id uuid REFERENCES ref.land_use_types(id)` |
| `geom` | `geom public.geometry(Geometry,4326) NOT NULL` |
| `indicative_area_m2` | `indicative_area_m2 numeric(24,6) NOT NULL CHECK(indicative_area_m2>0)` |
| `indicative_perimeter_m` | `indicative_perimeter_m numeric(24,6) NOT NULL CHECK(indicative_perimeter_m>0)` |
| `actor_id` | `actor_id uuid NOT NULL REFERENCES iam.users(id)` |
| `policy_version_id` | `policy_version_id uuid NOT NULL REFERENCES workflow.policy_versions(id)` |
| `manifest_id` | `manifest_id uuid NOT NULL REFERENCES evidence.manifests(id)` |
| `correlation_id` | `correlation_id uuid NOT NULL` |
| `created_at` | `created_at timestamptz NOT NULL DEFAULT clock_timestamp()` |

Table constraints:

- `UNIQUE(parcel_id,id)`
- `UNIQUE(parcel_id,revision)`
- `FOREIGN KEY(parcel_id,predecessor_id) REFERENCES gis.parcel_draft_versions(parcel_id,id)`
- `CHECK((revision=1 AND predecessor_id IS NULL AND action='CREATE') OR (revision>1 AND predecessor_id IS NOT NULL AND action IN ('UPDATE','RETIRE')))`
- `CHECK(public.ST_NDims(geom)=2 AND public.GeometryType(geom) IN ('POLYGON','MULTIPOLYGON') AND NOT public.ST_IsEmpty(geom) AND public.ST_IsValid(geom) AND public.ST_NPoints(geom)<=500)`

### `registry.parcel_commands`

Immutable private idempotency receipt bound to the principal/operation, with exact request and original result. It is not a legal workflow manifest or ledger payload.

| Column | SQL definition |
| --- | --- |
| `principal_id` | `principal_id uuid NOT NULL REFERENCES iam.users(id)` |
| `operation_id` | `operation_id uuid NOT NULL` |
| `action` | `action text NOT NULL CHECK(action IN ('CREATE','UPDATE','RETIRE'))` |
| `target_id` | `target_id uuid NOT NULL REFERENCES registry.parcels(id)` |
| `payload` | `payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object' AND octet_length(payload::text)<=16384)` |
| `policy_version_id` | `policy_version_id uuid NOT NULL REFERENCES workflow.policy_versions(id)` |
| `manifest_id` | `manifest_id uuid NOT NULL REFERENCES evidence.manifests(id)` |
| `result` | `result jsonb NOT NULL CHECK(jsonb_typeof(result)='object')` |
| `audit_entry_id` | `audit_entry_id uuid NOT NULL REFERENCES ops.audit_entries(id)` |
| `event_id` | `event_id uuid NOT NULL REFERENCES ops.domain_events(id)` |
| `created_at` | `created_at timestamptz NOT NULL DEFAULT clock_timestamp()` |

Table constraints:

- `PRIMARY KEY(principal_id,operation_id)`

Both tables enable and force RLS, revoke PUBLIC privileges, and reject UPDATE, DELETE and TRUNCATE through history guards. The GIS NOLOGIN owner can insert through reviewed functions; API/worker/session/audit roles cannot write directly. Creation, edit and retirement append immutable records. Evidence/policy references must already exist and satisfy the guarded command; bytes are not stored in the catalogue or on-chain.

## Existing root addition and indexes

`registry.parcels.current_draft_id uuid NULL` references `(parcel_id,id)` of the draft table together with root `id`, DEFERRABLE INITIALLY DEFERRED. This prevents cross-parcel pointers. The existing accepted-boundary pointer, official number, legal record state, decision link and all recording/operative rights pointers retain their meanings. Root lock_version orders preparation commands; draft revision and root version advance together during preparation. Future legal workflow code must not assume a retired or accepted parcel is still editable through this module.

| Index | Purpose |
| --- | --- |
| `ix_parcel_draft_geom` GiST(geom) | Indexed footprint candidate search |
| `ix_parcel_scope_state_id` (jurisdiction_id, record_state, id) | Scoped state search with UUID keyset |
| `ix_parcel_command_target` (target_id, created_at) | Private command/audit review |

Existing Phase 3 accepted-boundary GiST and parent/version indexes are preserved. Geometry remains `geometry(Geometry,4326)` with Polygon/MultiPolygon, valid, nonempty, 2D and vertex-count checks; latitude/longitude envelope and byte/ring/part checks also run in the guarded parser. Stored numeric area/perimeter are indicative, six-decimal values.

## Functions, roles and migration impact

0007 adds eleven private GIS functions: parcel_require, parcel_geometry, parcel_summary, parcel_require_unlinked, parcel_mutate, parcel_get, parcel_history, parcel_search, parcel_relation, parcel_analyze and parcel_map. Only mutate/get/history/search/analyze/map are executable by the API role. All fix search_path and use explicit qualified dependencies. The GIS role has no login, runtime membership or post-migration schema CREATE privilege.

0007 also deploys three permission codes and four sealed revision-2 role templates, and updates the guarded identity validator to accept an explicitly selected deployed sealed revision. Revision-1 definitions and existing grants stay unchanged. No active user grants are seeded.

0008 replaces summary/get/relation/analyze/map through the existing owners, explicitly qualifies PostGIS bbox operators, suppresses stale draft measurements for accepted records, and reports unavailable geometry accurately. This is a forward correction discovered after 0007 had run in a retained test database. Neither revision has a destructive downgrade.

Application functions continue using signed current-principal context and Phase 6 assurance. The complete deployed schema comprises 85 Phase 3 tables, two foundation tables, two Phase 6 identity tables, two Phase 7 tables, and the migration table. API startup requires the current revision.
