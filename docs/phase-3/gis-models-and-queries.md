# PostGIS models, transformations and spatial queries

Version 1.0, 2026-09-23. [Index](README.md). Refines ADR-007 and [Phase 2 GIS](../phase-2/gis-architecture.md). Authoritative cadastral CRS, tolerance, multipart/hole rules, control points and official split/merge policy remain **LEGAL VALIDATION REQUIRED** under LV-03/LV-04.

## Concrete spatial model

| Representation | Physical data | Acceptance boundary |
| --- | --- | --- |
| Raw observations | field.survey_points numeric source coordinates, optional source SRID, original CRS description, axes/units, method/instrument, accuracy, time and evidence | Preserve uncertain/unknown CRS and missing accuracy explicitly; cannot satisfy accepted survey merely because data is stored |
| Proposed geometry | gis.proposed_geometries.source_geom native geometry with declared source SRID; validation manifest | Invalid proposed geometry may remain evidence; no GiST index or public rendering promise for malformed source data |
| Accepted cadastral geometry | gis.boundary_versions.geom, explicit srid FK, immutable source survey/decision/transformations, area/perimeter method | Geometry type POLYGON or MULTIPOLYGON, 2D, nonempty, valid, matching SRID; policy decides which shapes are eligible |
| Common candidate/display geometry | boundary_versions.search_geom typed Geometry,4326 plus transformation evidence | Valid 2D polygon geometry derived from the accepted source; never authoritative area |
| Licensed map coverage | gis.map_packs.coverage with exact pack object/license manifest | Approved pack access, integrity and licensing; overlays may contain confidential cadastral information |

Choose a constrained geometry column plus explicit SRID per accepted row for the initial mixed-CRS design. Do not partition by a guessed national zone. An SRID FK references a reviewed definition and the installed spatial_ref_sys entry; mere presence in the PostGIS catalogue does not establish authority. The accepted-geometry guard checks is_projected, approved units/control and exact policy version.

PostGIS supports typed spatial columns and spatial indexing; the separate constraints allow preserved source CRS while constraining accepted geometry. [PostGIS spatial database management](https://postgis.net/docs/using_postgis_dbmanagement.html).

## Transformation provenance

gis.transformations records source/target SRIDs, actual operation definition, PostGIS/PROJ versions, required grid checksums/evidence and independent control results. A geometry row references distinct analysis and search transformation records. For a source already in the accepted frame, record a validated identity transformation, not missing provenance.

An SRID change is not a transformation. Apply a validated operation and retain the source observations; ST_Transform changes coordinates while merely setting SRID metadata does not. [PostGIS ST_Transform](https://postgis.net/docs/ST_Transform.html).

Control fixtures must span the pilot's location and boundary conditions, including the 28N/29N boundary where applicable. Use the authority's datum/control policy rather than assuming either zone is universally correct. Resolve axis order explicitly: geographic interchange is longitude/latitude, original evidence retains its actual convention. Optional elevations retain vertical datum/unit; accepted 2D cadastral geometry must not silently imply 3D legal rights.

Projection/grids/software updates create a reviewed derived version or new accepted boundary decision as applicable. Preserve historical transformation assets needed for reproduction. Do not rewrite the geometry digest or signed survey manifest when a display representation is refreshed.

## Candidate search and exact classification

A bounding box is a conservative prefilter. Derive a common-CRS query envelope using validated densification and uncertainty/projection bounds so transformed edges do not escape a vertex-only bounding box. A search margin in degrees is a technical conservative envelope parameter, not an authoritative survey tolerance or a fixed metres-to-degrees conversion.

The following parameterized SELECT illustrates a proposed exact-classification path for a trusted internal reviewer. It is not an API, registration command or SQL migration. The service supplies:

- $1: a conservative WGS 84 search geometry covering the entire proposed shape plus validated uncertainty;
- $2: the proposed valid polygon already transformed into the approved common analysis frame;
- $3: that analysis SRID, whose metres/ground-grid measurement rules are validated;
- $4: UUID array of existing parcels whose boundaries this specific authorized atomic operation replaces.

```sql
WITH candidates AS MATERIALIZED (
    SELECT b.id, b.parcel_id, b.geom
    FROM gis.boundary_versions AS b
    JOIN registry.parcels AS p
      ON p.id = b.parcel_id AND p.current_boundary_id = b.id
    WHERE p.record_state <> 'RETIRED'
      AND NOT (p.id = ANY(COALESCE($4::uuid[], ARRAY[]::uuid[])))
      AND b.search_geom && $1::public.geometry
), comparable AS (
    SELECT id, parcel_id, public.ST_Transform(geom, $3::integer) AS g
    FROM candidates
)
SELECT id, parcel_id,
       CASE
           WHEN public.ST_Equals(g, $2::public.geometry) THEN 'EQUAL'
           WHEN public.ST_Covers(g, $2::public.geometry) THEN 'WITHIN_EXISTING'
           WHEN public.ST_Covers($2::public.geometry, g) THEN 'CONTAINS_EXISTING'
           WHEN public.ST_Touches(g, $2::public.geometry) THEN 'TOUCHES'
           WHEN public.ST_Intersects(g, $2::public.geometry) THEN 'AREA_INTERSECTION'
           ELSE 'DISJOINT'
       END AS relation,
       public.ST_Area(public.ST_Intersection(g, $2::public.geometry)) AS analysis_area
FROM comparable;
```

Use ST_Transform in this form only when the installed definitions/grids reproduce the recorded approved operation. Otherwise the GIS adapter must apply the recorded operation explicitly before exact comparison. Validate all query geometries/SRIDs and reject unavailable transformations before this step. analysis_area is in the analysis system's square units; publication as square metres and any ground/grid correction require the recorded method.

The exclusion list is derived from the authorized replacement/split/merge decision, never accepted from an untrusted caller. For a multi-parcel batch, compare all proposed new boundaries against one another as well as the remaining current registry set. Retired geometry remains historical evidence; retirement must already have passed the guarded legal/cadastral workflow. Incident-held current parcels stay in conflict checks.

This query returns classifications for human/policy review, not an ownership verdict. ST_Overlaps alone is insufficient because equality and containment matter. Touching can be permitted while positive-area overlap requires the applicable policy. No tolerance is hard-coded here.

## Final acceptance and security

Provisional map checks do not reserve a parcel. Every final accepted-boundary mutation acquires the global cadastral mutex, ordered principal/parcel/case locks, then runs a fresh READ COMMITTED candidate query. Read the complete registry conflict set irrespective of the submitting user's visibility. Return an opaque conflict/escalation outcome to a caller who cannot see the conflicting record.

Store the reviewed candidate versions and classification/measurement evidence in the decision manifest. Preserve the original proposed geometry after rejection. No ST_MakeValid/buffer repair silently replaces signed or accepted evidence.

Separate authorized source geometry, rendered simplification and public precision. Rendering bounds do not narrow official conflict checks. A user cannot submit a coarse public shape as professional survey evidence without the required original observations and signature.

## Planned GIS fixtures

Use synthetic fixtures to check engine behavior: simple polygon and hole; multipart policy rejection/acceptance; self-intersection; empty/degenerate ring; identical footprints with different vertex order; containment both directions; shared edge/point; tiny sliver; cross-district/cross-CRS candidates; missing grids; wrong axes/units; stale accepted pointer; competing absent polygon inserts; atomic split/merge proposed-pair overlap; revoked surveyor or changed assignment.

Authoritative accuracy tests require approved real control fixtures and legal policy. No engine, transformations, query plans or authoritative field accuracy tests ran in Phase 3. Seeds must label synthetic geometry accordingly.
