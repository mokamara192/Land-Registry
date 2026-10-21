"""Pydantic response models for the health endpoints.

These mirror `packages/shared-types/src/health.ts`. The Python models are
authoritative; the TypeScript types exist for client convenience.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class DependencyCheckResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str = Field(description="Stable machine name of the dependency.")
    status: Literal["up", "down", "degraded", "skipped"]
    latency_ms: float | None = Field(default=None, alias="latencyMs")
    required: bool = Field(description="Whether readiness depends on this check.")
    detail: str | None = Field(default=None, description="Short, sanitised explanation.")


class LivenessResponse(BaseModel):
    """Liveness: the process is running and able to answer."""

    status: Literal["alive"] = "alive"
    service: str
    version: str
    environment: str
    prototype: Literal[True] = True


class ReadinessResponse(BaseModel):
    """Readiness: every required dependency has been probed successfully."""

    model_config = ConfigDict(populate_by_name=True)

    status: Literal["ready", "not_ready"]
    service: str
    version: str
    environment: str
    prototype: Literal[True] = True
    checked_at: str = Field(alias="checkedAt")
    total_latency_ms: float = Field(alias="totalLatencyMs")
    checks: list[DependencyCheckResponse]


class PrototypeInfoResponse(BaseModel):
    """Non-sensitive configuration summary, useful for the M1 status page.

    Deliberately excludes every credential and connection string. It reports
    policy and configuration *choices*, not secrets.
    """

    model_config = ConfigDict(populate_by_name=True)

    service: str
    version: str
    environment: str
    prototype: bool
    disclaimer: str
    issuing_authority: str = Field(alias="issuingAuthority")
    gis_storage_srid: int = Field(alias="gisStorageSrid")
    gis_measurement_srid: int = Field(alias="gisMeasurementSrid")
    gis_measurement_note: str = Field(alias="gisMeasurementNote")
    public_owner_name_disclosure: str = Field(alias="publicOwnerNameDisclosure")
    fabric_enabled: bool = Field(alias="fabricEnabled")
    milestone: str
