"""Application configuration.

Every setting comes from the environment. Nothing is hard-coded, and no secret
has a usable default. Settings are validated at startup so a misconfigured
deployment fails immediately and loudly rather than halfway through a request.
"""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class OwnerNameDisclosure(StrEnum):
    """Public disclosure policy for an owner's name (ADR-0010).

    MASKED is the PR1 default. FULL must not be used in PR1 and is present only
    so an authorised deployment can change policy after legal/privacy validation.
    """

    MASKED = "MASKED"
    FIXED = "FIXED"
    HIDDEN = "HIDDEN"
    FULL = "FULL"


class Settings(BaseSettings):
    """Validated application settings."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ------------------------------------------------------------------
    # Prototype guard rails
    # ------------------------------------------------------------------
    sl_environment: str = Field(default="prototype")
    sl_prototype_mode: bool = Field(default=True)
    certificate_issuing_authority: str = Field(
        default="SL-DLRBVP Prototype Registry Authority",
    )

    service_name: str = Field(default="sl-dlrbvp-api")

    # ------------------------------------------------------------------
    # Database (PostgreSQL + PostGIS)
    # ------------------------------------------------------------------
    postgres_host: str = Field(default="postgis")
    postgres_port: int = Field(default=5432)
    postgres_db: str = Field(default="sl_dlrbvp")
    postgres_user: str = Field(default="sl_dlrbvp_app")
    postgres_password: SecretStr = Field(default=SecretStr(""))

    # ------------------------------------------------------------------
    # GIS (ADR-0002 / ADR-0009)
    # ------------------------------------------------------------------
    gis_storage_srid: int = Field(default=4326)
    # PR1: EPSG:32628 = WGS 84 / UTM zone 28N, correct for the Western Area.
    # NOT a nationwide value. Sierra Leone spans UTM 28N and 29N; see ADR-0009.
    gis_measurement_srid: int = Field(default=32628)
    gis_measurement_zone_min_lon: float = Field(default=-18.0)
    gis_measurement_zone_max_lon: float = Field(default=-12.0)
    # Near-duplicate threshold: intersection-over-union at or above which an
    # overlapping submission is reported as NEAR_DUPLICATE rather than OVERLAP.
    # 0.98 is the value approved in PR1-M0-PLANNING §16.2. It is a ratio of
    # areas, not a coordinate tolerance, so it does not depend on the CRS.
    gis_near_duplicate_iou: float = Field(default=0.98, gt=0.5, le=1.0)
    # Upper bound on vertices per submitted polygon: refuses pathological
    # payloads before they reach PostGIS.
    gis_max_vertices: int = Field(default=1000, ge=4, le=10_000)

    # ------------------------------------------------------------------
    # Keycloak (identity). Enforcement lands in PR1-M2; M1 only probes health.
    # ------------------------------------------------------------------
    keycloak_internal_url: str = Field(default="http://keycloak:8080")
    keycloak_public_url: str = Field(default="http://localhost:8080")
    keycloak_realm: str = Field(default="sl-dlrbvp")
    keycloak_api_audience: str = Field(default="sl-dlrbvp-api")
    keycloak_web_client_id: str = Field(default="sl-dlrbvp-web")
    keycloak_mobile_client_id: str = Field(default="sl-dlrbvp-mobile")

    # --- Deep identity readiness probe (PROTOTYPE ONLY) ---
    # Readiness mints a real token to prove the realm is actually usable, not
    # merely running. That needs the test-harness client and a synthetic user's
    # password. Both are absent in any non-prototype environment, and the probe
    # then reports "skipped" rather than failing. See
    # app/services/identity_readiness.py and SECURITY.md.
    keycloak_test_client_id: str = Field(default="sl-dlrbvp-test-harness")
    keycloak_test_client_secret: SecretStr = Field(default=SecretStr(""))
    keycloak_probe_user_password: SecretStr = Field(default=SecretStr(""))

    # --- Server-side identity administration (PR2-M1, ADR-0018) ---
    # A confidential service-account client holding only the realm-management roles
    # needed to view and manage users. Used by the API (user administration) and the
    # identity seed, never by a browser or mobile client. Empty secret disables user
    # administration: those endpoints answer 503 rather than guessing.
    keycloak_admin_service_client_id: str = Field(default="sl-dlrbvp-admin-service")
    keycloak_admin_service_client_secret: SecretStr = Field(default=SecretStr(""))

    # ------------------------------------------------------------------
    # Object storage (S3-compatible — see ADR-0012)
    # ------------------------------------------------------------------
    s3_internal_endpoint: str = Field(default="http://objectstore:8333")
    s3_public_endpoint: str = Field(default="http://localhost:8333")
    s3_region: str = Field(default="us-east-1")
    s3_access_key: SecretStr = Field(default=SecretStr(""))
    s3_secret_key: SecretStr = Field(default=SecretStr(""))
    s3_bucket_documents: str = Field(default="sl-dlrbvp-documents")
    s3_bucket_photos: str = Field(default="sl-dlrbvp-survey-photos")
    s3_bucket_certificates: str = Field(default="sl-dlrbvp-certificates")
    s3_presign_expiry_seconds: int = Field(default=300, ge=30, le=900)

    # ------------------------------------------------------------------
    # API behaviour
    # ------------------------------------------------------------------
    api_log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(default="INFO")
    api_log_format: Literal["json", "console"] = Field(default="json")
    api_cors_origins: str = Field(default="http://localhost:3000")
    api_max_document_bytes: int = Field(default=10_485_760)
    api_max_photo_bytes: int = Field(default=8_388_608)
    # M4: deliberately small, configurable prototype requirement. It is not a
    # statutory Sierra Leone document checklist. Values are validated by the
    # application service against its controlled document-type vocabulary.
    application_required_document_types: str = Field(default="PROOF_OF_CLAIM")

    public_owner_name_disclosure: OwnerNameDisclosure = Field(
        default=OwnerNameDisclosure.MASKED,
    )

    # ------------------------------------------------------------------
    # Hyperledger Fabric anchoring (PR1-M7, ADR-0003, ADR-0015)
    # The API never holds a Fabric identity: it calls the internal adapter.
    # ------------------------------------------------------------------
    fabric_enabled: bool = Field(default=False)
    fabric_channel: str = Field(default="landchannel")
    fabric_chaincode: str = Field(default="landregistry")
    fabric_adapter_url: str = Field(default="http://fabric-gateway:8080")
    fabric_adapter_token: SecretStr = Field(default=SecretStr(""))
    # Durable anchor worker. Backoff: min(base * 2**(attempt-1), cap) seconds,
    # no jitter (single worker in PR1). After max attempts -> FAILED_PERMANENT
    # (RETRY_EXHAUSTED); an officer may request a retry.
    anchor_worker_poll_seconds: float = Field(default=5.0, ge=0.2, le=300)
    anchor_retry_base_seconds: float = Field(default=5.0, ge=0.1, le=600)
    anchor_retry_cap_seconds: float = Field(default=300.0, ge=1, le=86_400)
    anchor_max_attempts: int = Field(default=20, ge=1, le=1000)
    # Claim lease. A worker that dies mid-attempt loses its claim after this.
    anchor_lease_seconds: float = Field(default=180.0, ge=10, le=3600)

    # ------------------------------------------------------------------
    # Prototype certificates and public verification (PR1-M8, ADR-0016)
    # ------------------------------------------------------------------
    # Base URL of the PUBLIC verification page (the web portal). The QR code on
    # a certificate encodes `<base>/verify/<opaque id>` and nothing else.
    public_verification_base_url: str = Field(default="http://localhost:3000")
    # In-process sliding-window limits (per minute). Single-instance PR1 limitation.
    public_verify_rate_per_minute: int = Field(default=120, ge=1, le=10_000)
    public_verify_lookup_rate_per_minute: int = Field(default=30, ge=1, le=10_000)
    public_pdf_check_rate_per_minute: int = Field(default=20, ge=1, le=10_000)
    # Upper bound for a PDF uploaded to the public integrity check.
    public_pdf_check_max_bytes: int = Field(default=2_097_152, ge=1024, le=10_485_760)

    # ------------------------------------------------------------------
    # Validators
    # ------------------------------------------------------------------
    @field_validator("gis_storage_srid")
    @classmethod
    def _storage_srid_must_be_4326(cls, value: int) -> int:
        """Canonical storage CRS is locked by ADR-0002."""
        if value != 4326:
            raise ValueError(
                "gis_storage_srid must be 4326. Canonical geographic storage is "
                "locked by ADR-0002; changing it requires a new ADR."
            )
        return value

    @field_validator("gis_measurement_srid")
    @classmethod
    def _measurement_srid_must_be_utm(cls, value: int) -> int:
        """Metric measurement requires a projected WGS 84 UTM zone (ADR-0002)."""
        if not (32601 <= value <= 32660 or 32701 <= value <= 32760):
            raise ValueError(
                "gis_measurement_srid must be a WGS 84 UTM zone (EPSG:326xx or 327xx). "
                "Measuring in a geographic CRS such as 4326 would yield degrees, not metres."
            )
        return value

    @model_validator(mode="after")
    def _zone_band_must_be_ordered(self) -> Settings:
        if self.gis_measurement_zone_min_lon >= self.gis_measurement_zone_max_lon:
            raise ValueError(
                "gis_measurement_zone_min_lon must be less than gis_measurement_zone_max_lon."
            )
        return self

    @model_validator(mode="after")
    def _fabric_adapter_token_when_enabled(self) -> Settings:
        """An enabled ledger needs a real adapter token; never a guessable default."""
        if self.fabric_enabled and len(self.fabric_adapter_token.get_secret_value()) < 24:
            raise ValueError(
                "FABRIC_ENABLED=true requires FABRIC_ADAPTER_TOKEN of at least 24 characters."
            )
        if self.anchor_retry_cap_seconds < self.anchor_retry_base_seconds:
            raise ValueError("anchor_retry_cap_seconds must be >= anchor_retry_base_seconds.")
        return self

    @field_validator("public_verification_base_url")
    @classmethod
    def _verification_url_shape(cls, value: str) -> str:
        """The QR target must be a plain http(s) origin (+ optional path), nothing else."""
        from urllib.parse import urlsplit

        parts = urlsplit(value)
        if (
            parts.scheme not in ("http", "https")
            or not parts.netloc
            or parts.query
            or parts.fragment
            or "@" in parts.netloc
        ):
            raise ValueError(
                "PUBLIC_VERIFICATION_BASE_URL must be an http(s) URL without credentials, "
                "query or fragment."
            )
        return value.rstrip("/")

    @field_validator("public_owner_name_disclosure")
    @classmethod
    def _reject_full_disclosure_in_prototype(
        cls, value: OwnerNameDisclosure
    ) -> OwnerNameDisclosure:
        """FULL public disclosure is not permitted in PR1 (ADR-0010)."""
        if value is OwnerNameDisclosure.FULL:
            raise ValueError(
                "PUBLIC_OWNER_NAME_DISCLOSURE=FULL is not permitted in PR1. "
                "Public owner-name masking is the approved default (ADR-0010); "
                "widening disclosure is a policy decision requiring legal validation."
            )
        return value

    # NOTE: properties below are deliberately plain @property, NOT Pydantic
    # @computed_field. A computed field enters repr()/model_dump(), which could
    # expose the database password. Keeping these off the model's serialised
    # surface is a tested secret-handling control.
    @property
    def database_url(self) -> str:
        """Async SQLAlchemy URL. Never logged: see the note above."""
        password = self.postgres_password.get_secret_value()
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def keycloak_jwks_url(self) -> str:
        """JWKS endpoint, fetched over the internal network.

        Deliberately built from the INTERNAL URL: the API reaches Keycloak by
        its container name. The issuer below uses the PUBLIC URL, because that
        is what clients see. Those two differing is normal in a containerised
        deployment and is why Keycloak's hostname is pinned.
        """
        base = self.keycloak_internal_url.rstrip("/")
        return f"{base}/realms/{self.keycloak_realm}/protocol/openid-connect/certs"

    @property
    def keycloak_issuer(self) -> str:
        """The exact `iss` value every accepted token must carry.

        Built from the PUBLIC URL because Keycloak's hostname is pinned to it,
        so the issuer is the same whether the token was obtained from the host
        or from inside the Docker network.
        """
        base = self.keycloak_public_url.rstrip("/")
        return f"{base}/realms/{self.keycloak_realm}"

    @property
    def keycloak_authorization_url(self) -> str:
        base = self.keycloak_public_url.rstrip("/")
        return f"{base}/realms/{self.keycloak_realm}/protocol/openid-connect/auth"

    @property
    def keycloak_token_url(self) -> str:
        base = self.keycloak_public_url.rstrip("/")
        return f"{base}/realms/{self.keycloak_realm}/protocol/openid-connect/token"

    @property
    def keycloak_end_session_url(self) -> str:
        base = self.keycloak_public_url.rstrip("/")
        return f"{base}/realms/{self.keycloak_realm}/protocol/openid-connect/logout"

    @property
    def keycloak_health_url(self) -> str:
        """Keycloak exposes health probes on its management port (9000)."""
        base = self.keycloak_internal_url.rstrip("/")
        return f"{base}/realms/{self.keycloak_realm}/.well-known/openid-configuration"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.api_cors_origins.split(",") if origin.strip()]

    @property
    def managed_buckets(self) -> tuple[str, ...]:
        return (
            self.s3_bucket_documents,
            self.s3_bucket_photos,
            self.s3_bucket_certificates,
        )

    @property
    def application_required_document_type_list(self) -> tuple[str, ...]:
        """Configured M4 prototype submission requirements, without blanks."""
        return tuple(
            item.strip().upper()
            for item in self.application_required_document_types.split(",")
            if item.strip()
        )

    @property
    def is_prototype(self) -> bool:
        return self.sl_prototype_mode and self.sl_environment == "prototype"


SettingsDep = Annotated[Settings, "settings"]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached settings accessor used as a FastAPI dependency."""
    return Settings()
