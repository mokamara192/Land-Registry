# DATABASE — SL-DLRBVP PR1

**Status:** PR1-M3 relational/PostGIS foundation, PR1-M4 application metadata, PR1-M5 survey capture and PR1-M6 review/registration (`0009`) complete. PR1-M7 ledger anchoring (`0010`) complete. PR1-M8 certificates (`0011`): **PR1-M8 — COMPLETE**. PR1-M9 ownership transfers (`0012`): **PR1-M9 — COMPLETE** (§M9 at the end). PR1-M10 release validation: no schema change (§M10). PR2-M1 identity, organizations and jurisdiction (`0013`, §PR2-M1 at the end). PR2-M2 landholding groups and rights register (`0014`, §PR2-M2). PR2-M3 increment 1, survey QA gate and registered-parcel status protection (`0015`, §PR2-M3; committed in `14e4ebd`). PR2-M3 increment 2, legacy QA exceptions, resurvey cases, field evidence, parcel status history and boundary-correction proposals (`0016`, §PR2-M3 increment 2; committed in `e3e9d83`; PR2-M3 closed 2026-11-02). PR2-M4 migrations will start at `0017_pr2m4_*` (ADR-0023 A-18); M4-0 and M4-A add none. Head: `0016_pr2m3_resurvey_boundary` (`EXPECTED_SCHEMA_REVISION` in `app/db/schema.py`).
**Engine:** PostgreSQL 16 + PostGIS 3.x · **Migrations:** Alembic
**Decisions:** ADR-0002 (CRS and parcel MultiPolygon storage), ADR-0009 (national CRS deferred)

> **PROTOTYPE.** All geography, parcels, people, institutions, ownership interests and
> surveys seeded by M3 are synthetic demonstration data. They are not official boundaries,
> legally registered parcels, ownership records or evidence of title.

---

## 1. Migration and startup contract

The migration history is linear: `0001_m3_core_schema` builds a fresh M3 schema; the
additive `0002_adr0002_multipolygon` promotes a development database created by
the early M3 draft to the locked ADR-0002 MultiPolygon type. Fresh databases need no data
rewrite in revision 0002. Offline SQL generation intentionally emits no conditional
conversion: it cannot inspect `geometry_columns`; use online `alembic upgrade head` for an
existing early-M3 Polygon database. The API Docker image contains `alembic.ini`,
`migrations/`, `app/` and tests.

Compose runs two one-shots before the API starts:

1. `db-migrate` runs `python -m alembic upgrade head`;
2. `db-seed` runs `python -m app.db.seed`.

`db-seed` refuses a database without the `prototype_marker` established by
`infrastructure/docker/postgis/initdb/01-extensions.sql`, and is idempotent. Readiness has
an additional required `database_schema` check: it compares `alembic_version` to the
revision the running code expects. A stale database or stale image therefore cannot report
ready.

M4 adds `citizen_profiles` and M4 application/document/event/notification records by
Alembic revisions `0003_citizen_application_flow`, `0004_m4_community_guard` and
`0005_m4_legacy_reference_guard`. A draft may omit district, but cannot name a community
without a district. `0005` backfills an explicitly synthetic legacy submission snapshot and
advances the current-year reference sequence for databases that received an early M4 schema.
The M4 downgrade is intentionally unsupported: a generic reversal risks destruction of
private document/event history. This is a documented safe exception, not a manual schema
mutation.

## 2. Conventions

| Concern | M3 rule |
|---|---|
| Table / column names | plural `snake_case` tables, `snake_case` columns |
| Keys | `uuid`, PostgreSQL `gen_random_uuid()`; declared foreign keys |
| Time | `timestamptz`; mutable rows carry `created_at`, `updated_at` |
| Delete | disallowed for parcels, geometry versions, survey points, ownership interests and history; lifecycle/end-dating preserves history |
| Status / vocabulary | database `CHECK` constraints; legal tenure vocabulary remains **LEGAL / ADMINISTRATIVE VALIDATION REQUIRED** |
| Geometry | typed PostGIS geometry; no JSON/text columns for authoritative boundaries |
| Requests | Client never supplies authoritative area, perimeter, status, creator, measurement SRID, application owner, object key, bucket, hash or ETag. Clearable M4 draft fields use explicit `null`; omitted fields remain unchanged. |
| Geometry transport | GeoJSON WGS 84 only; request schemas forbid unknown fields |

## 3. CRS and measurement semantics

| Purpose | CRS / rule |
|---|---|
| Canonical storage | EPSG:4326 WGS 84 |
| Parcel geometry | `geometry(MultiPolygon, 4326)` (ADR-0002); validated single-part submissions are promoted with `ST_Multi` |
| Administrative boundary | `geometry(MultiPolygon, 4326)` |
| Survey point / community centroid | `geometry(Point, 4326)` |
| PR1 metric calculation | `ST_Area(ST_Transform(g, GIS_MEASUREMENT_SRID))` in square metres; `ST_Perimeter(...)` in metres |
| Default measurement CRS | EPSG:32628 (WGS 84 / UTM zone 28N) |

`app.gis.crs.resolve_measurement_crs()` is the **single CRS-resolution boundary**. No
business module hard-codes 32628. It intersects the configured longitude band with the
chosen WGS 84 UTM zone; a non-UTM or non-overlapping configuration fails startup.

The database trigger `sl_parcels_measure()` repeats the zone protection, evaluates the
centroid in WGS 84, and rejects a parcel outside the configured UTM zone rather than
silently measuring it in the wrong projection. PR1 never auto-switches to EPSG:32629.
Nationwide / multi-zone handling remains deferred under ADR-0009.

Area and perimeter are server/database computed `numeric(14,2)` square metres and
`numeric(12,2)` metres. They are never computed from EPSG:4326 degree units and client
values are overwritten by the trigger.

## 4. M3 entities and referential integrity

| Table | Purpose / principal constraints |
|---|---|
| `districts` | Code/name, optional synthetic or authoritative MultiPolygon boundary, active flag. Seeded: **WAU** Western Area Urban and **WAR** Western Area Rural, both `SYNTHETIC`. |
| `administrative_areas` | Neutral typed sub-district unit (`CHIEFDOM`, `WARD`, `OTHER`), self-referencing parent, same-district FK. Western Area hierarchy mapping is **LEGAL / ADMINISTRATIVE VALIDATION REQUIRED**; M3 invents no chiefdom fact. |
| `communities` | Localities beneath a district and optional neutral area; same-district composite FK, synthetic flag and Point centroid. |
| `persons`, `institutions` | Minimal parties for ownership only. `is_synthetic CHECK (is_synthetic)` prevents M3 prototype data from claiming to hold a real person/institution. No national ID, phone or address column exists. |
| `citizen_profiles` | Immutable Keycloak `sub` → synthetic `persons` projection; email/username/display name are not identity keys. |
| `registration_applications` | Citizen-owned draft/submitted application, immutable application reference, optimistic `version`, submitted applicant/contact snapshots and optional **provisional** Polygon only. |
| `application_documents` | Private opaque S3 metadata, actual content type/size/SHA-256/ETag, immutable versions and retryable removal status; no bytes in DB. Upload is bounded whole-file buffering at the configured 10 MiB prototype cap. |
| `application_events` | Append-only lifecycle evidence (draft/document/readiness/submission). |
| `application_notifications` | Lightweight internal `APPLICATION_SUBMITTED` acknowledgement; delivery channels deferred. |
| `parcels` | UUID, immutable `parcel_ref`, district/community, canonical MultiPolygon geometry (single-part submissions are promoted with `ST_Multi`), server-computed measurements, status, land-use and placeholder tenure, provenance. UUID, readable reference and future blockchain identifier are deliberately separate concepts. |
| `parcel_geometry_versions` | Append-only record of every geometry/measurement version. |
| `surveys` | Assignment/provenance, status, capture method, version/supersession, optional draft geometry. A survey is not an authoritative parcel. |
| `survey_points` | Ordered (`UNIQUE(survey_id, sequence)`) GNSS points, optional altitude/accuracy, stored Point generated from lat/lon. Points are immutable. |
| `ownership_interests` | Separate multi-party current/historical interests: one person **or** institution, fractional share, start/end dates and current flag. Never `parcels.owner_id`. |
| `ownership_history` | Database-written, append-only open/close event history. |

### Parcel geometry lifecycle

`survey_points` build `surveys.draft_geometry` as one `Polygon` in sequence order through
`sl_survey_draft_polygon()`. That draft is evidence and may be invalid; validation reports
the fact. A client submits one Polygon, and the database promotes it with `ST_Multi` for
the ADR-0002 canonical `parcels.geometry MultiPolygon` register column. The draft cannot
overwrite a parcel. M3 can create a `PROVISIONAL` parcel after validation;
registration/approval and registered-parcel creation belong to PR1-M6. A `REGISTERED`
parcel cannot be reshaped in place; later correction must supersede it and retain history.

### Ownership lifetime

M3 seeds sole, joint fractional, institutional and closed-then-current examples. Interests
can only be inserted or closed; they cannot be edited, deleted or reopened. The deferred
constraint trigger ensures current freehold shares for one parcel do not exceed 1. M9 will
provide the transfer workflow; M3 does not.

## 5. GIS validation and relationship semantics

`GisValidationService` orchestrates; **PostGIS is authoritative** for validity, centroid,
metric measurement, equality, containment, interior overlap and adjacency. The ordered
pipeline reports a machine-readable step result:

1. present; Polygon type; WGS 84 declaration; structural positions;
2. minimum distinct points; closed rings;
3. `ST_IsValid` and self-intersection reason; non-zero area;
4. configured zone-centroid guard;
5. area/perimeter in configured UTM CRS;
6. exact duplicate / near duplicate; interior overlap or boundary touch.

`ST_MakeValid` is used only to distinguish a collapsed zero-area invalid ring from other
invalid geometry; it is **never persisted or silently accepted**.

| Result | Meaning | Register consequence in M3 |
|---|---|---|
| `CLEAR` | no intersection | may create provisional parcel |
| `TOUCHING` | boundary contact only | allowed; reported as adjacency, not a legal neighbour finding |
| `OVERLAP` | interiors intersect | API refuses a new active parcel (409) |
| `CONTAINED` / `CONTAINS` | one interior lies in the other | API refuses active parcel (409) |
| `NEAR_DUPLICATE` | overlap IoU ≥ configured `GIS_NEAR_DUPLICATE_IOU` (default 0.98) | API refuses active parcel (409) |
| `DUPLICATE` | `ST_Equals` topological equality | API refuses active parcel (409) |

The API pre-check reports facts. The database trigger `parcels_no_interior_overlap` is the
race-safe final integrity backstop: it uses the GiST `&&` bounding-box predicate and
`ST_Relate(..., 'T********')`; an advisory transaction lock serialises competing writes.
Boundary touch is intentionally excluded. This prevents the register from holding two
active parcels with overlapping interiors without making a legal ownership decision.

## 6. Index strategy

| Index | Query it supports |
|---|---|
| GiST `parcels_geometry_gix` | candidate bounding-box filter before overlap, duplicate and adjacency refinement |
| GiST `surveys_draft_geometry_gix` | later survey-review spatial lookup |
| GiST `survey_points_point_gix` | point / capture lookup |
| GiST district, administrative-area boundaries and community centroid | containment/reference-geography lookup |
| `parcels_district_idx`, `parcels_community_idx` | scoped parcel queries |
| `surveys_status_idx`, `surveys_surveyor_status_idx`, application/parcel indexes | assignment and review queues |
| current ownership partial index | current ownership lookup without historical scan |
| application status index | upcoming M4 work queue |

The live-PostGIS suite executes `EXPLAIN` with `enable_seqscan=off` against the exact
`&&` + `ST_Relate` overlap shape and proves PostgreSQL can select
`parcels_geometry_gix`. It does not pretend a seven-parcel prototype dataset is a
production benchmark.

### M4 application and document indexes

| Index | Query it supports |
|---|---|
| `registration_applications_subject_status_idx` | Citizen-owned application list, newest first, without cross-user scan |
| `application_documents_application_active_idx` | Safe active-document completeness/listing lookup |
| `application_events_application_idx` | Application timeline/status history projection |
| `application_notifications_submission_once` | Idempotent submitted acknowledgement |

## 7. Synthetic seed data

`app.db.seed` creates 2 synthetic districts, 5 synthetic communities, 7 non-overlapping
parcels, 3 draft surveys, and ownership fixtures. WAU parcels include both edge and corner
touching relationships; WAR includes isolated examples. The three survey drafts are an
exact duplicate, a partial overlap and an allowed boundary touch, for the validation suite.

The seed is idempotent: subsequent runs add `0` records. It does not use, imply or ingest
an approved authoritative boundary dataset.

## 8. Verification

`tests/db/` uses a **real PostGIS server**, not mocks. For each session it creates a
separate scratch database, runs `alembic upgrade head`, wraps each test in a rolled-back
transaction, and drops the scratch database. It tests migration clean upgrade,
downgrade/upgrade round-trip, destructive-downgrade refusal, PostGIS versions/SRIDs,
geometry type/SRID constraints, GiST/relational indexes, measurement, zone guard,
invalid/self-intersecting/zero-area shapes, relationship classes, adjacency, survey point
integrity, ownership history, no real-person storage, and the spatial query plan.


### M5 survey capture and evidence

Alembic `0006_m5_surveyor_workflow` adds `capture_version` optimistic concurrency separate from immutable survey lineage, optional assignment instructions, `SUBMITTED_FOR_REVIEW` as the only M5 terminal state, `client_point_uuid` point idempotency, append-only per-survey idempotency records, and private `survey_photos` metadata. Forward-only `0008_m5_photo_idempotency` extends the append-only record with `PHOTO_UPLOAD` and its persisted photo result, so an identical evidence retry with the same key replays one stored photo rather than creating a second object or advancing capture version again. Survey points and evidence metadata remain immutable; submitted surveys reject subsequent mutation in database triggers. `survey_photos` records opaque `SURVEY_PHOTOS` object keys, actual content type, byte count, SHA-256, ETag and a retained removal lifecycle; no object bytes reside in PostgreSQL.

### M6 officer review and prototype registration

Forward-only Alembic `0009_m6_officer_registration` (downgrade refuses: decisions,
registered parcels, ownership and audit must be retained). It extends existing structures
where they already fit (spec §11) and adds three tables only where nothing equivalent
existed.

| Change | Purpose / principal constraints |
|---|---|
| `registration_applications` | Status CHECK widened to `UNDER_REVIEW`, `SURVEY_CORRECTION_REQUESTED`, `SURVEY_ACCEPTED`, `REGISTERED`, `REJECTED`; `registered_parcel_id` (unique, `REGISTERED` ⇔ non-null); submission snapshot required in every post-submission state. `sl_application_guard` replaced: post-submission rows may change only `status`, `version`, `updated_at`, `registered_parcel_id`, and only along the review matrix (`PR1-M6-WORKFLOW.md`) |
| `application_documents` | Parent guard now freezes documents in **every** non-editable state, not only `SUBMITTED` |
| `surveys` | `CORRECTION_REQUESTED` state; decided ⇒ submitted; one `ACCEPTED` survey per application; one successor per survey. `sl_surveys_m5_guard` allows `SUBMITTED_FOR_REVIEW` → decision only with a matching `survey_reviews` row at the same capture version; decided surveys are final |
| `survey_reviews` (new) | One append-only decision per survey revision. `ACCEPTED` ⇔ `accepted_geometry` (valid, copied in SQL from `draft_geometry`) with area/perimeter/SRID; reason required for reject/correction; successor only for correction; idempotency key + request SHA-256 |
| `registration_decisions` (new) | One append-only decision per application. `APPROVED` requires review, survey, parcel, interest type and final validation report; `REJECTED` forbids parcel/interest and requires a reason |
| `parcels` | `registered_at`, `registered_by_subject` (both or neither), `ledger_status` CHECK = `NOT_ANCHORED` only (widened by M7 `0010`, below); unique `registration_application_id` and `source_survey_id`; `parcels_06_registration_guard` makes registration provenance immutable without rewriting the M3 guard |
| `ownership_interests` | `registration_decision_id` (only for `INITIAL_REGISTRATION`), immutable through the interest guard |
| `application_events` | Extended (not duplicated) with `from_status`, `to_status`, `actor_capability`, `reason`, `survey_id`, `parcel_id`, `txid`; deferred constraint trigger `registration_applications_history_required` refuses a post-submission status change with no matching transition row in the same transaction (ADR-0014) |
| `audit_events` (new) | Append-only officer audit, no foreign keys so denials of guessed ids are kept; bounded details (ADR-0014) |
| `application_events_type`, `application_notifications_type` | Widened for the review events and `SURVEY_CORRECTION_REQUESTED`, `APPLICATION_REJECTED`, `REGISTRATION_COMPLETED` notifications |

Verification: fresh → head (`test_migrations`), populated M4/M5 data upgraded to 0009
(`test_m6_upgrade`), guard and integrity tests (`test_m6_review_constraints`), seed cases
(`test_m6_seed`). The live development database was backed up with `pg_dump` and upgraded
`0008 → 0009`; the record is in `PR1-M6-COMPLETION.md`.

### M6 seed cases

`app.db.seed` adds six synthetic review cases once (sentinel `APP-2026-996001`), each
reached through the guarded transitions with its history rows:

| Reference | State | Use |
|---|---|---|
| `APP-2026-996001` | `UNDER_REVIEW`, survey `SUBMITTED_FOR_REVIEW` | accept / correct / reject demo |
| `APP-2026-996002` | `SURVEY_ACCEPTED` | approve-registration demo |
| `APP-2026-996003` | `UNDER_REVIEW`, survey `REJECTED` | rejected evidence retained |
| `APP-2026-996004` | `SURVEY_CORRECTION_REQUESTED`, revision 2 `ASSIGNED` | correction lineage |
| `APP-2026-996005` | `REGISTERED`, parcel `SL-WAU-996005`, one 1/1 interest | registered prototype record |
| `APP-2026-996006` | `SURVEY_ACCEPTED`, boundary overlaps `SL-WAU-996005` | registration-time conflict refusal |

Seed documents are metadata only (no stored object), seeded validation reports say
`NOT_EVALUATED`, and seeded decisions have no `audit_events` rows.

### M7 ledger anchoring

Forward-only Alembic `0010_m7_fabric_anchoring` (downgrade refuses: snapshots and the
attempt log are evidence of real ledger transactions). Additive; **no backfill** — the
anchor worker creates snapshots for existing `REGISTERED` parcels.

| Change | Purpose / principal constraints |
|---|---|
| `registration_anchors` (new) | One immutable anchoring snapshot per registration decision plus its delivery state. Unique `anchor_key` (`'reg:v1:' ‖ decision`), unique decision, one `INITIAL_REGISTRATION` per parcel. `canonical_payload`, `ownership_state_canonical`, `payload_sha256`, `geometry_sha256`, `ownership_state_sha256`, `ledger_input` (exact chaincode argument), channel/chaincode/function. CHECKs recompute both document hashes in SQL. Status `PENDING`/`SUBMITTED`/`ANCHORED`/`FAILED_RETRYABLE`/`FAILED_PERMANENT`; `ANCHORED` ⇒ 64-hex `fabric_tx_id` and `confirmed_at`. Scheduling: `attempt_count`, `next_attempt_at`, lease `locked_until`/`locked_by` (paired). Ledger facts: `fabric_tx_id`, `block_number`, `ledger_tx_timestamp`, `submitted_at`, `confirmed_at`. Diagnostics: `last_error_class` (shape-checked), `last_error_detail` (≤ 500), `correlation_id`, `requested_by_subject`, `version` |
| `sl_registration_anchors_insert_guard` | A snapshot needs an `APPROVED` decision for that parcel and application, a `REGISTERED` parcel with `registered_at`; it starts `PENDING` with no attempts |
| `sl_registration_anchors_guard` | Snapshot columns immutable; transition matrix (`docs/blockchain/M7-WORKFLOW.md` §3); `ANCHORED` terminal (only a missing block number may be filled); attempt count never decreases; no delete |
| `blockchain_transactions` (new) | Append-only attempt log: one row per `RECONCILE`/`SUBMIT` per attempt (`UNIQUE (anchor_id, attempt_no, operation)`), worker id, correlation id; outcome `COMMITTED`, `ALREADY_ANCHORED`, `FOUND_ON_LEDGER`, `NOT_ON_LEDGER`, `CONFLICT`, `FAILED`, `ABANDONED` written exactly once with tx ID, block, validation code, error class / submitted flag / detail |
| `parcels.ledger_status` | CHECK widened to the six states; `parcels_ledger_requires_registration`; trigger `parcels_07_ledger_guard`: the value must mirror the anchor record's status, never returns to `NOT_ANCHORED`, `ANCHORED` final |
| `audit_events.resource_type` | Adds `REGISTRATION_ANCHOR`, `BLOCKCHAIN` |

Indexes: `registration_anchors_work_idx` (`next_attempt_at` WHERE status due) for the
worker claim; `registration_anchors_status_idx`; `blockchain_transactions_anchor_idx`,
`blockchain_transactions_open_idx`.

Verification: `tests/db/test_m7_anchoring.py` (guards, state machine with a test-only
ledger double, verification results, no M8/M9 side effects, populated `0009 → head`
upgrade), `tests/db/test_migrations.py` (fresh → head), and the real-Fabric suites in
`tests/integration/`. The live development database was upgraded `0009 → 0010` on
2026-10-24; the worker then discovered and anchored its 9 registered parcels.

### M8 prototype certificates

Forward-only Alembic `0011_m8_certificates` (revises `0010_m7_fabric_anchoring`; downgrade
refuses: issued certificates, their ledger commitments, history and the public verification
log must be retained). Additive: nothing from M3–M7 is dropped, rewritten or backfilled, and
no certificate is created by the migration. Readiness and the anchor worker expect
`EXPECTED_SCHEMA_REVISION = "0011_m8_certificates"`; the worker idles until the database is
at that revision. Specification: `docs/prototype/CERTIFICATE-SPECIFICATION.md`.

| Change | Purpose / principal constraints |
|---|---|
| `certificates` (new) | One immutable snapshot per issuance. Unique `certificate_number` (`^SLP-[0-9]{4}-XXXX-XXXX$`, Crockford base32), unique `public_verification_id` (32 URL-safe chars), unique `(parcel_id, idempotency_key)`. Schema CHECKs: `certificate_schema = 'sl-dlrbvp/certificate-anchor/v1'`, `snapshot_schema = 'sl-dlrbvp/certificate-snapshot/v1'`, `issuance_context = 'INITIAL_REGISTRATION'` (M9 widens). FKs to parcel, decision, application and registration anchor (`ON DELETE RESTRICT`). `snapshot_sha256` recomputed in SQL from `snapshot_canonical` (≤ 16 000 chars). Write-once artefact: `pdf_object_key` (`certificates/YYYY/MM/DD/<uuid>.pdf`), `pdf_sha256`, `pdf_size_bytes` (1..5 242 880), `pdf_etag`, `pdf_stored_at` — set together or not at all. Status `PREPARING`/`PENDING_ANCHOR`/`ISSUED`/`REVOKED`/`SUPERSEDED`/`FAILED` with shape CHECKs (`ISSUED`+ ⇒ `issued_at`; `REVOKED` ⇔ `revoked_at`, `revoked_by_subject`, reason code and reason text 1..2000; `SUPERSEDED` ⇔ `superseded_at`; `FAILED` ⇔ `failed_at`). Revocation reason codes `ISSUED_IN_ERROR`, `DATA_CORRECTION_REQUIRED`, `FRAUD_SUSPECTED`, `SYNTHETIC_TEST` |
| `certificates_live_per_parcel` | Partial unique index: at most one `PREPARING`/`PENDING_ANCHOR`/`ISSUED` certificate per parcel |
| `sl_certificates_insert_guard` | Insert only for an `ANCHORED` registration anchor of a `REGISTERED`, `ledger_status = 'ANCHORED'` parcel with an `APPROVED` decision, matching parcel/decision/application/ownership-state reference; a new row starts `PREPARING` with no artefact or lifecycle facts |
| `sl_certificates_guard` | Snapshot and identity columns immutable; artefact written once, only on `PREPARING → PENDING_ANCHOR`; lifecycle facts written once; transitions `PREPARING → PENDING_ANCHOR | FAILED`, `PENDING_ANCHOR → ISSUED | FAILED`, `ISSUED → REVOKED | SUPERSEDED`; `REVOKED`/`SUPERSEDED`/`FAILED` final; `ISSUED` only with an `ANCHORED` ISSUE commitment carrying a `fabric_tx_id`; no delete |
| `certificate_ledger_events` (new) | Ledger commitments and delivery state, mirroring `registration_anchors`. `UNIQUE (certificate_id, event_kind)`, kind `ISSUE` (`IssueCertificate`) or `REVOKE` (`RevokeCertificate`), `ledger_key = 'cert:v1:' ‖ certificate_id`, `ledger_input` (exact chaincode argument, ≤ 4096) with SQL-recomputed SHA-256, same status set, lease, attempt and ledger-fact columns as M7 |
| `sl_certificate_ledger_events_insert_guard` / `_guard` | ISSUE needs a `PENDING_ANCHOR` certificate, REVOKE a `REVOKED` one; starts `PENDING` with no attempts. Commitment content immutable; `ANCHORED` final; transition matrix as M7 plus `FAILED_PERMANENT → PENDING` (explicit retry); attempt count never decreases; no delete |
| `blockchain_transactions` (generalised) | `anchor_id` now nullable; new `certificate_event_id` FK; CHECK `num_nonnulls(anchor_id, certificate_event_id) = 1`; unique `(certificate_event_id, attempt_no, operation)`; `sl_blockchain_transactions_guard` replaced to freeze the new column too. One attempt log for both kinds of commitment |
| `certificate_events` (new) | Append-only history: `PREPARED`, `PDF_GENERATED`, `ANCHOR_REQUESTED`, `ANCHOR_RETRY_REQUESTED`, `ISSUED`, `ISSUE_FAILED`, `VERIFICATION_MISMATCH`, `REVOKED`, `REVOCATION_ANCHORED`, `SUPERSEDED`; bounded `details` (≤ 4000) |
| `certificate_verifications` (new) | Append-only public verification log (ADR-0010): `lookup_type` (`PUBLIC_REFERENCE`, `CERTIFICATE_NUMBER`, `PDF_CHECK`), keyed-HMAC `lookup_hash` and `client_hash` only (no raw IP or lookup value), optional certificate FK, `public_result` (incl. `MATCH`, `MISMATCH`, `RATE_LIMITED`), `internal_result` |
| `audit_events.resource_type` | Adds `CERTIFICATE` |

Indexes: `certificates_parcel_idx`, `certificates_status_idx`,
`certificate_ledger_events_work_idx` (`next_attempt_at` WHERE status due) for the worker
claim, `certificate_ledger_events_status_idx`, `blockchain_transactions_certificate_idx`,
`certificate_verifications_time_idx`, `certificate_verifications_certificate_idx`.

Tests: `tests/db/test_m8_certificates.py` (eligibility, issuance, idempotency and
concurrency, verification and tamper detection, revocation, database guards, no M9 side
effects, populated `0010 → 0011` upgrade preserving anchors). Results will be recorded in
`PR1-M8-COMPLETION.md`; take a `pg_dump` backup before upgrading a live development
database (`docs/development/SETUP.md`).

## M9. Ownership transfers — migration `0012_m9_ownership_transfers`

> PROTOTYPE records; a transfer is not a legal conveyance (LEGAL VALIDATION REQUIRED).
> ADR-0017 (Accepted). Downgrade is refused, as for 0009–0011.

| Table / change | Purpose / principal constraints |
|---|---|
| `citizen_profiles.transfer_recipient_ref` | `NOT NULL DEFAULT sl_new_recipient_ref()` (pgcrypto, 60 random bits, Crockford `RCP-XXXX-XXXX-XXXX`); UNIQUE; shape CHECK; immutable (`citizen_profiles_recipient_ref_guard`). Backfilled for existing profiles |
| `ownership_transfers` | One request: `transfer_ref` `TRF-YYYY-XXXX-XXXX`, `from_interest_id`/`from_person_id`, `expected_ownership_state_ref`, `to_person_id`/`to_recipient_ref`, `to_ownership_state_ref = 'osr:v1:'‖id`, `interest_type = FREEHOLD_SOLE`, share 1/1, `notes` ≤ 1000, immutable `request_canonical` + `request_sha256`, idempotency key + fingerprint, `status`, review/cancel/approval facts, `to_interest_id`, `superseded_certificate_id`, `version`. Partial unique indexes: one SUBMITTED/UNDER_REVIEW per parcel; one APPROVED per source interest; `to_interest_id` unique. Insert guard (SUBMITTED only, from the current sole interest of a REGISTERED parcel) and update guard (state machine, frozen terminal states, APPROVED/REJECTED preconditions, `version` + 1) |
| `ownership_transfer_decisions` | Append-only, one per transfer; `registration_check`, `previous_transfer_check`; APPROVED cannot carry MISMATCH / ANCHOR_NOT_FOUND / NOT_ANCHORED |
| `ownership_transfer_events` | Append-only workflow history (see `docs/prototype/TRANSFER-STATE-MACHINE.md`) |
| `ownership_interests` | + `transfer_id`, `closed_by_transfer_id`, `end_reason` (`TRANSFER`/`CORRECTION`/`SEED`); CHECKs `transfer_source`, `closed_by_transfer_shape`; unique per transfer; `ownership_interests_transfer_guard` (the M3/M6 guard is unchanged). See `OWNERSHIP-HISTORY.md` |
| `transfer_anchors` | Hash-only anchoring snapshot: key `xfer:v1:<transfer_id>` (derived CHECK), schema `sl-dlrbvp/transfer-anchor/v1`, function `AnchorOwnershipTransfer`, payload / ownership-state / ledger-input hash CHECKs, delivery state machine as `registration_anchors`; insert requires an APPROVED transfer; never deleted |
| `blockchain_transactions` | + `transfer_anchor_id`; `one_subject` now covers registration anchor, certificate ledger event or transfer anchor; guard redefined |
| `certificates` | + `transfer_id`, `supersedes_certificate_id`; `issuance_context IN (INITIAL_REGISTRATION, TRANSFER)`; snapshot schema v1 for INITIAL, v2 for TRANSFER; `certificates_one_successor`; insert guard: a TRANSFER certificate needs an APPROVED transfer whose anchor is ANCHORED, the current transfer-created interest and the matching state ref; update guard: `ISSUED → SUPERSEDED` only for an APPROVED transfer naming the certificate, and one successor-link write to an ISSUED replacement that names it |
| `certificate_events` / `audit_events` | + `SUCCESSOR_LINKED`; resource type `OWNERSHIP_TRANSFER` |

Validated on scratch databases before the live upgrade (`tests/db/test_m9_transfers.py`):
fresh → head; 0012 downgrade refused; populated 0011 → head preserving counts and the rows
of `ownership_interests`, `ownership_history` and `registration_anchors`, with every profile
given a unique, well-formed recipient ref. Live development upgrade 0011 → 0012
(2026-10-24): `pg_dump -Fc` backup first; every pre-existing count unchanged; 4/4 profiles
received distinct refs (record in `PR1-M9-COMPLETION.md`).

## M10. Release validation (PR1-RC1) — no schema change

PR1-M10 adds **no migration**; the head stays `0012_m9_ownership_transfers`.

| Proof | Tool | Result recorded in |
|---|---|---|
| Fresh database base → head, schema inventory (extensions, indexes incl. GiST, constraints, triggers, geometry columns), seed twice (idempotent), API readiness on it, downgrade refused | harness on scratch databases | `PR1-M10-COMPLETION.md` §3 |
| Upgrade `0011` (seeded) → `0012` with identical row counts | harness on a scratch database; `tests/db/test_m9_transfers.py` populated upgrade | `PR1-M10-COMPLETION.md` §3 |
| Impossible-state check (30 invariants across ownership, certificates, transfers, anchors, attempts, geometry and audit) | `python -m app.ops.integrity_check` (read-only transaction) | `PR1-M10-COMPLETION.md` §5 |
| Backup (`pg_dump -Fc`, manifest with SHA-256, Alembic revision, per-table row count and content fingerprint) and restore into a separate database, compared table by table | `infrastructure/scripts/db_backup.py` | `PR1-M10-COMPLETION.md` §4 |

`db_backup.py` runs every PostgreSQL command inside the `postgis` container (its own
user and database from the container environment), refuses to write a dump inside the
repository and refuses to restore over the live database unless explicitly asked (demo
reset, `DEMO-GUIDE.md` §6). Dumps are development artefacts and are never committed.

## PR2-M1. Identity, organizations and jurisdiction — migration `0013_pr2m1_identity_access`

> PROTOTYPE. Organizations, accounts, memberships and jurisdictions are synthetic. Which
> real office may exercise which power: **LEGAL VALIDATION REQUIRED**. Decisions: ADR-0018,
> ADR-0019 (Accepted with PR2-M1 clarifications) and the PR2-M1 part of ADR-0029.

Forward-only Alembic `0013_pr2m1_identity_access` (file
`0013_pr2m1_identity_access.py`, revises `0012_m9_ownership_transfers`). Additive: no PR1
table is rewritten and no PR1 row changes. Downgrade is refused (membership, scope and
grant history and the audit context are evidence), as for `0009`–`0012`. The revision id
is kept within `alembic_version`'s `varchar(32)`.

| Table | Purpose / principal rules |
|---|---|
| `organizations` | `NATIONAL_REGISTRY` (no district), `DISTRICT_LAND_OFFICE` (exactly one district), three types reserved for later milestones. Code, type and district immutable; never deleted; `is_synthetic` must be true. Seeded by `app.db.seed` (`SLP-NR`, `SLP-DLO-WAU`, `SLP-DLO-WAR`). |
| `user_accounts` | One row per Keycloak subject (`keycloak_subject` unique, immutable). Created on the first authenticated request (`app.authz.loader`) or by `app.ops.identity_seed`. `account_status` `ACTIVE`/`DISABLED`; a status change must record when, by whom and why (trigger + CHECK). Never deleted. `version` for optimistic concurrency of status changes. |
| `user_memberships` | user × organization × role. Roles `surveyor`, `land_officer`, `district_admin`, `legal_finance_compliance`, `national_admin` (citizens hold none). Role must suit the organization type (trigger: `national_admin` → national registry; `district_admin`/`land_officer`/`surveyor` → district office; LFC → either). One active row per (user, organization, role). Only change: `ACTIVE → ENDED` with end facts; never edited, reopened or deleted. |
| `membership_scopes` | Jurisdiction of a membership: `NATIONAL`, `DISTRICT`, `ADMIN_AREA`, `COMMUNITY` with exactly the matching references (CHECK). Composite FKs force an area or community to lie in the scope's district. A district office cannot hold national scope or another district (trigger). Requires an active membership. Only change: `ACTIVE → REVOKED`. |
| `membership_permission_grants` | Optional `resource:action` permission on an active membership. Shape CHECK only: the role ceiling lives in code (`app.services.authorization.ROLE_GRANTABLE`) and is enforced when written and when read (a stored grant outside the ceiling is inert). Only change: `ACTIVE → REVOKED`. |
| `audit_events` (altered) | Nullable `actor_user_id`, `actor_organization_id`, `actor_permission` (shape CHECK), `jurisdiction_district_id`, `previous_state`, `new_state` (each ≤ 4000 chars); indexes `audit_events_occurred_idx` (occurred_at DESC, id) and `audit_events_district_idx`; resource types gain `USER_ACCOUNT`, `USER_MEMBERSHIP`, `MEMBERSHIP_SCOPE`, `PERMISSION_GRANT`, `ORGANIZATION`, `AUDIT_LOG`, `REPORT`. Append-only exactly as before; PR1 rows untouched. |

Jurisdiction of a resource is **derived**, never stored again: an application by
`registration_applications.district_id`/`community_id`; a parcel by `parcels.district_id`/
`community_id`; the administrative area through `communities.administrative_area_id`. No
column was added to PR1 business tables. A resource with no district is national-only.
List and count queries apply the caller's scope inside SQL (`app.authz.context.scope_sql`,
static SQL with bound arrays), never as a post-filter.

Seeding: `app.db.seed` creates the three organizations (idempotent). Accounts,
memberships, scopes and grants need Keycloak subjects, so the compose one-shot
`identity-seed` (`python -m app.ops.identity_seed`, after `keycloak-init`) creates them
from `app/db/identity_fixtures.py`; it only adds what is missing and never ends or revokes
anything.

Verification: `tests/db/test_pr2m1_identity.py` (role/organization rule, district-office
scope rule, scope shape and same-district FKs, end/revoke-only history, no deletes,
status-change facts, audit columns and resource types, downgrade refusal, populated
`0012 → 0013` upgrade with identical PR1 row counts). The live dev database was backed up
(`pg_dump -Fc`) before its upgrade; before/after counts are in `PR2-M1-COMPLETION.md`.

## PR2-M2. Landholding groups and the rights register — migration `0014_pr2m2_land_rights`

> PROTOTYPE. Groups and rights are synthetic. The legal definition of family and community
> land, membership, representative authority, consent, right types, priority between
> rights and encumbrances, mortgage/lien and easement effects and the legal force of a
> restriction: **LEGAL VALIDATION REQUIRED**. Decisions: ADR-0020 (Accepted within its
> PR2-M2 boundaries), ADR-0021 (Accepted, Option A) and the PR2-M2 slice of ADR-0029.

Forward-only Alembic `0014_pr2m2_land_rights` (revises `0013_pr2m1_identity_access`; id
within `varchar(32)`). Downgrade is refused (rights history is evidence). **No PR1 row is
inserted, updated or deleted.** On PR1 tables the migration adds exactly one trigger
(`ownership_interests_sync_land_right`) and widens the `audit_events_resource_type` CHECK;
no column is added to `parcels` or `ownership_interests`.

| Table | Purpose / principal rules |
|---|---|
| `landholding_classifications` | Reference data: `INDIVIDUAL`, `FAMILY`, `COMMUNITY`, `STATE_PUBLIC` (parcels) and `FAMILY`, `COMMUNITY`, `OTHER_GROUP` (groups). `legal_effect_note` defaults to LEGAL VALIDATION REQUIRED. Code immutable; never deleted. Descriptive only. |
| `right_types` | Reference data: `OWNERSHIP` (PR1 mirror only), `FAMILY_COMMUNITY_OWNERSHIP` (group holder, share), `OCCUPANCY_USE`, `LEASEHOLD`, `EASEMENT` (placeholder), `RESTRICTION`, `COURT_RESTRICTION` (placeholder), `ADMINISTRATIVE_RESTRICTION`, `ENCUMBRANCE` (placeholder), `MORTGAGE_LIEN` (placeholder). `holder_rule` PARTY / GROUP / ANY / OPTIONAL; `is_restriction` ⇔ category RESTRICTION/ENCUMBRANCE/MORTGAGE_LIEN; shares only for ownership categories. Code and semantics immutable; never deleted. |
| `landholding_groups` | `group_ref` `LHG-YYYY-NNNNNN` (sequence), name, classification (must apply to groups — trigger), district (FK) and optional community (same-district composite FK), status `ACTIVE` (only `ACTIVE → INACTIVE` with reason; no route uses it), evidence reference / note, `is_synthetic` true. Never edited or deleted. |
| `landholding_group_members` | group × person × descriptive category (`MEMBER`, `HOUSEHOLD_HEAD`, `ELDER`, `OTHER`), start / end date, evidence, end facts. One `ACTIVE` row per (group, person) (partial unique index). Only `ACTIVE → ENDED`; never edited, reopened or deleted (trigger `sl_group_party_guard`). Requires an ACTIVE group. |
| `landholding_group_representatives` | As members, category `PRIMARY` / `ALTERNATE`; at most one ACTIVE PRIMARY per group and one ACTIVE row per (group, person). A replacement ends the old row and inserts the new one. |
| `group_consent_records` | Append-only (`sl_forbid_mutation`) consent / acknowledgment EVIDENCE: subject (`LAND_RIGHT`, `PARCEL`, `GROUP_ADMINISTRATION`, `OTHER` with exactly the matching reference), respondent (member XOR representative, composite FK forces the same group, must be ACTIVE — trigger), response `ACKNOWLEDGED` / `CONSENTED` / `DECLINED`, date, evidence, note. No threshold, quorum or outcome column. |
| `land_rights` | The register. `right_ref` `LR-NNNNNNNN`; parcel; right type; holder: `holder_type` NULL with no reference, or exactly the reference of PERSON / INSTITUTION / LANDHOLDING_GROUP (`land_rights_holder_shape` CHECK) and the type's holder rule (trigger); status `ACTIVE`, `ENDED` (rights) or `RELEASED` (restrictions), only from ACTIVE, with end date / time / actor / reason (CHECK); effective dates; share (bounds CHECK; required exactly when the type allows one — trigger); `origin` `PR1_BACKFILL` / `PR1_SYNC` / `RIGHTS_REGISTER`. **PR1 link:** `right_type_code = 'OWNERSHIP'` ⇔ `source_ownership_interest_id` set (CHECK), unique per interest (partial unique index), and the row must equal its PR1 interest in parcel, holder, interest type, share, dates and current/ended state (trigger), and can end only after its interest has closed. A register entry (non-PR1) needs a REGISTERED parcel and an ACTIVE holder group. `land_rights_ownership_share_total` (deferred) refuses ownership-category shares above the whole, counting PR1 freehold mirrors; it never fires on a PR1 write. Never edited or deleted. Jurisdiction is derived from the parcel. |
| `land_right_events` | Append-only right history written by the database (`land_rights_record_event`): `CREATED`, `ENDED`, `RELEASED`, with effective date, `occurred_at` (backfilled PR1 interests keep their PR1 times), `recorded_at`, actor, origin and reason. Composite FK `(land_right_id, parcel_id)`. |
| `restriction_details` | Append-only facts of a restriction right: basis (`COURT`, `ADMINISTRATIVE`, `MORTGAGE_LIEN`, `GOVERNMENT_NOTICE`, `OTHER`), source authority and reference, optional affected right (composite FK forces the same parcel; must be an ACTIVE non-restriction — trigger), optional expiry date (not acted on), **`enforcement = 'RECORDED_ONLY'` (CHECK)**. A restriction right without details fails at commit (deferred trigger). |
| `parcel_landholding_classifications` | The parcel's landholding classification as a historised record (one ACTIVE per parcel; only `ACTIVE → ENDED`), so no PR1 parcel row is updated. |
| `audit_events` (altered) | Resource types gain `LANDHOLDING_GROUP`, `GROUP_MEMBER`, `GROUP_REPRESENTATIVE`, `GROUP_CONSENT`, `LAND_RIGHT`, `RESTRICTION`, `PARCEL_CLASSIFICATION`. |

**Backfill and sync.** The migration inserts one `OWNERSHIP` right per existing
`ownership_interests` row (current → ACTIVE, closed → ENDED with the PR1 end date, closer
and reason; origin `PR1_BACKFILL`; CREATED and, where closed, ENDED events). Afterwards
`ownership_interests_sync_land_right` (AFTER INSERT, and AFTER UPDATE when an interest
closes) opens or ends the linked right inside the same PR1 transaction (registration
approval, transfer approval, seed), origin `PR1_SYNC`; if the linked right is missing the
PR1 write fails rather than diverging. PR1 service code, anchors and certificate snapshots
are unchanged. `python -m app.ops.land_rights_reconcile` re-verifies the pair read-only;
`--apply` only adds a missing link (idempotent) and never edits an existing right.

**Integrity** (`app.ops.integrity_check.LAND_RIGHTS_CHECKS`, 14 invariants added to the 30):
interest without link, OWNERSHIP without PR1 source, duplicate link, parcel / holder /
status-and-date / share mismatch, holder-type combination, right without exactly one
CREATED event, end event count, restriction relations (details, same parcel, affected
right, RECORDED_ONLY), more than one ACTIVE PRIMARY representative, duplicate ACTIVE
member, register entry or group without its creation audit event.

Verification: `tests/db/test_pr2m2_land_rights.py` (clean install, reference data, triggers,
no PR1 column change, refused downgrade, seeded `0013 → 0014` upgrade with identical PR1
row fingerprints and a complete, consistent backfill, sync on close, linked-right guard,
reconciliation idempotency, holder exclusivity and rules, share rule and total, register
lifecycle and append-only history, restrictions, groups, members, representatives,
consent, classification, invariants reporting divergence). Live upgrade evidence:
`PR2-M2-COMPLETION.md`.

## PR2-M3. Survey QA gate and registered-parcel status protection — migration `0015_pr2m3_survey_qa` (increment 1)

> PROTOTYPE. QA reviews are synthetic. Who may QA or certify a survey, the QA tolerances
> and the legal effect of survey acceptance or of a parcel state: **LEGAL VALIDATION
> REQUIRED**. Decisions: ADR-0022 (Accepted, Option A) clarifications C-4 and C-5, OI-4,
> OI-5 and OI-6. Increment 1 of PR2-M3 only: field-evidence tables, parcel status
> history and boundary-correction proposals are later increments and are not in `0015`.

Forward-only Alembic `0015_pr2m3_survey_qa` (revises `0014_pr2m2_land_rights`; id within
`varchar(32)`). Downgrade is refused (QA history is evidence). **No existing row is
updated or deleted**: the migration inserts one cut-over row and the `PR1_PRE_QA`
markers, and changes only constraints and trigger functions. `parcel_geometry_versions`
is not touched.

| Table / object | Purpose / principal rules |
|---|---|
| `survey_qa_gate_cutovers` (new) | One append-only row: `revision = '0015_pr2m3_survey_qa'` (CHECK) and `cutover_at = clock_timestamp()` when the migration ran. The L-4 reference instant. |
| `survey_qa_reviews` (new) | Append-only technical QA decisions: survey, `survey_capture_version` and `survey_revision` (must be current), `decision` `APPROVED` / `RETURNED`, `certified` (only with APPROVED), `checks` (jsonb document of the checks run), `reviewed_geometry_sha256` (SHA-256 of `ST_AsEWKB(draft_geometry, 'NDR')`, set by the guard), reason (required for RETURNED), comment, successor survey (exactly for RETURNED, unique), reviewer subject, `reviewed_at` (guard), idempotency key + request SHA-256. One review per (survey, capture version). Insert guard `sl_survey_qa_reviews_guard`: the survey must be `QA_IN_REVIEW` with a boundary, and **the reviewer must not be `surveys.assigned_surveyor_subject` (SoD-2, SQLSTATE 42501)**. Not a maker-checker approval. |
| `survey_legacy_qa_classifications` (new) | Additive OI-4 marker, append-only: one `PR1_PRE_QA` row per survey ("Accepted under PR1 (pre-QA)"), naming its ACCEPTED `survey_reviews` row and the cut-over. The insert guard accepts a row only if the survey passes **L-1** (an ACCEPTED review exists), **L-2** (its capture version equals the survey's), **L-3** (`accepted_geometry` not null) and **L-4** (`decided_at` before the cut-over); otherwise SQLSTATE 23514. Back-filled once by the migration. Never a QA approval and never stored as a QA review. |
| `surveys` (constraints, guard) | `surveys_status` gains `QA_IN_REVIEW`, `QA_RETURNED`, `QA_APPROVED`; `surveys_qa_has_submission` requires `submitted_at` for them. `sl_surveys_m5_guard` (rewritten): `SUBMITTED_FOR_REVIEW → QA_IN_REVIEW`; `QA_IN_REVIEW → QA_APPROVED / QA_RETURNED` only with the matching QA review for the capture version; `ACCEPTED` only from `QA_APPROVED` and only with an APPROVED QA review for the capture version; `REJECTED` / `CORRECTION_REQUESTED` from `SUBMITTED_FOR_REVIEW` or `QA_APPROVED` with the matching `survey_reviews` row; `QA_RETURNED` is final (the return opens a successor revision). The submitted-survey immutability rule now also covers the QA states. |
| `survey_photos` (guard) | `sl_survey_photo_guard` also freezes evidence while the survey is in a QA state. |
| `registration_decisions` (trigger) | `registration_decisions_qa_basis`: an APPROVED decision needs its survey to have an APPROVED QA review for its capture version or a `PR1_PRE_QA` marker. Defence in depth for the service check (`survey_qa_required`). |
| `parcels` (guard) | `sl_parcels_guard` (C-5, OI-6) now refuses **any** stored-status change away from `REGISTERED`, whether the registration anchor is confirmed or pending. The reshape refusal is unchanged and there is no bypass (C-2). |
| `audit_events` (altered) | Resource types gain `SURVEY_QA`. |

**Migration report.** The migration emits a `NOTICE` with the counts; the same report,
with each exception and its handling, is `python -m app.ops.survey_qa_report [--json PATH]`
(read-only; exit 0 when the seven QA invariants hold). An ACCEPTED survey failing L-1..L-4
keeps its stored status (never remapped). If unregistered, registration is refused until
an explicit QA path exists; if registered, it is listed for review only and its parcel,
geometry and anchor are untouched. **Not implemented in increment 1:** a QA route for an
already ACCEPTED survey that fails L-1..L-4 (the dev database has none; see
`PR2-M3-COMPLETION.md`). Increment 2 (`0016`, below) adds it as the separate
`survey_legacy_qa_reviews` table.

**Integrity** (`app.ops.integrity_check.SURVEY_QA_CHECKS`, 7 invariants added to the 44):
ACCEPTED survey without a QA basis, QA review by the assigned surveyor, QA state without
its QA review, QA_RETURNED without a successor, `PR1_PRE_QA` marker failing L-1..L-4,
registration after the cut-over without a QA basis, APPROVED registration whose parcel is
not REGISTERED.

Verification: `tests/db/test_pr2m3_survey_qa.py` (clean install, QA gate transitions and
refusals, SoD-2 at the database, append-only history, registration and parcel guards,
legacy marker rules, seeded `0014 → 0015` upgrade with identical row fingerprints, a
marker for every eligible ACCEPTED survey and no QA rows, refused downgrade). Live upgrade
evidence: `PR2-M3-COMPLETION.md`.

## PR2-M3 increment 2. Legacy QA, resurvey cases, field evidence, status history, boundary proposals — migration `0016_pr2m3_resurvey_boundary`

> PROTOTYPE, synthetic data. Who may QA, order or accept a resurvey, request or review a
> boundary correction, the evidential weight of field evidence and the legal effect of a
> boundary proposal or a parcel state: **LEGAL VALIDATION REQUIRED**. Decisions: ADR-0022
> (Accepted, Option A) C-2, C-4, C-5, OI-9 (resolved here by a parcel-only resurvey case;
> see the ADR-0022 decision log).

Forward-only Alembic `0016_pr2m3_resurvey_boundary` (28 chars, within `varchar(32)`;
revises `0015`). Downgrade is refused with "PR2-M3 intentionally refuses downgrade …".
**No existing row is updated or deleted.** The migration adds one nullable column
(`survey_reviews.resurvey_case_id`, NULL on every existing row), relaxes
`survey_reviews.application_id` to nullable under a one-parent CHECK, inserts one
`parcel_status_history` back-fill row per parcel, and replaces two trigger functions.
`surveys`, `parcels` and `parcel_geometry_versions` gain no column.

| Table / object | Purpose / principal rules |
|---|---|
| `survey_legacy_qa_reviews` (new) | C-4 legacy exception: a separate, append-only QA decision (`APPROVED` / `NOT_APPROVED`, reason required for NOT_APPROVED) of an **ACCEPTED** survey that **fails** L-1..L-4. The insert guard `sl_survey_legacy_qa_reviews_guard` computes `failed_criteria` itself (caller input is overwritten), refuses the assigned surveyor (SoD-2, SQLSTATE 42501), refuses a survey with a `PR1_PRE_QA` marker, with an APPROVED QA review of its capture version, not ACCEPTED, or passing L-1..L-4 (55000), binds the row to the current capture version and revision, and sets `reviewed_geometry_sha256` and `reviewed_at`. One decision per (survey, capture version). The survey row and its `survey_reviews` history are never touched; nothing is backdated. |
| `resurvey_cases` (new, ref `RSC-YYYY-NNNNNN`) | OI-9: a first-class parcel-only case for a **REGISTERED** parcel (guard refuses any other status). `OPEN → SURVEY_ACCEPTED → CLOSED` (or `OPEN → CLOSED`); at most one non-CLOSED case per parcel (partial unique index). `SURVEY_ACCEPTED` needs an ACCEPTED `survey_reviews` row of a survey of this case; closing is refused while a case survey is open or a proposal is REQUESTED / UNDER_REVIEW; identity columns immutable; CLOSED is final; never deleted; version increments by one. **No application is created.** |
| `resurvey_case_surveys` (new, append-only) | Links a survey to its case (no column on `surveys`). Guard: the case is OPEN; the survey is a new `RESURVEY` of the case parcel with no application, status ASSIGNED; one open survey per case. Trigger `surveys_95_link_resurvey_successor` links a successor revision (QA return or correction request) to the same case. |
| `resurvey_case_events` (new, append-only) | `CREATED`, `SURVEY_ASSIGNED`, `SURVEY_REVIEWED`, `SURVEY_ACCEPTED`, `CLOSED`, written only by triggers. |
| `survey_reviews` (altered) | `resurvey_case_id` (nullable FK); `application_id` nullable; CHECK `survey_reviews_one_parent` = exactly one of the two; BEFORE INSERT `sl_survey_reviews_parent_guard` requires the parent to be the survey's own application or its case (23514). One ACCEPTED review per case. Every existing row keeps its application parent. |
| `boundary_correction_proposals` (new, ref `BCP-YYYY-NNNNNN`) | C-2: a PROPOSED boundary. Insert guard: the case is SURVEY_ACCEPTED and the source is its accepted review, the source survey has an APPROVED QA review of the accepted capture version, the parcel is REGISTERED; the guard **copies** `ST_Multi(accepted_geometry)`, computes `proposed_geometry_sha256` (SHA-256/EWKB-NDR/SRID4326), area and perimeter in the parcel's measurement CRS, and pins the latest `parcel_geometry_versions` row and its hash. States `REQUESTED`, `UNDER_REVIEW`, `REJECTED`, `WITHDRAWN` only (**no approved or applied value exists**). Review start and rejection refuse the requester and the resurvey surveyor (42501); geometry, sources and hashes immutable; REJECTED / WITHDRAWN final; never deleted; one open proposal per parcel. Nothing writes `parcels.geometry` or `parcel_geometry_versions`. |
| `boundary_correction_events` (new, append-only) | `REQUESTED`, `REVIEW_STARTED`, `REVIEW_NOTE` (open proposals only), `REJECTED`, `WITHDRAWN`. |
| `field_evidence_records` (new) | Evidence metadata (kind, description, party **role** never a name, acknowledgement, optional WGS 84 point, optional private object in the existing field-survey evidence bucket `SURVEY_PHOTOS` under the `field_evidence/` key prefix with content type PDF / JPEG / PNG, size, SHA-256, ETag) attached to exactly one of a survey (current capture version, only while ASSIGNED / IN_PROGRESS), a resurvey case (not CLOSED) or a proposal (open). `ACTIVE → SUPERSEDED` (with subject and reason) is the only change; never deleted. Nothing is written to the ledger. |
| `parcel_status_history` (new, append-only) | C-5: one row per status the database recorded. Back-fill: one `BACKFILL_0016` row per existing parcel with its current status (`effective_at` = `registered_at` or `created_at`, earlier transitions not invented). Afterwards trigger `parcels_80_record_status` writes a `PARCEL_TRIGGER` row on insert and on every status change. Records only; it authorises nothing. |
| `parcel_geometry_versions` (trigger) | AC2-41 hardening: BEFORE INSERT `parcel_geometry_versions_writer` refuses a row not written by the parcel trigger (`pg_trigger_depth() < 2`, SQLSTATE 42501). |
| `registration_decisions` (trigger function) | `sl_registration_decisions_qa_basis` replaced: an APPROVED legacy QA review of the current capture version is a QA basis; a survey linked to a resurvey case is never a registration basis. |
| `audit_events` (altered) | Resource types gain `RESURVEY_CASE`, `BOUNDARY_CORRECTION`, `FIELD_EVIDENCE` (legacy QA actions use `SURVEY_QA`). |

**Integrity** (`app.ops.integrity_check.M3_RESURVEY_CHECKS`, 13 invariants; 64 in total):
legacy review on a qualifying survey, legacy review by the assigned surveyor, review
parent mismatch, resurvey survey shape, a resurvey that registered a parcel, an accepted
resurvey without QA, a proposal that changed the registered geometry, a proposal hash
mismatch, a proposal reviewed by its requester or surveyor, a registered geometry version
recorded after the 0016 cut-over, inconsistent status history, survey evidence after
submission, an M3 record without its creation audit event.

Verification: `tests/db/test_pr2m3_resurvey.py` (legacy guard L-1..L-4 single and
combined, SoD-2 at the database, refusal of PR1_PRE_QA / QA-approved / pending surveys,
append-only, registration with a legacy approval; parent XOR; case and link guards,
successor auto-link, close rules; proposal guard sources, copied geometry and pinned
version, no applied state, immutability, reviewer separation, events; direct
`parcels.geometry` update and direct `parcel_geometry_versions` insert refused; status
history; field-evidence freezing, supersede-only, parent and file shape; seeded
`0015 → 0016` upgrade with identical row fingerprints and a matching back-fill; refused
downgrade). Live upgrade evidence: `PR2-M3-COMPLETION.md`.
