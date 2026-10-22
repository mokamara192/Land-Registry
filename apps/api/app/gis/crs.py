"""The single CRS-resolution boundary (ADR-0002, ADR-0009).

Every spatial query that stores or measures geometry obtains its SRIDs and the
measurement-zone guard from `MeasurementCrs`, resolved here from configuration.
No other module names a measurement SRID. `32628` appears in configuration
defaults and in documentation, never in business logic.

The zone guard is deliberately strict: geometry whose centroid lies outside the
configured measurement zone FAILS with a typed error. It is never measured in
the wrong zone, and PR1 never switches to EPSG:32629 automatically (ADR-0009).
"""

from __future__ import annotations

from dataclasses import dataclass

from app.core.config import Settings
from app.core.errors import ConfigurationError

#: The canonical storage CRS is locked by ADR-0002. Settings refuse anything else.
WGS84_SRID = 4326


def utm_zone_longitude_band(srid: int) -> tuple[float, float] | None:
    """Longitude band [min, max) of a WGS 84 UTM zone SRID, or None if not UTM.

    Mirrors the database function `sl_utm_zone_lon_band`, so the API guard and
    the database trigger agree on what "inside the zone" means.
    """
    if 32601 <= srid <= 32660 or 32701 <= srid <= 32760:
        zone = srid % 100
        return (-180.0 + 6.0 * (zone - 1), -180.0 + 6.0 * zone)
    return None


@dataclass(frozen=True, slots=True)
class MeasurementCrs:
    """Resolved CRS configuration for storage and metric measurement."""

    storage_srid: int
    measurement_srid: int
    #: Effective guard band: configured band intersected with the UTM zone band.
    zone_min_lon: float
    zone_max_lon: float

    def contains_longitude(self, longitude: float) -> bool:
        return self.zone_min_lon <= longitude < self.zone_max_lon

    @property
    def label(self) -> str:
        return f"EPSG:{self.measurement_srid}"


def resolve_measurement_crs(settings: Settings) -> MeasurementCrs:
    """Resolve, and sanity-check, the measurement CRS from settings.

    Raises ConfigurationError when the configured guard band does not overlap
    the measurement SRID's own UTM zone: a configuration that would admit
    geometry the projection cannot measure correctly is refused outright.
    """
    band = utm_zone_longitude_band(settings.gis_measurement_srid)
    if band is None:
        raise ConfigurationError(
            "GIS_MEASUREMENT_SRID must be a WGS 84 UTM zone (EPSG:326xx or 327xx).",
        )
    zone_min = max(settings.gis_measurement_zone_min_lon, band[0])
    zone_max = min(settings.gis_measurement_zone_max_lon, band[1])
    if zone_min >= zone_max:
        raise ConfigurationError(
            "The configured measurement-zone longitude band does not overlap "
            f"EPSG:{settings.gis_measurement_srid}. Correct GIS_MEASUREMENT_ZONE_MIN_LON / "
            "GIS_MEASUREMENT_ZONE_MAX_LON; see ADR-0009.",
        )
    return MeasurementCrs(
        storage_srid=settings.gis_storage_srid,
        measurement_srid=settings.gis_measurement_srid,
        zone_min_lon=zone_min,
        zone_max_lon=zone_max,
    )
