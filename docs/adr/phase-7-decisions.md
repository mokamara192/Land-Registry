# Phase 7 parcel and GIS decisions

2026-09-26. Phase 7 explicitly authorized by the user. Preserves ADR-006/007/013/014 and applied migrations 0001–0006.

## ADR-026 — Provisional parcel preparation before legal acceptance

Implement parcel CRUD using `registry.parcels` with PROVISIONAL roots, immutable draft versions and retirement rather than deletion. Phase 8 registration and Phase 9 professional surveying have not been implemented; do not manufacture survey versions, decisions or accepted boundaries to satisfy their foreign keys. Add `gis.parcel_draft_versions` for pre-survey map preparation and a separate `registry.parcels.current_draft_id` parent/version pointer. Preserve `gis.proposed_geometries` for professional survey submissions and `gis.boundary_versions` for accepted cadastral evidence. A draft is not a survey, accepted boundary, legal registration or reservation.

Create/update operate only on unregistered, unlinked provisional roots with no accepted boundary or official number. Delete retires such a root and appends history. Existing rights, restrictions, cases, surveys, certificates or lineage block this preparation boundary. No official numbering, acceptance, correction of legal records, split/merge or public disclosure is enabled. A later handoff must explicitly reconcile a draft with professional evidence; never relabel draft/display geometry as an accepted survey.

Migration impact: additive migration 0007, two private operational tables (draft versions and retained parcel command receipts), root pointer/FK, indexes, immutable guards, a NOLOGIN GIS function owner and narrowly granted entry points. Reuse existing audit and private operational events. No change to original Phase 3 entities, history or rights pointers; no destructive downgrade.

## ADR-027 — Bounded GeoJSON preparation and indicative spatial analysis

Accept 2D RFC 7946 Polygon/MultiPolygon geometry fragments in longitude/latitude, EPSG:4326, with strict structure/coordinate/ring/vertex/envelope bounds. This is an interchange contract, not selection of an authoritative cadastral CRS. Preserve submitted coordinates; never silently repair or reproject. Invalid topology can be inspected by the analysis endpoint; invalid geometry cannot become the current draft. Existing raw/invalid professional evidence remains in its separate model.

Use native PostGIS geometry and spheroidal geography area/perimeter for explicitly INDICATIVE measurements. Do not describe these as legal area or instrument accuracy. Compare preliminary stored WGS84 footprints using equality, containment, touches and positive-area intersection; `ST_Overlaps` alone is insufficient. Check candidates across jurisdiction visibility, return details only within current read authority, and expose only an opaque review-needed indication for restricted matches. Bound candidate/feature/vertex counts, return incomplete status when a preview is truncated, and never present preview success as final conflict clearance. No tolerance, universal UTM zone, or legal multipart/hole policy is adopted. Authoritative CRS, controls and topology policy remain LEGAL VALIDATION REQUIRED.

Final acceptance remains closed. It must acquire the global cadastral mutex before ordered principal/parcel/case locks, then use a fresh complete candidate snapshot and approved common analysis transformations as ADR-014 requires. Draft edits do not acquire that mutex or reserve land. Their ordinary version races serialize under the common principal/parcel lock order.

## ADR-028 — Scoped private GIS functions and retained commands

Use current registry grants and live IAM assurance. Writes require fresh OTP, development/test context keys, an activated applicable policy, sealed evidence references, expected root version and a stable principal/operation identity. The development gate remains until real identity/evidence acceptance is supplied. History/audit/receipt/private event commit atomically; a same-content retry returns its original receipt after current reauthorization. A changed replay conflicts. No network work occurs under locks.

Add `parcel.read`, `parcel.draft.manage`, `parcel.spatial.check` permissions and sealed revision-2 templates for surveyors and registration officers (all three), district/national administrators (read/check). Existing grants and sealed revision-1 templates stay unchanged. Extend identity assignment to explicit deployed sealed role revisions; do not silently expand old grants. Production authority remains gated. Map/search/detail/history responses use a private field allowlist and exact current scope on every request; no anonymous endpoint, owner name, private document location or private conflict geometry is exposed.

Migration impact: the new role revisions and permission definitions are additive; the existing identity role lookup is replaced through 0007 only. Existing review/MFA/mandate/self-grant guards remain in force. Later policy/assignment/domain writers must honor the same coordination protocol before enabling accepted writes.

### Validation correction, 2026-09-27

The first real PostGIS run found that bbox operators needed explicit `OPERATOR(public.&&)` qualification under the fixed security-definer search_path. Migration 0007 had already applied to an isolated test database, so migration 0008 replaces affected functions without editing that history or widening search_path. It also prevents historical draft measurements from appearing as current accepted-record measurements and marks roots without geometry UNAVAILABLE. Tables, coordinates, role grants and accepted records are unchanged by the correction. Fresh migrations and the expanded 108-test suite passed; see [validation](../phase-7/traceability-and-handoff.md).
