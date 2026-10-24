"""PR1-M4 application and private-document API contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.gis import LandUse, TenureType


class RequestModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")


class ResponseModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


ApplicationStatus = Literal[
    "DRAFT",
    "READY_FOR_SUBMISSION",
    "SUBMITTED",
    "UNDER_REVIEW",
    "SURVEY_CORRECTION_REQUESTED",
    "SURVEY_ACCEPTED",
    "REGISTERED",
    "REJECTED",
]
DocumentType = Literal[
    "PROOF_OF_CLAIM",
    "DEED_OR_AGREEMENT",
    "SURVEY_SUPPORT",
    "IDENTITY_SUPPORT",
    "CONSENT_SUPPORT",
    "MISCELLANEOUS",
]
DocumentStatus = Literal["ACTIVE", "REMOVE_PENDING", "REMOVED"]


class ApplicationDraftInput(RequestModel):
    applicant_name: str | None = Field(default=None, alias="applicantName", max_length=200)
    contact_email: str | None = Field(default=None, alias="contactEmail", max_length=254)
    contact_phone: str | None = Field(default=None, alias="contactPhone", max_length=40)
    district_code: str | None = Field(default=None, alias="districtCode", pattern=r"^[A-Z]{2,6}$")
    community_code: str | None = Field(default=None, alias="communityCode", max_length=40)
    property_description: str | None = Field(
        default=None, alias="propertyDescription", max_length=4000
    )
    approximate_location: str | None = Field(
        default=None, alias="approximateLocation", max_length=1000
    )
    proposed_land_use: LandUse | None = Field(default=None, alias="proposedLandUse")
    proposed_tenure_type: TenureType | None = Field(
        default=None,
        alias="proposedTenureType",
        description="Prototype placeholder only. LEGAL VALIDATION REQUIRED.",
    )
    acquisition_basis: str | None = Field(default=None, alias="acquisitionBasis", max_length=1000)
    neighbour_descriptions: str | None = Field(
        default=None, alias="neighbourDescriptions", max_length=2000
    )
    supporting_notes: str | None = Field(default=None, alias="supportingNotes", max_length=2000)
    provisional_geometry: dict[str, Any] | None = Field(
        default=None,
        alias="provisionalGeometry",
        description="Approximate citizen location only; never cadastral survey or registered parcel geometry.",
    )

    @field_validator("contact_email")
    @classmethod
    def _email_shape(cls, value: str | None) -> str | None:
        if value is not None and ("@" not in value or value.startswith("@") or value.endswith("@")):
            raise ValueError("contactEmail must be a valid email address.")
        return value


class ApplicationUpdateInput(ApplicationDraftInput):
    expected_version: int = Field(alias="expectedVersion", ge=1)


class ApplicationSubmitInput(RequestModel):
    expected_version: int = Field(alias="expectedVersion", ge=1)


class ApplicationDocumentResponse(ResponseModel):
    id: UUID
    document_type: DocumentType = Field(alias="documentType")
    version_no: int = Field(alias="versionNo")
    original_filename: str = Field(alias="originalFilename")
    content_type: str = Field(alias="contentType")
    size_bytes: int = Field(alias="sizeBytes")
    sha256: str
    status: DocumentStatus
    uploaded_at: datetime = Field(alias="uploadedAt")
    # Object key, storage bucket and ETag are intentionally absent.


class ApplicationEventResponse(ResponseModel):
    event_type: str = Field(alias="eventType")
    occurred_at: datetime = Field(alias="occurredAt")
    # No event_data: it may later hold internal/audit-only fields.


class SubmissionRequirementsResponse(ResponseModel):
    complete: bool
    missing_fields: list[str] = Field(alias="missingFields")
    missing_document_types: list[str] = Field(alias="missingDocumentTypes")
    provisional_geometry_valid: bool | None = Field(default=None, alias="provisionalGeometryValid")


class ApplicationResponse(ResponseModel):
    id: UUID
    reference_no: str = Field(alias="referenceNo")
    status: ApplicationStatus
    version: int
    district_code: str | None = Field(default=None, alias="districtCode")
    community_code: str | None = Field(default=None, alias="communityCode")
    applicant_name: str | None = Field(default=None, alias="applicantName")
    contact_email: str | None = Field(default=None, alias="contactEmail")
    contact_phone: str | None = Field(default=None, alias="contactPhone")
    property_description: str | None = Field(default=None, alias="propertyDescription")
    approximate_location: str | None = Field(default=None, alias="approximateLocation")
    proposed_land_use: str | None = Field(default=None, alias="proposedLandUse")
    proposed_tenure_type: str | None = Field(default=None, alias="proposedTenureType")
    acquisition_basis: str | None = Field(default=None, alias="acquisitionBasis")
    neighbour_descriptions: str | None = Field(default=None, alias="neighbourDescriptions")
    supporting_notes: str | None = Field(default=None, alias="supportingNotes")
    provisional_geometry: dict[str, Any] | None = Field(default=None, alias="provisionalGeometry")
    provisional_geometry_report: dict[str, Any] | None = Field(
        default=None, alias="provisionalGeometryReport"
    )
    submitted_at: datetime | None = Field(default=None, alias="submittedAt")
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")
    status_label: str = Field(default="", alias="statusLabel")
    registered_parcel_ref: str | None = Field(default=None, alias="registeredParcelRef")
    integrity_record_label: str | None = Field(
        default=None,
        alias="integrityRecordLabel",
        description=(
            "PR1-M7 plain-language status of the registered parcel's prototype ledger "
            "integrity record. No transaction IDs, hashes or diagnostics are exposed."
        ),
    )
    decision_reason: str | None = Field(
        default=None,
        alias="decisionReason",
        description="Citizen-facing registration rejection reason only. No internal notes.",
    )
    documents: list[ApplicationDocumentResponse]
    events: list[ApplicationEventResponse]
    submission_requirements: SubmissionRequirementsResponse = Field(alias="submissionRequirements")
    notice: str = (
        "PROTOTYPE — this is a land-registration application, not a registered parcel, "
        "ownership record, certificate or legally binding title."
    )


class ApplicationListResponse(ResponseModel):
    items: list[ApplicationResponse]
    page: int
    page_size: int = Field(alias="pageSize")
    total: int


class DocumentUploadResponse(ResponseModel):
    document: ApplicationDocumentResponse
    application_version: int = Field(alias="applicationVersion")


class DocumentDownloadResponse(ResponseModel):
    url: str
    expires_in_seconds: int = Field(alias="expiresInSeconds")


class DocumentDeleteInput(RequestModel):
    expected_version: int = Field(alias="expectedVersion", ge=1)
