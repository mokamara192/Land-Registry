# ADR-0009 — National cadastral CRS strategy (follow-up requirement)

**Status:** Open — requirement recorded, decision deferred beyond PR1
**Date:** 2026-10-08 · **Milestone:** raised at PR1-M0 · **Related:** ADR-0002

> **LEGAL / SURVEYING AUTHORITY VALIDATION REQUIRED**
> The authoritative cadastral coordinate reference system for Sierra Leone must be
> confirmed by the national surveying and mapping authority and qualified legal counsel
> before any production deployment. Nothing in this ADR asserts what that CRS is.

## Context

Sierra Leone spans two UTM zones:

| Zone | EPSG (WGS 84) | Longitude band | Covers |
|---|---|---|---|
| UTM 28N | 32628 | 18°W – 12°W | Western Area, Freetown (~13.2°W), western districts |
| UTM 29N | 32629 | 12°W – 6°W | Eastern districts |

PR1 is scoped to Western Area Urban and Western Area Rural, so a single measurement CRS
(EPSG:32628) is correct and sufficient, as decided in ADR-0002. A nationwide platform
cannot use one UTM zone for the whole country: parcels measured in the wrong zone
accumulate scale distortion that grows with distance from the zone's central meridian,
which is unacceptable for cadastral area figures that may carry legal or fiscal weight.

A cadastral registry also needs a *stable, declared* measurement basis. Area figures
printed on certificates must be reproducible years later, which means the CRS used for
each parcel must be recorded, not inferred at query time from whatever the current
configuration happens to be.

## Requirement (what a future decision must satisfy)

1. **Authoritative CRS determination.** Establish the official national cadastral CRS or
   projection system with the national surveying authority. Candidate families to
   evaluate: a national grid / single-projection system (e.g. a Transverse Mercator with
   a national central meridian), zone-aware UTM (28N/29N selected per parcel), or an
   equal-area projection for area computation specifically.
2. **Zone-aware or national-grid transformation.** If UTM is retained, measurement must
   select the projection from parcel location rather than from a global setting.
3. **Per-parcel provenance.** Persist the CRS actually used for each stored measurement
   (e.g. `parcels.measurement_srid`), so historical area and perimeter values remain
   explainable and reproducible.
4. **Boundary handling.** Define behaviour for parcels near the 12°W zone boundary, and
   for any parcel whose geometry crosses it.
5. **Recomputation and versioning.** Provide a migration path that recomputes existing
   measurements under a new CRS decision while preserving the previously certified
   figures, since those appear on already-issued certificates and in ledger anchors.
6. **Certificate implications.** Decide whether a certificate states the measurement
   basis, and how a recomputed area interacts with an already-anchored record hash.
7. **Geodetic datum question.** Confirm whether WGS 84 is the accepted datum for cadastral
   work, or whether a local/regional datum and a documented transformation are required.
8. **Tolerance policy.** Define the acceptable discrepancy between a field survey figure
   and the system-computed figure, and what happens when they disagree.

## Current state in PR1 (what already supports this)

- Storage is canonically EPSG:4326, so no schema change is needed to adopt a different
  measurement strategy.
- Measurement SRID is configuration (`GIS_MEASUREMENT_SRID`), not a literal, and all
  measurement is funnelled through one `GisValidationService`.
- The GIS validation pipeline rejects geometry whose centroid falls outside the configured
  zone's valid longitude band, so PR1 cannot silently mis-measure an out-of-zone parcel.
- `area_sqm` and `perimeter_m` are stored values, so a recomputation job is feasible.

These are deliberate affordances for this future decision, not a solution to it.

## Consequences of deferring

- PR1 is correct only for the Western Area. It must not be represented as nationally
  accurate for measurement.
- Any expansion of seed or demo data beyond the Western Area requires this ADR to be
  resolved first, or at minimum the addition of per-parcel zone selection.
- The measurement basis is not currently recorded per parcel, so if the CRS decision
  changes, historical figures must be recomputed rather than reinterpreted. Adding
  `measurement_srid` is the first implementation step whenever this is picked up.

## Decision

**Deferred.** No national CRS decision is taken at PR1. This ADR exists so the constraint
is visible, is not mistaken for an oversight, and is resolved before any nationwide
deployment or any extension of the prototype beyond the Western Area.
