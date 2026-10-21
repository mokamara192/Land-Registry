# DATABASE — SL-DLRBVP PR1

**Status:** Entity overview set at PR1-M0. Full DDL and migrations land in PR1-M3.
**Engine:** PostgreSQL 16 + PostGIS 3.x
**Planning source:** `docs/prototype/PR1-M0-PLANNING.md` §11 · **Decisions:** ADR-0002

> PROTOTYPE. All records are synthetic.

---

## 1. Conventions (locked — do not change silently)

| Concern | Convention |
|---|---|
| Table names | `snake_case`, plural (`parcels`, `ownership_interests`) |
| Column names | `snake_case` |
| Primary keys | `id uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| Foreign keys | `<singular_table>_id`, always with a declared FK constraint |
| Timestamps | `timestamptz`; `created_at`, `updated_at` on all mutable tables |
| Enumerations | PostgreSQL `CHECK` constraints or native enums, mirrored in Pydantic and `packages/shared-types` |
| Deletes | Avoided. Lifecycle is expressed with status columns and end-dating |
| Geometry | PostGIS typed columns, SRID 4326 only. Never text |
| Measurement | Computed by transforming to the configured projected CRS — PR1: EPSG:32628 (UTM 28N) — and stored as `area_sqm`, `perimeter_m` numeric. See ADR-0002, ADR-0009 |
| Migrations | Alembic, forward-only, additive after M3 |
| JSON | `jsonb` for validation reports and audit state snapshots |

---

## 2. Entity groups

Full field lists: `PR1-M0-PLANNING.md` §11.1.

| Group | Tables |
|---|---|
| Identity & access | `users`, `roles`, `permissions`, `user_roles`, `role_permissions`, `persons` |
| Administrative geography | `districts`, `chiefdoms`, `communities` |
| Parcels & spatial | `parcels`, `parcel_boundaries`, `restrictions`, `encumbrances` |
| Applications & documents | `registration_applications`, `application_documents`, `document_hashes` |
| Surveys | `surveys`, `survey_points`, `survey_photos`, `survey_validations` |
| Ownership & transfers | `ownership_interests`, `ownership_history`, `transfers` |
| Certificates | `certificates`, `certificate_verifications` |
| Blockchain | `blockchain_transactions` |
| Workflow, audit, notifications | `workflow_tasks`, `approval_records`, `audit_logs`, `notifications`, `institutions` |

`restrictions` and `encumbrances` are deliberate stubs in PR1: present so the transfer
check has something real to query, with no lifecycle management built.

---

## 3. Relationships

```
districts ─< chiefdoms ─< communities
districts ─< parcels >─ communities
persons ─< registration_applications >─ districts
registration_applications ─< application_documents
registration_applications ─1 surveys ─< survey_points
                                     ─< survey_photos
                                     ─1 survey_validations
registration_applications ─1 parcels                (created on approval)
parcels ─< parcel_boundaries
parcels ─< ownership_interests >─ persons
parcels ─< ownership_history
parcels ─< certificates ─< certificate_verifications
parcels ─< transfers
parcels ─< restrictions, encumbrances
certificates ─0..1 certificates                     (superseded_by_id self-reference)
```

---

## 4. Geometry columns and spatial indexes

| Table.column | Type | Index |
|---|---|---|
| `parcels.geometry` | `geometry(MultiPolygon, 4326)` | GiST |
| `surveys.captured_geometry` | `geometry(Polygon, 4326)` | GiST |
| `parcel_boundaries.point` | `geometry(Point, 4326)` | GiST |
| `survey_points.point` | `geometry(Point, 4326)` | GiST |
| `survey_photos.location` | `geometry(Point, 4326)` | GiST |
| `districts.boundary` | `geometry(MultiPolygon, 4326)` | GiST |
| `chiefdoms.boundary` | `geometry(MultiPolygon, 4326)` | GiST |
| `communities.centroid` | `geometry(Point, 4326)` | GiST |

Spatial predicates in use: `ST_IsValid`, `ST_IsValidReason`, `ST_MakeValid` (preview
only), `ST_Area`, `ST_Perimeter`, `ST_Intersects`, `ST_Overlaps`, `ST_Contains`,
`ST_Within`, `ST_Touches`, `ST_Equals`, `ST_Intersection`, `ST_DWithin`, `ST_Transform`.
Queries lead with `&&` so the GiST index is used before exact refinement.

---

## 5. Integrity constraints that carry business meaning

| Constraint | Purpose |
|---|---|
| `UNIQUE (parcel_id) WHERE is_current AND interest_type = 'FREEHOLD_SOLE'` | One current sole owner per parcel |
| `UNIQUE (parcel_id) WHERE status = 'ACTIVE'` on `certificates` | One active certificate per parcel |
| `UNIQUE (certificate_no)`, `UNIQUE (qr_token)` | Certificate lookup integrity |
| `UNIQUE (parcel_code)` on `parcels` | Stable public parcel reference |
| `UNIQUE (reference_no)` on `registration_applications`, `transfers` | Human-quotable references |
| `UNIQUE (client_survey_uuid)` on `surveys` | Offline sync idempotency |
| `CHECK (end_date IS NULL) = is_current` on `ownership_interests` | Current interests are open-ended |
| No UPDATE/DELETE grant on `audit_logs` for the app role | Append-only audit |

**Ownership invariant:** owner changes are never in-place updates. A transfer closes the
existing interest by setting `end_date` and `is_current = false`, then inserts a new
interest. Ownership rows are never deleted. Enforced by service logic and verified by
test (AC-33).

---

## 6. Prototype data safety

`persons.is_synthetic` defaults to true. The seed loader refuses to run unless the target
database's `institutions` reference data is flagged as prototype. PR1 must never contain
real personal data.
