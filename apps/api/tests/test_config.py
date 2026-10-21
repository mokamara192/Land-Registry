"""Configuration guard-rail tests.

These encode decisions that must not drift silently: the canonical storage CRS
(ADR-0002) and the public owner-name disclosure default (ADR-0010).
"""

from __future__ import annotations

import pytest
from app.core.config import OwnerNameDisclosure, Settings
from pydantic import ValidationError


def _settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "postgres_password": "test-only",
        "s3_access_key": "test-only",
        "s3_secret_key": "test-only-secret",
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


class TestGisConfiguration:
    def test_storage_srid_defaults_to_4326(self) -> None:
        assert _settings().gis_storage_srid == 4326

    def test_storage_srid_cannot_be_changed(self) -> None:
        """ADR-0002 locks canonical storage to EPSG:4326."""
        with pytest.raises(ValidationError) as exc_info:
            _settings(gis_storage_srid=3857)
        assert "4326" in str(exc_info.value)

    def test_pr1_measurement_srid_is_utm_28n(self) -> None:
        """Western Area sits near 13.2 W, inside UTM zone 28N — not 29N."""
        assert _settings().gis_measurement_srid == 32628

    def test_measurement_srid_is_configurable(self) -> None:
        """ADR-0009: the measurement CRS must not be hard-coded."""
        assert _settings(gis_measurement_srid=32629).gis_measurement_srid == 32629

    def test_zone_guard_band_covers_western_area(self) -> None:
        settings = _settings()
        freetown_longitude = -13.2
        assert (
            settings.gis_measurement_zone_min_lon
            <= freetown_longitude
            <= settings.gis_measurement_zone_max_lon
        )


class TestPublicDisclosurePolicy:
    def test_owner_name_masking_is_the_default(self) -> None:
        assert _settings().public_owner_name_disclosure is OwnerNameDisclosure.MASKED

    def test_full_disclosure_is_rejected_in_pr1(self) -> None:
        """ADR-0010: FULL public disclosure is not permitted in PR1."""
        with pytest.raises(ValidationError) as exc_info:
            _settings(public_owner_name_disclosure="FULL")
        assert "not permitted in PR1" in str(exc_info.value)

    @pytest.mark.parametrize("policy", ["MASKED", "FIXED", "HIDDEN"])
    def test_other_policies_are_accepted(self, policy: str) -> None:
        assert _settings(public_owner_name_disclosure=policy).public_owner_name_disclosure


class TestPrototypeGuardRails:
    def test_prototype_mode_is_on_by_default(self) -> None:
        assert _settings().is_prototype is True

    def test_issuing_authority_is_the_prototype_label(self) -> None:
        authority = _settings().certificate_issuing_authority
        assert authority == "SL-DLRBVP Prototype Registry Authority"

    def test_issuing_authority_does_not_name_a_real_body(self) -> None:
        """A prototype certificate must not look officially issued."""
        authority = _settings().certificate_issuing_authority.lower()
        for forbidden in ("ministry of lands", "national land commission", "government of sierra"):
            assert forbidden not in authority


class TestDerivedValues:
    def test_database_url_uses_asyncpg(self) -> None:
        assert _settings().database_url.startswith("postgresql+asyncpg://")

    def test_secrets_are_not_exposed_by_repr(self) -> None:
        """A settings dump must never leak credentials into a log line."""
        rendered = repr(_settings(postgres_password="super-secret-value"))
        assert "super-secret-value" not in rendered

    def test_managed_buckets_cover_all_three_stores(self) -> None:
        assert len(set(_settings().managed_buckets)) == 3

    def test_cors_origins_parse_into_a_list(self) -> None:
        settings = _settings(api_cors_origins="http://a.test, http://b.test ,")
        assert settings.cors_origin_list == ["http://a.test", "http://b.test"]
