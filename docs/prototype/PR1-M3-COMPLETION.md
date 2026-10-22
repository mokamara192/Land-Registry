# PR1-M3 completion report — Database & GIS Foundation

**Status: PR1-M3 COMPLETE.**

PR1-M3 establishes the authoritative relational and spatial foundation only. It does **not**
begin the PR1-M4 citizen registration workflow/UI, PR1-M5 native/offline field workflow,
PR1-M6 officer approval/register workflow, or PR1-M7 blockchain integration.

Final API image: `sha256:ed6faebc18bda18ba4a09237fe5acd2441f2b42c575774f08bda79c28f07d137`.
It was rebuilt from the final tree; the 58 baked Python files were byte-identical to the
58 files in the working tree.

## Baseline commit

M3 verified-baseline commit SHA: **`f8f25c43703a99091868bad8d59469a6b6bd7101`** (`feat: establish PR1 M3 database GIS baseline`; 225 files, second commit in the repository). As with M2, a commit cannot contain its own SHA; this line is recorded immediately after creating the baseline commit and is the one intentional documentation change above it.

Immediately before committing, the secret audit passed 30/30; `.env` was absent from the
commit tree, `e2e-run.out` was touched by 0 commits, and the working tree was clean.

## Delivered foundation

- **Alembic schema** with a linear history and safe compatibility upgrade:
  - `0001_m3_core_schema` builds districts, neutral administrative areas, communities,
    minimal synthetic parties, registration-application referential shell, parcels,
    immutable parcel geometry versions, surveys/survey points, ownership interests and
    append-only ownership history;
  - `0002_adr0002_multipolygon` preserves the locked ADR-0002
    `geometry(MultiPolygon,4326)` parcel storage type. It safely converts the early-M3
    development Polygon schema with `ST_Multi`, temporarily restoring fixed dependent
    triggers in the same transaction. Fresh M3 databases already use MultiPolygon and the
    revision is a no-op.
- **PostGIS geometry foundation:** typed 4326 geometry, SRID/type/validity constraints,
  GiST indexes, database-calculated numeric square-metre/metre measurements, configured
  UTM zone guard and a required `database_schema` readiness check.
- **GIS validation pipeline:** Polygon submission structural checks plus authoritative
  PostGIS validity, self-intersection, zero-area, configured-zone, metric measurement,
  duplicate, near-duplicate, interior-overlap, containment and touching results.
  `ST_MakeValid` is classification-only and never auto-accepts data.
- **Spatial integrity:** active parcel interiors cannot overlap. The API reports a 409
  spatial conflict, and `parcels_no_interior_overlap` is the race-safe database backstop.
  Boundary touch is allowed and adjacency is a spatial fact, never a legal conclusion.
- **Survey persistence:** ordered immutable points with optional altitude/accuracy, derived
  typed point geometry and draft Polygon construction. Survey capture never overwrites a
  parcel geometry.
- **Ownership foundation:** separate person/institution interests, fraction constraints,
  sole/current safeguards, closure-only updates and database-written append-only history.
- **Synthetic fixtures:** WAU/Western Area Urban and WAR/Western Area Rural (both
  explicitly synthetic), 5 synthetic communities, 7 non-overlapping parcels, 3 draft
  survey relationship cases and 6 ownership interests. The seed refuses a database without
  `prototype_marker` and is idempotent.

## Final verification evidence

| Area | Check | Result |
|---|---|---|
| Build parity | API image rebuilt from final tree | image and running container both `ed6faebc…d137`; **58/58** baked/tree Python files identical |
| Alembic | live online `upgrade head` | exit 0; revision `0002_adr0002_multipolygon` |
| Seed | run 1 / run 2 after final migration | both exit 0; both report 0 additions (idempotent) |
| API style | `ruff format --check` | exit 0; **58 files** already formatted |
| API lint | `ruff check` | exit 0; all checks passed |
| API tests | complete suite, including live PostGIS | **472 passed, 1 skipped** of **473 collected**, exit 0 |
| Live PostGIS database/GIS suite | `tests/db/` | **108 tests** (42 constraints, 40 GIS/relationships/adjacency, 26 migrations) |
| M3 API integration | `tests/integration/test_gis_api.py` | **66 tests**, real Keycloak role tokens and live API |
| M2 regression integration | auth, authorization matrix, S3, claim suites | **223 tests** (65 + 59 + 35 + 64), one known audience test skipped in authentication suite |
| Unit suites | config, CRS/errors, health, upload | **92 tests** (17 + 27 + 14 + 18) |
| Spatial index evidence | `EXPLAIN (COSTS OFF)` test | `parcels_geometry_gix` selected for the `&&` + exact `ST_Relate` overlap query with sequential scan disabled for the proof |
| Health | canonical `pnpm health` and PowerShell wrapper | **34/34** each (M3 adds `db-migrate`, `db-seed`, and `database_schema`) |
| Git ignore audit | `.env`, credentials and verification-capture patterns | **37/37** passed |
| Secret audit | final repository audit | **30/30** passed |
| Keycloak reconciliation | effective roles/real tokens | exit 0; idempotent `changes applied: 0` |
| Browser OIDC E2E | real Keycloak flow, BFF cookie security, replay control | **48/48** passed |
| Web | typecheck, lint, production build | all exit 0 |
| Mobile | typecheck, lint, Jest | all exit 0; **39/39** Jest tests |
| Mobile bundles | Android / iOS Metro release bundles | exit 0; **1,442,547 B** / **1,436,694 B** |

### Important geometry proof

- A 100 m × 100 m square created independently in EPSG:32628 and transformed to 4326
  measures exactly **10,000.00 m²** and **400.00 m** through the M3 service.
- The same geometry’s EPSG:4326 degree area is asserted to be below `0.00001`; it is never
  presented as metres.
- The zone guard refuses Western Area geometry under configured 32629 instead of silently
  switching projection, and refuses an eastern (about 11°W) boundary under 32628.
- Relationship tests prove `CLEAR`, edge/corner `TOUCHING`, `OVERLAP`, `CONTAINED`,
  `CONTAINS`, exact topological `DUPLICATE`, IoU `NEAR_DUPLICATE`, active/inactive scope,
  and adjacency. Database-only tests prove the overlap trigger independently of the API.

## M3 limitations and deferred work

- **LEGAL / ADMINISTRATIVE VALIDATION REQUIRED:** the real Sierra Leone sub-district
  hierarchy and official cadastral survey projection are not asserted. `administrative_areas`
  is deliberately neutral; seed boundaries are synthetic.
- The M3 prototype-wide officer/admin GIS scope is capability-enforced, but local
  Keycloak-subject-to-district assignment and mandatory district filtering are deferred.
  No untrusted district claim is used as a substitute.
- Parcel registration/approval, ownership transfer, certificates, documents, audit table,
  M4 application workflow, M5 mobile field UI/sync and Fabric anchoring remain future
  milestones. No fake blockchain identifier exists.
- Android physical/native build validation: **PENDING**. iOS physical/native build
  validation: **PENDING** — `IOS DEVICE VALIDATION PENDING`. These remain non-blocking
  under ADR-0011; the Metro bundles do not constitute native validation.
- Existing accepted M2 limitation remains: the web BFF session store is process-local
  memory for one prototype Node process only (`docs/security/SESSION-STORE.md`).

## Environment findings

Docker registry DNS failed during the first M3 build attempt. Removing the API Dockerfile’s
remote Dockerfile-frontend directive allowed the cached `python:3.13-slim` base and cached
Python dependency layer to rebuild offline. The final verified image was rebuilt locally;
no dependency version changed. This is an environment/network finding, not an application
failure.
