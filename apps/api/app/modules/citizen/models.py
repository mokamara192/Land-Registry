"""Closed citizen projections and explicit private response allowlists."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.modules.registration.models import Envelope, State, Version

# Opaque page cursor: UTC microsecond timestamp, hyphen, lowercase event id.
NOTIFICATION_CURSOR_PATTERN = (
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z-"
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
)
NotificationCursor = Annotated[
    str,
    Field(strict=True, max_length=64, pattern=NOTIFICATION_CURSOR_PATTERN),
]
FractionPart = Annotated[str, Field(strict=True, pattern=r"^(0|[1-9][0-9]{0,17})$")]
CertificateState = Literal[
    "AUTHORIZED", "PREPARING", "PENDING_PROOF", "PREPARED", "FAILED", "INELIGIBLE"
]
LifecycleState = Literal["VALID", "SUSPENDED", "REVOKED", "SUPERSEDED"]


class Closed(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Property(Closed):
    entryId: UUID
    parcelId: UUID
    officialNumber: str | None
    recordState: Literal["PROVISIONAL", "REGISTERED", "RETIRED", "INCIDENT_HELD"]
    rightId: UUID
    rightKind: Literal["OWNERSHIP", "LEASE", "OTHER_VALIDATED_RIGHT"]
    interestModel: Literal["SOLE", "FRACTIONAL", "UNDIVIDED", "COLLECTIVE"]
    tenureTypeId: UUID
    tenureTypeLabel: Annotated[str, Field(max_length=500)]
    capacityCode: Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]{0,63}$")]
    fractionNumerator: FractionPart | None
    fractionDenominator: FractionPart | None
    legalEffect: Literal["OPERATIVE", "PENDING_EFFECT"]


class PropertyPage(Closed):
    items: list[Property]
    hasMore: bool
    nextCursor: UUID | None


class Certificate(Closed):
    certificateId: UUID
    caseId: UUID
    parcelId: UUID
    certificateNumber: str | None
    preparationState: CertificateState
    issuedAt: datetime | None
    publishedAt: datetime | None
    lifecycleState: LifecycleState | None
    verificationReference: UUID
    syntheticOnly: Literal[True]


class CertificatePage(Closed):
    items: list[Certificate]
    hasMore: bool
    nextCursor: UUID | None


class Notification(Closed):
    id: UUID
    caseId: UUID
    reference: str
    sequence: Version
    fromState: State | None
    toState: State
    action: Annotated[str, Field(max_length=200)]
    recordedAt: datetime


class NotificationPage(Closed):
    items: list[Notification]
    hasMore: bool
    nextCursor: NotificationCursor | None


class VerificationResult(Closed):
    reference: UUID
    outcome: Literal["VERIFIED", "ADVERSE", "PENDING", "NOT_DISCLOSED", "NOT_FOUND"]
    certificateNumber: str | None
    preparationState: CertificateState | None
    lifecycleState: LifecycleState | None
    issuedAt: datetime | None
    publishedAt: datetime | None
    proofCheckedAt: datetime | None
    syntheticOnly: Literal[True]


__all__ = [
    "Certificate",
    "CertificatePage",
    "Envelope",
    "Notification",
    "NotificationCursor",
    "NotificationPage",
    "Property",
    "PropertyPage",
    "VerificationResult",
]
