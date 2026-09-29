from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DLRBVP_", extra="forbid", hide_input_in_errors=True
    )
    environment: Literal["development", "test", "staging", "production"]
    database_url: SecretStr
    context_key_id: str = Field(min_length=1, max_length=64)
    context_key_file: Path
    oidc_issuer: str
    oidc_jwks_url: str
    oidc_audience: str = Field(min_length=1)
    allowed_hosts: list[str] = ["localhost", "127.0.0.1", "testserver"]
    jwks_ttl_seconds: int = Field(default=300, ge=5, le=300)
    oidc_introspection_required: bool = True
    oidc_client_id: str = "sl-dlrbvp-api"
    oidc_client_secret_file: Path | None = None
    oidc_allowed_clients: list[str] = ["sl-dlrbvp-web", "sl-dlrbvp-mobile"]
    field_credentials_file: Path | None = None

    @model_validator(mode="after")
    def trusted_endpoints(self):
        local = self.environment in {"development", "test"}
        if self.field_credentials_file is not None and not local:
            raise ValueError("Synthetic field evidence provider is development/test only")
        if not self.oidc_introspection_required and not local:
            raise ValueError("Current IAM assurance cannot be disabled outside local tests")
        if self.oidc_introspection_required and self.oidc_client_secret_file is None:
            raise ValueError("An introspection client credential is required")
        issuer, jwks = urlsplit(self.oidc_issuer), urlsplit(self.oidc_jwks_url)
        for endpoint in (issuer, jwks):
            if (
                not endpoint.hostname
                or endpoint.username
                or endpoint.password
                or endpoint.query
                or endpoint.fragment
            ):
                raise ValueError("OIDC endpoints must be explicit trusted URLs")
            if endpoint.scheme != "https" and not (
                local
                and endpoint.scheme == "http"
                and endpoint.hostname in {"localhost", "127.0.0.1"}
            ):
                raise ValueError("OIDC requires HTTPS outside local development")
        if (issuer.scheme, issuer.netloc) != (jwks.scheme, jwks.netloc):
            raise ValueError("JWKS must use the configured issuer origin")
        database = make_url(self.database_url.get_secret_value())
        if database.drivername != "postgresql+psycopg" or database.username != "dlrbvp_api":
            raise ValueError("API requires its dedicated PostgreSQL runtime role")
        if not local and database.query.get("sslmode") != "verify-full":
            raise ValueError("Nonlocal database connections require verify-full TLS")
        if "*" in self.allowed_hosts or not self.allowed_hosts:
            raise ValueError("Explicit allowed hosts are required")
        return self

    def context_key(self) -> bytes:
        key = bytes.fromhex(self.context_key_file.read_text(encoding="utf-8").strip())
        if len(key) != 32:
            raise ValueError("Context key must contain 32 random bytes")
        return key
