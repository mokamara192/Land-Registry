# GIS architecture

Phase 2, version 1.0, 2026-09-22. [Package index](README.md). Decisions: ADR-006/007. Requirements: REQ-1.03, REQ-1.04, NF-05, AC-11/12, CP-05/06/09/20. D-04/D-05/D-15 and LV-03/LV-04 remain open.

## Spatial representations

Maintain three explicitly related representations rather than treating displayed longitude/latitude as the legal survey model:

| Representation | Purpose and storage contract |
| --- | --- |
| Original observations | Immutable point/plan evidence with original coordinate values, axes/units, CRS/datum/reference epoch when relevant, method/instrument, accuracy, optional height/vertical datum, operator and capture time |
| Accepted cadastral geometry | Versioned native PostGIS polygon/multipolygon under the approved projected CRS and survey policy, linked to original evidence, reviewer and transformation/measurement version |
| Derived search/display geometry | Reproducible common WGS 84 geometry for national candidate search/GeoJSON interchange, and optional generalization/tiles for rendering; never the source of authoritative area by convenience |

Do not make every parcel a multipolygon without a domain reason; Phase 3 decides polygon/multipart constraints, interior rings and parcel split/merge relationships. Keep proposed/invalid survey geometry separate from accepted registry geometry so evidence can survive a rejection without contaminating official queries.

## CRS and transformations

The surveying authority's validated cadastral datum/CRS takes precedence. In its absence, evaluate site-appropriate projected systems against control points and distortion; do not approve live boundaries using a guessed EPSG code. Sierra Leone is within the published areas of both UTM 28N and 29N; their zone boundary is 12°W. This does not establish an official cadastral datum. [OSGeo EPSG:32628](https://spatialreference.org/ref/epsg/32628/), [EPSG:32629](https://spatialreference.org/ref/epsg/32629/).

Preserve source CRS, transformation operation/grid version, target CRS, tolerances and independent control-point residuals. Assigning an SRID declares a reference system; transforming coordinates changes them. Use the validated PostGIS/PROJ transformation path and reject unknown reference systems instead of relabeling data. [PostGIS ST_Transform](https://postgis.net/docs/ST_Transform.html).

GeoJSON exchange uses explicit WGS 84 longitude/latitude axis order. Map rendering may use Web Mercator; it must not supply authoritative cadastral area/perimeter. Measure accepted geometry in an approved projected analysis CRS with ground/grid and vertical corrections where the authority requires them. A coordinate with many decimal places does not prove survey accuracy.

At the logical data boundary, group accepted projected geometry by declared CRS and retain a separately indexed common search representation. Phase 3 must choose typed columns/partitions and constraints so different SRIDs cannot accidentally be compared or aggregated as one planar space. Cross-zone analysis transforms candidates to a suitable shared local analysis frame and records its accuracy limitations.

## Ingestion and validation pipeline

```mermaid
flowchart TD
    raw[Original observations and plan evidence] --> provenance[Validate CRS, axes, units and accuracy metadata]
    provenance --> proposed[Versioned proposed geometry]
    proposed --> topology[Validity, ring and topology checks]
    topology --> transform[Validated transformation and control comparison]
    transform --> candidates[Indexed broad candidate search]
    candidates --> exact[Exact classification in approved analysis CRS]
    exact --> review[Qualified human review]
    review --> final[Final guarded registration check]
    final --> accepted[Accepted immutable boundary version]
    accepted --> derived[Derived search and permitted display geometry]
```

Reject or return for correction invalid rings, self-intersections, unusable CRS, insufficient accuracy or inconsistent evidence. ST_IsValid helps validate geometry, but acceptance also requires domain/survey checks; never silently apply a repair operation to accepted evidence. [PostGIS ST_IsValid](https://postgis.net/docs/ST_IsValid.html).

## Spatial query and indexing plan

Use GiST spatial indexes for accepted geometry/search representations and selective reference/status indexes planned in Phase 3. First query a broad conservative bounding-box candidate set in the common search representation, expanded enough to include approved uncertainty. Then transform and classify exact relationships in the approved analysis frame. Final checks consider the complete registry conflict set, including across district boundaries; caller visibility does not remove a conflicting parcel from validation.

Classify equality/duplicate footprint, positive-area partial overlap, full containment, touching boundaries, adjacency and relevant gaps separately. ST_Intersects includes shared points and edges, so a true result is a candidate relationship, not automatic prohibited area overlap. ST_Overlaps alone misses containment/equality. [PostGIS ST_Intersects](https://postgis.net/docs/ST_Intersects.html).

Evaluate area of intersection and policy tolerances only on valid comparable geometry. Distinguish horizontal footprint conflicts from legally permitted layered rights. Use authority-approved examples and expected outcomes, not a magic one-square-metre or universal rounding threshold. Preserve decision reason and the exact candidate/geometry/policy versions reviewed.

Bound map queries by viewport, feature/vertex budget and pagination; serve large overview layers using derived tiles/generalization once measurement justifies them. Generalized geometry is labeled display-only. Restrict public precision/layers under LV-07 and prevent simplified edges from being submitted as accepted surveys without source evidence.

## Concurrency and privacy

Final accepted-boundary registration, correction and split/merge operations take the same transaction-scoped cadastral mutex before fresh conflict search; then follow the principal/parcel/case lock order in [components](component-architecture.md). A global pilot namespace avoids district-edge phantom races. Uploads and provisional checks do not reserve land or bypass the final check.

Every code path that changes accepted geometry must participate; migrations/imports/repair commands cannot use an unguarded writer. Retry serialization/deadlock failures only with unchanged approval/evidence identity and renewed checks, never a fabricated new approval. Later spatial-cell partitioned locks require complete cell coverage, deterministic ordering and cross-border/uncertainty tests before replacing the conservative lock.

Where a conflict is outside the caller's disclosure scope, return a safe conflict/escalation reference, not the other holder's identity or private geometry. An officer with a legitimate broader review grant can inspect the protected evidence.

## Mapping, licensing and acceptance

Use Leaflet as the web map baseline and MapLibre React Native for the mobile candidate, with adapters separating rendering from accepted spatial models. Select licensed or self-hosted basemap resources that permit the planned offline packs. The standard OpenStreetMap tile service prohibits offline prefetching; open map data does not make that service an unlimited offline provider. [OSMF tile policy](https://operations.osmfoundation.org/policies/tiles/).

Phase 3 must deliver authoritative CRS fixtures, accepted/proposed geometry models, transformation tests, spatial SQL and query-plan/index evidence, exact validity/uniqueness constraints and concurrency fixtures. Until LV-03 is validated, synthetic control data tests engineering behavior only. No spatial schema, SQL migration or map data is installed in Phase 2.
