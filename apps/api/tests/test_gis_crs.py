"""The single CRS-resolution boundary and its configuration guards (no database)."""

from __future__ import annotations

import pytest
from app.core.config import Settings
from app.core.errors import ConfigurationError
from app.db.errors import translate_db_error
from app.gis.crs import resolve_measurement_crs, utm_zone_longitude_band
from pydantic import ValidationError


def _settings(**overrides: object) -> Settings:
    return Settings(
        **{
            "postgres_password": "test-only",
            "s3_access_key": "test-only",
            "s3_secret_key": "test-only-secret",
            **overrides,
        }
    )


class TestUtmBand:
    @pytest.mark.parametrize(
        ("srid", "band"),
        [
            (32628, (-18.0, -12.0)),
            (32629, (-12.0, -6.0)),
            (32601, (-180.0, -174.0)),
            (32760, (174.0, 180.0)),
        ],
    )
    def test_known_zones(self, srid: int, band: tuple[float, float]) -> None:
        assert utm_zone_longitude_band(srid) == band

    @pytest.mark.parametrize("srid", [4326, 3857, 32600, 32661, 2154])
    def test_non_utm_is_none(self, srid: int) -> None:
        assert utm_zone_longitude_band(srid) is None


class TestResolveMeasurementCrs:
    def test_pr1_defaults(self) -> None:
        crs = resolve_measurement_crs(_settings())
        assert (crs.storage_srid, crs.measurement_srid) == (4326, 32628)
        assert (crs.zone_min_lon, crs.zone_max_lon) == (-18.0, -12.0)
        assert crs.contains_longitude(-13.2)  # Freetown
        assert not crs.contains_longitude(-11.0)  # eastern Sierra Leone, zone 29N
        assert not crs.contains_longitude(-12.0)  # zone boundary belongs to 29N

    def test_configured_band_is_narrowed_to_the_utm_zone(self) -> None:
        crs = resolve_measurement_crs(
            _settings(gis_measurement_zone_min_lon=-20.0, gis_measurement_zone_max_lon=-13.0)
        )
        assert (crs.zone_min_lon, crs.zone_max_lon) == (-18.0, -13.0)

    def test_band_outside_the_zone_is_a_configuration_error(self) -> None:
        settings = _settings(gis_measurement_zone_min_lon=-11.0, gis_measurement_zone_max_lon=-7.0)
        with pytest.raises(ConfigurationError):
            resolve_measurement_crs(settings)

    def test_the_srid_is_configuration_not_a_constant(self) -> None:
        crs = resolve_measurement_crs(
            _settings(
                gis_measurement_srid=32629,
                gis_measurement_zone_min_lon=-12.0,
                gis_measurement_zone_max_lon=-6.0,
            )
        )
        assert crs.measurement_srid == 32629


class TestSettingsGuards:
    @pytest.mark.parametrize("srid", [4326, 3857, 900913])
    def test_measurement_srid_must_be_projected_utm(self, srid: int) -> None:
        with pytest.raises(ValidationError):
            _settings(gis_measurement_srid=srid)

    def test_zone_band_must_be_ordered(self) -> None:
        with pytest.raises(ValidationError):
            _settings(gis_measurement_zone_min_lon=-12.0, gis_measurement_zone_max_lon=-18.0)

    def test_near_duplicate_threshold_is_bounded(self) -> None:
        with pytest.raises(ValidationError):
            _settings(gis_near_duplicate_iou=0.3)


class _FakeDriverError(Exception):
    def __init__(self, sqlstate: str, constraint: str | None = None) -> None:
        super().__init__("driver message that must never reach a client")
        self.sqlstate = sqlstate
        self.constraint_name = constraint


class _Wrapped(Exception):
    def __init__(self, orig: Exception) -> None:
        super().__init__("wrapped")
        self.orig = orig


class TestDbErrorTranslation:
    @pytest.mark.parametrize(
        ("sqlstate", "constraint", "code", "status"),
        [
            ("23505", "parcels_parcel_ref_key", "duplicate_parcel_ref", 409),
            ("23505", "something_else", "duplicate_record", 409),
            ("23503", None, "reference_not_found", 422),
            ("23P01", "parcels_no_interior_overlap", "spatial_conflict", 409),
            ("23514", "parcels_within_measurement_zone", "geometry_outside_measurement_zone", 422),
            ("23514", "parcels_geometry_valid", "geometry_invalid", 422),
            ("23514", "persons_prototype_synthetic_only", "constraint_violation", 422),
            ("55000", None, "invalid_state", 409),
        ],
    )
    def test_mapping(self, sqlstate: str, constraint: str | None, code: str, status: int) -> None:
        translated = translate_db_error(_Wrapped(_FakeDriverError(sqlstate, constraint)))  # type: ignore[arg-type]
        assert translated is not None
        assert (translated.code, translated.http_status) == (code, status)
        assert "driver message" not in translated.safe_message

    def test_unrelated_errors_are_not_translated(self) -> None:
        assert translate_db_error(_Wrapped(_FakeDriverError("08006"))) is None  # type: ignore[arg-type]
