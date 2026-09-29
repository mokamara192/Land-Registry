# Parcel preparation and GIS contracts

2026-09-27. Implements [ADR-026–ADR-028](../adr/phase-7-decisions.md) in the existing modular FastAPI application. This is private, synthetic development preparation. Legal registration, accepted-boundary mutation and official numbering require later workflows and institutional acceptance.

## API

All routes begin `/api/v1`. Every call requires a verified bearer token, live Keycloak introspection, an active mapped registry principal and current registry grants. JWT role/category claims grant no authority. Success uses `{success:true,data:...,correlationId:...}`; errors use the existing safe error envelope.

| Method and route | Contract |
| --- | --- |
| `POST /parcels` | Create an unregistered PROVISIONAL parcel and first immutable draft; 201 |
| `PUT /parcels/{id}` | Replace the current preparation geometry/land use by appending a version; jurisdiction cannot change |
| `DELETE /parcels/{id}` | Retire an unlinked PROVISIONAL parcel, append a RETIRE version and preserve every prior version |
| `GET /parcels/{id}` | Current private summary and bounded draft geometry |
| `GET /parcels/{id}/versions/{revision}` | Exact historical draft geometry; positive signed-int64 revision |
| `GET /parcels/{id}/history` | Draft history, `afterRevision` (default 0), `limit` 1–50; ordered ascending, `hasMore` |
| `GET /parcels` | Required `jurisdictionId`; optional `state`, exact `officialNumber`, UUID `cursor`, `limit` 1–100; UUID keyset pagination |
| `POST /gis/geometry/analyze` | Required jurisdiction and geometry; optional comparison geometry; validity, indicative measurements and bounded registry intersection preview |
| `GET /maps/parcels` | Required jurisdiction and `west,south,east,north`; optional UUID cursor and limit 1–50; bounded GeoJSON FeatureCollection in the data envelope |

Creation body (replace placeholders with actual synthetic approved fixture references):

```json
{
  "parcelId": "<new UUID>",
  "operationId": "<stable command UUID>",
  "expectedVersion": "0",
  "policyVersionId": "<current applicable policy UUID>",
  "manifestId": "<sealed evidence manifest UUID>",
  "jurisdictionId": "<authorized jurisdiction UUID>",
  "landUseTypeId": null,
  "geometry": {
    "type": "Polygon",
    "coordinates": [[[-13,8],[-12.999,8],[-12.999,8.001],[-13,8.001],[-13,8]]]
  }
}
```

PUT omits `parcelId`, uses the current decimal-string version and a new operation UUID. DELETE has a JSON body containing only operationId, expectedVersion, policyVersionId and manifestId. Preserve this body through clients/proxies. Repeating the same operation/action/target/payload/policy/manifest returns its original result after current reauthorization. A changed replay or stale version returns 409. Missing/out-of-scope identifiers both return 403. Invalid structure/topology returns 422, oversized bodies 413 and unavailable dependencies 503. No raw database detail is returned. Int64 revisions and decimal measurements are strings.

## Geometry and measurements

Only 2D Polygon/MultiPolygon **geometry fragments**, longitude then latitude, are accepted. Features, FeatureCollections, custom CRS members, third ordinates, nonfinite coordinates, booleans as numbers and unclosed rings are rejected. Limits: 500 vertices including closure, 16 polygon parts, 16 rings per part, longitude ±180, latitude ±85, maximum envelope width/height one degree, 15,000 bytes for the database geometry JSON and 16 KiB for the whole HTTP command. The byte bound can reject a geometry before the vertex bound. These are engineering workload limits, not jurisdiction boundaries, survey accuracy standards or legal size restrictions.

Pydantic and the guarded database parser both validate input. Coordinates are stored as native PostGIS geometry; no silent repair or transformation occurs. Invalid topology is inspectable with `valid:false` and a reason; it cannot be saved as a draft. There is no automatic land reservation. Polygon holes and multipart shapes are supported technically; their legal applicability is LEGAL VALIDATION REQUIRED.

Area and perimeter use WGS84 geography/spheroidal measurement, returned as `indicativeAreaM2`, `indicativePerimeterM`, and `measurementMethod:WGS84_SPHEROID_INDICATIVE`. Six decimal places are numeric serialization, not survey precision. [PostGIS ST_Area](https://postgis.net/docs/ST_Area.html) documents geography units and the spheroid default; [ST_IsValidDetail](https://postgis.net/docs/ST_IsValidDetail.html) supplies topology diagnostics. This interchange method does not select the authoritative cadastral storage CRS. Professional observations, source CRS, approved transformations/control evidence and accepted measurement methods remain in the Phase 3 model.

## Intersection and disclosure

Bounding boxes use GiST indexes, followed by exact planar WGS84-footprint predicates for this preview. Classification is EQUAL, WITHIN_EXISTING, CONTAINS_EXISTING, TOUCHES, AREA_INTERSECTION or DISJOINT for a supplied comparison. Registry matches omit DISJOINT. Equality/containment are checked explicitly: overlaps alone would miss them. [ST_Intersects](https://postgis.net/docs/ST_Intersects.html) includes shared points/edges and has indexed bounding-box filtering. Intersection area is an indicative geography measurement of the intersected footprint; no legal tolerance is applied.

Candidates include current drafts without an accepted boundary and current accepted **search** geometries, across all jurisdictions. Retired roots and superseded versions are excluded. Current read scope controls match details. A restricted match emits only `restrictedReviewRequired:true`; its identifier, jurisdiction, geometry, area and count are omitted. This boolean itself is a deliberate minimum disclosure to authenticated spatial reviewers and requires institutional privacy acceptance before pilot.

At most 200 candidates are processed, using a 201st sentinel. Candidate geometries over 10,000 vertices are skipped. Truncation or a skipped complex candidate sets `previewComplete:false`. This flag and an empty match list must never be interpreted as clearance. Every valid preview returns `finalAcceptanceRequired:true`, `authoritative:false`, `reservesLand:false`. Invalid input returns validity diagnostics without a candidate search. Later final acceptance must use an approved common analysis frame and a **complete fresh** candidate set under the global cadastral mutex, then ordered principal/parcel/case locks. It cannot reuse this bounded endpoint as its authorization evidence.

## Read allowlists and pagination

Summaries expose only id, officialNumber, jurisdictionId, landUseTypeId, recordState, version, draftVersionId, boundaryVersionId, geometryStatus, indicativeAreaM2, indicativePerimeterM and measurementMethod. Detail adds geometry/geometryOmitted. Historical draft detail exposes parcelId, version, id, action, geometryStatus, geometry and indicative measurements; history lists only id, version, action and createdAt. No holders, contact data, document addresses, policy/manifest IDs, actors or case details appear.

Current accepted records are labeled ACCEPTED_RECORD. Summary/detail never label an old draft's measurements as those of the accepted boundary; detail omits accepted geometry. Map features can display the accepted **search** geometry, always marked `displayOnly:true`. A parcel with no preparation or accepted geometry is UNAVAILABLE. Draft history remains explicitly DRAFT even after future acceptance. Official numbers are read only; Phase 7 never allocates them.

Maps use bbox intersection, not clipping: the whole permitted feature may extend outside the viewport. Viewports must be ordered and span at most five degrees in either axis within the coordinate envelope. Pages have at most 50 features and 5,000 geometry vertices. An individual accepted search geometry above this budget is returned with null geometry and `geometryOmitted:true`; no hidden simplification occurs. A page stopped by the total vertex budget returns `hasMore:true` and the last emitted UUID as nextCursor. Follow cursors until hasMore is false. Pages reflect current state on each request, not a frozen cross-request snapshot. Search likewise uses bounded UUID pagination. No basemap, tile provider, public map or imagery license is enabled here.

## Database and authorization boundary

Forward migrations 0007/0008 add two forced-RLS tables, a composite parent/draft pointer, GiST and lookup indexes, immutable guards and a NOLOGIN function owner (`dlrbvp_gis`). Runtime roles cannot assume that owner, modify domain tables or call its internal helpers. Guarded functions fix search_path to pg_catalog and explicitly qualify PostGIS functions/operators. Migration 0008 corrects operator resolution and accepted-versus-draft presentation after 0007 was applied to a retained test database; 0007 was not rewritten.

Read/search/map/history require `parcel.read`; analysis requires `parcel.spatial.check`; writes require `parcel.draft.manage`. Sealed role revision 2 adds these capabilities for surveyors and registration officers; district/national administrators receive read/check only. Revision 1 and existing grants keep their original permissions. Assignment uses Phase 6's independent canonical-human review and current mandate/policy checks.

Writes recheck fresh OTP/current policy/current grants after principal locking and again after parcel locking. The existing development/test context-key gate remains. Command lock → principal row → parcel row → audit-stream lock serializes retries/edits; stale versions fail. Linked rights, restrictions, certificates, accepted boundaries, surveys, disputes, proof streams, parcel grants or lineage block preparation changes. No external call occurs while database locks are held. Live IAM assurance is observed before the database transaction; later authority/link writers must coordinate with these locks and recheck current state.

Draft/version, root pointer, private event, chained audit entry and retained command result commit atomically. Private events are ParcelDraftCreated, ParcelDraftUpdated and ParcelDraftRetired. They do not enter the ledger allowlist or imply ParcelRegistered. Result receipts deliberately use the separately catalogued `registry.parcel_commands`, preserving the existing manifest-backed command contract for legal workflows. Private geometry/evidence stays off-chain. New case/application link paths in Phase 8 must extend the linked-record guard and coordinate against preparation edits before enabling their writers.
