"""Bounded wire contracts; signed manifests retain their original UTF-8 bytes."""

import base64
import hashlib
import json
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

IntegerText = Annotated[str, Field(pattern=r"^(0|[1-9][0-9]{0,18})$")]
PositiveText = Annotated[str, Field(pattern=r"^[1-9][0-9]{0,18}$")]
DecimalText = Annotated[str, Field(pattern=r"^-?\d{1,15}(\.\d{1,15})?$", max_length=32)]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class Closed(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class Point(Closed):
    id: UUID
    x: DecimalText
    y: DecimalText
    z: DecimalText | None
    sourceSrid: Annotated[int, Field(strict=True, ge=1, le=999999)] | None
    sourceCrs: Annotated[str, Field(min_length=1, max_length=200)]
    axes: Literal["LONGITUDE_LATITUDE", "EASTING_NORTHING"]
    unit: Literal["degree", "m"]
    verticalDatum: Annotated[str, Field(max_length=200)] | None
    accuracyM: DecimalText | None
    method: Annotated[str, Field(min_length=1, max_length=100)]
    observedAt: AwareDatetime
    role: Literal["OBSERVATION", "RING_CLOSURE"]

    @model_validator(mode="after")
    def frame(self):
        if self.accuracyM is not None and Decimal(self.accuracyM) < 0:
            raise ValueError("Accuracy cannot be negative")
        if (self.axes == "LONGITUDE_LATITUDE") != (self.unit == "degree"):
            raise ValueError("Axes and units differ")
        if self.sourceSrid == 4326 and (
            self.axes != "LONGITUDE_LATITUDE"
            or abs(Decimal(self.x)) > 180
            or abs(Decimal(self.y)) > 90
        ):
            raise ValueError("Invalid WGS84 observation")
        return self


class Attachment(Closed):
    fileId: UUID
    sha256: Digest
    byteLength: PositiveText
    mediaType: Literal["image/jpeg", "image/png", "application/pdf"]
    purpose: Literal["PHOTO", "SURVEY_PLAN"]

    @model_validator(mode="after")
    def length(self):
        if int(self.byteLength) > 10 * 1024 * 1024:
            raise ValueError("Attachment exceeds intake bound")
        return self


class Manifest(Closed):
    schema_code: Literal["SL-DLRBVP_SURVEY_V1"] = Field(alias="schema")
    operationId: UUID
    principalId: UUID
    deviceId: UUID
    keyVersion: Literal["1"]
    surveyId: UUID
    assignmentVersion: PositiveText
    policyVersionId: UUID
    baseVersionId: UUID | None
    offlineGrantIds: Annotated[list[UUID], Field(min_length=1, max_length=64)]
    capturedFrom: AwareDatetime
    capturedUntil: AwareDatetime
    points: Annotated[list[Point], Field(min_length=4, max_length=1000)]
    attachments: Annotated[list[Attachment], Field(max_length=20)]
    notes: Annotated[str, Field(max_length=4000)]
    landmarks: Annotated[str, Field(max_length=2000)]
    neighboringParcels: Annotated[str, Field(max_length=2000)]

    @model_validator(mode="after")
    def coherent(self):
        if self.capturedUntil < self.capturedFrom:
            raise ValueError("Capture interval reversed")
        if len(set(self.offlineGrantIds)) != len(self.offlineGrantIds):
            raise ValueError("Repeated grants")
        if len({p.id for p in self.points}) != len(self.points):
            raise ValueError("Repeated point identifiers")
        if len({a.fileId for a in self.attachments}) != len(self.attachments):
            raise ValueError("Repeated attachment identifiers")
        first, last = self.points[0], self.points[-1]
        if last.role != "RING_CLOSURE" or last.method != "DERIVED_RING_CLOSURE":
            raise ValueError("Explicit derived closure required")
        if (first.x, first.y, first.z) != (last.x, last.y, last.z):
            raise ValueError("Ring closure differs")
        if len({(Decimal(p.x), Decimal(p.y)) for p in self.points[:-1]}) < 3:
            raise ValueError("Three distinct observations required")
        for point in self.points:
            if (point.sourceSrid, point.axes, point.unit, point.sourceCrs) != (
                first.sourceSrid,
                first.axes,
                first.unit,
                first.sourceCrs,
            ) or not self.capturedFrom <= point.observedAt <= self.capturedUntil:
                raise ValueError("Inconsistent capture frame or interval")
        if any(point.role != "OBSERVATION" for point in self.points[:-1]):
            raise ValueError("Only the final point can be a derived closure")
        return self


class Submission(Closed):
    manifest: Annotated[str, Field(min_length=1, max_length=1_048_576)]
    signature: Annotated[str, Field(min_length=88, max_length=88)]


class DeviceChallenge(Closed):
    publicKey: Annotated[str, Field(min_length=44, max_length=44)]


class DeviceEnrollment(DeviceChallenge):
    challengeId: UUID
    signature: Annotated[str, Field(min_length=88, max_length=88)]


class GrantRequest(Closed):
    deviceId: UUID
    assignmentVersion: PositiveText


class UploadRequest(Attachment, GrantRequest):
    surveyId: UUID


def binary(value: str, length: int) -> bytes:
    decoded = base64.b64decode(value, validate=True)
    if len(decoded) != length or base64.b64encode(decoded).decode() != value:
        raise ValueError("Noncanonical binary encoding")
    return decoded


def exact_manifest(value: str) -> tuple[Manifest, bytes, str]:
    def unique(pairs):
        output = {}
        for key, item in pairs:
            if key in output:
                raise ValueError("Duplicate JSON member")
            output[key] = item
        return output

    raw = value.encode("utf-8")
    if len(raw) > 1_048_576:
        raise ValueError("Manifest too large")
    parsed = json.loads(value, object_pairs_hook=unique)
    manifest = Manifest.model_validate(parsed)
    return manifest, raw, hashlib.sha256(raw).hexdigest()


class Assignment(Closed):
    surveyId: UUID
    caseId: UUID
    parcelId: UUID
    reference: str
    assignmentVersion: PositiveText
    policyVersionId: UUID
    submittedVersionId: UUID | None
    acceptedVersionId: UUID | None
    state: str
    version: PositiveText


class Receipt(Closed):
    operationId: UUID
    surveyId: UUID
    state: Literal["ACCEPTED", "CONFLICT", "SERVER_VALIDATING", "AUTHORIZATION_REQUIRED"]
    versionId: UUID | None
    serverVersionId: UUID | None
    sequence: IntegerText
    reason: str | None


class Envelope[T](BaseModel):
    success: Literal[True]
    data: T
    correlationId: UUID


class Assignments(Closed):
    assignments: list[Assignment]
    nextSurveyId: UUID | None = None


class Challenge(Closed):
    challengeId: UUID
    bytes: str
    expiresAt: datetime


class Device(Closed):
    deviceId: UUID
    keyVersion: Literal["1"]


class OfflineGrant(Closed):
    token: str
    publicKey: str


class UploadStatus(Closed):
    uploadId: UUID
    completedLength: IntegerText
    state: Literal["UPLOADING", "QUARANTINED", "VALIDATING", "FINALIZED", "REJECTED", "EXPIRED"]
