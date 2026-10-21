# ADR-0002 — PostGIS geometry storage and CRS strategy

**Status:** Accepted (amended 2026-10-08, see §Amendments) · **Date:** 2026-10-08
**Milestone:** PR1-M0 · **Related:** ADR-0009 (national cadastral CRS strategy)

## Context

Parcel boundaries must support validity checking, area and perimeter computation, overlap
and duplicate detection, containment and adjacency queries. Storing coordinates as text
is explicitly prohibited. Area computed on geographic degrees is meaningless, so metric
measurement requires a projected CRS.

Sierra Leone spans **two** UTM zones: zone 28N (west of 12°W) and zone 29N (east of
12°W). PR1 is scoped to Western Area Urban and Western Area Rural, around Freetown at
approximately 13.2°W, which falls in **zone 28N**.

## Decision

1. **Canonical storage CRS: EPSG:4326 (WGS 84).** All spatial data is stored in typed
   PostGIS geometry columns with SRID 4326, matching GNSS output and web mapping.
   - `parcels.geometry geometry(MultiPolygon, 4326)`
   - `surveys.captured_geometry geometry(Polygon, 4326)`
   - `parcel_boundaries.point`, `survey_points.point`, `survey_photos.location`,
     `communities.centroid` as `geometry(Point, 4326)`
   - `districts.boundary`, `chiefdoms.boundary` as `geometry(MultiPolygon, 4326)`

2. **PR1 measurement CRS: EPSG:32628 (WGS 84 / UTM zone 28N),** correct for the PR1
   geography (Western Area Urban and Western Area Rural, west of 12°W):
   `ST_Area(ST_Transform(geom, 32628))`, `ST_Perimeter(ST_Transform(geom, 32628))`.

3. **EPSG:32628 is not hard-coded as a nationwide measurement CRS.** The value is
   configuration (`GIS_MEASUREMENT_SRID`, default `32628`), and every measurement call
   site routes through a single `GisValidationService` so the projection is resolved in
   exactly one place. A nationwide platform needs a zone-aware or authoritative national
   cadastral CRS strategy; that requirement is recorded in **ADR-0009** and is explicitly
   out of scope for PR1.

4. **Display CRS: EPSG:3857** via MapLibre, standard web mercator tiles.

5. GiST indexes exist on every geometry column used in a spatial predicate.

6. Overlap queries lead with the `&&` bounding-box operator, then refine with the exact
   predicate.

7. All spatial validation is server-side. No client performs overlap or validity logic.

8. Invalid geometry is reported with `ST_IsValidReason`. `ST_MakeValid` may be used to
   generate a *preview* repair, never to silently accept a repaired polygon.

**LEGAL / SURVEYING AUTHORITY VALIDATION REQUIRED:** the official national grid or
projection used for cadastral survey in Sierra Leone is unconfirmed. UTM 28N is
technically correct for the PR1 Western Area geography but is a prototype measurement
basis, not an assertion of the national cadastral projection. See ADR-0009.

## Consequences

- Area and perimeter values are metric, reproducible, and correct for the PR1 geography.
- A transform occurs on each measurement; acceptable at prototype volumes.
- Storage CRS and measurement CRS differ, so every measurement call site must transform.
  Enforced by routing all measurement through `GisValidationService`.
- Parcels east of 12°W would be measured in the wrong zone under the PR1 configuration.
  Mitigation: PR1 seed and demo data are confined to the Western Area, and the GIS
  validation pipeline rejects geometry whose centroid falls outside the configured
  measurement zone's valid longitude band rather than silently mis-measuring it.
- Changing the measurement CRS later is a configuration change plus a recomputation job
  over `area_sqm` and `perimeter_m`; no schema change is required because storage remains
  4326.

## Amendments

| Date | Change | Reason |
|---|---|---|
| 2026-10-08 | PR1 measurement CRS corrected from **EPSG:32629 (UTM 29N)** to **EPSG:32628 (UTM 28N)**; added the configuration requirement, the out-of-zone guard, and the ADR-0009 cross-reference | The original value was wrong for the approved PR1 geography. Western Area sits near 13.2°W, inside zone 28N (18°W–12°W), not zone 29N (12°W–6°W). Correction directed and approved by the project approver. |

The underlying principle is unchanged: geometry is stored canonically in a single
geographic CRS, and metric calculations are performed by transforming to an appropriate
projected CRS.

## Alternatives considered

- **EPSG:32629 (UTM 29N):** incorrect for Western Area; it applies to the eastern part of
  the country. Superseded by the amendment above.
- **`geography` type with spheroidal area:** rejected; less control over the cadastral
  measurement basis and weaker support for some predicates used here. Remains a candidate
  for the national zone-spanning problem in ADR-0009.
- **Storing in a projected CRS:** rejected; complicates GNSS ingestion and web mapping,
  and would bake the zone problem into the schema.
- **Text coordinates:** prohibited.
