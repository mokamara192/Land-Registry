"""Citizen land-registration applications and private documents (PR1-M4).

All routes require a verified citizen capability *and* application-level BOLA
ownership in the service. A body field cannot choose an applicant, owner,
bucket, object key, status, hash, reference number or registered parcel.

Citizens create and submit here. After submission the record is read-only to
the citizen; officer review and registration (PR1-M6) happen in the officer
router, and the citizen sees only a simple status label, the registered parcel
reference and, for a rejection, the officer's citizen-facing reason. Internal
officer notes are never returned here.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Header, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.security import Principal, require_capability
from app.db.session import get_session
from app.repositories import applications as repo
from app.schemas.applications import (
    ApplicationListResponse,
    ApplicationResponse,
    ApplicationSubmitInput,
    ApplicationUpdateInput,
    DocumentDeleteInput,
    DocumentDownloadResponse,
    DocumentType,
    DocumentUploadResponse,
)
from app.services import applications
from app.services.anchoring import citizen_ledger_label
from app.services.authorization import Capability
from app.services.workflow import citizen_label

router = APIRouter(prefix="/api/v1/applications", tags=["citizen-applications"])

SettingsDependency = Annotated[Settings, Depends(get_settings)]
SessionDependency = Annotated[AsyncSession, Depends(get_session)]
CitizenCreator = Annotated[
    Principal, Depends(require_capability(Capability.APPLICATION_CREATE.value))
]
CitizenReader = Annotated[
    Principal, Depends(require_capability(Capability.APPLICATION_VIEW_OWN.value))
]
CitizenSubmitter = Annotated[
    Principal, Depends(require_capability(Capability.APPLICATION_SUBMIT.value))
]
CitizenDocumentUploader = Annotated[
    Principal, Depends(require_capability(Capability.DOCUMENT_UPLOAD_OWN.value))
]

_AUTH_RESPONSES: dict[int | str, dict[str, str]] = {
    401: {"description": "Missing or invalid bearer token."},
    403: {
        "description": "The caller does not hold the citizen capability or own this application."
    },
}


def _document(row: repo.DocumentRow):
    from app.schemas.applications import ApplicationDocumentResponse

    return ApplicationDocumentResponse(
        id=row.id,
        documentType=row.document_type,
        versionNo=row.version_no,
        originalFilename=row.original_filename,
        contentType=row.content_type,
        sizeBytes=row.size_bytes,
        sha256=row.sha256,
        status=row.status,
        uploadedAt=row.uploaded_at,
    )


def _application(
    app: repo.ApplicationRow,
    documents: list[repo.DocumentRow],
    events: list[repo.EventRow],
    settings: Settings,
) -> ApplicationResponse:
    from app.schemas.applications import ApplicationEventResponse, SubmissionRequirementsResponse

    requirements = applications.submission_requirements(app, documents, settings)
    return ApplicationResponse(
        id=app.id,
        referenceNo=app.reference_no,
        status=app.status,
        version=app.version,
        districtCode=app.district_code,
        communityCode=app.community_code,
        applicantName=app.applicant_name,
        contactEmail=app.contact_email,
        contactPhone=app.contact_phone,
        propertyDescription=app.property_description,
        approximateLocation=app.approximate_location,
        proposedLandUse=app.proposed_land_use,
        proposedTenureType=app.proposed_tenure_type,
        acquisitionBasis=app.acquisition_basis,
        neighbourDescriptions=app.neighbour_descriptions,
        supportingNotes=app.supporting_notes,
        provisionalGeometry=app.provisional_geometry,
        provisionalGeometryReport=app.provisional_geometry_report,
        submittedAt=app.submitted_at,
        createdAt=app.created_at,
        updatedAt=app.updated_at,
        statusLabel=citizen_label(app.status),
        registeredParcelRef=app.registered_parcel_ref,
        integrityRecordLabel=citizen_ledger_label(app.registered_parcel_ledger_status)
        if app.registered_parcel_ledger_status is not None
        else None,
        # Only the citizen-facing registration rejection reason, never internal notes.
        decisionReason=app.rejection_reason if app.status == "REJECTED" else None,
        documents=[_document(document) for document in documents],
        events=[
            ApplicationEventResponse(eventType=event.event_type, occurredAt=event.occurred_at)
            for event in events
        ],
        submissionRequirements=SubmissionRequirementsResponse(
            complete=requirements.complete,
            missingFields=list(requirements.missing_fields),
            missingDocumentTypes=list(requirements.missing_document_types),
            provisionalGeometryValid=requirements.provisional_geometry_valid,
        ),
    )


@router.post(
    "",
    response_model=ApplicationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start a citizen land-registration draft",
    description=(
        "Creates an incomplete DRAFT owned by the authenticated Keycloak subject. It is an "
        "application only: no parcel, ownership, certificate or blockchain transaction is created."
    ),
    responses=_AUTH_RESPONSES,
)
async def create_draft(
    principal: CitizenCreator, session: SessionDependency, settings: SettingsDependency
) -> ApplicationResponse:
    application = await applications.create_draft(session, principal)
    documents, events = await applications.application_details(session, application.id)
    return _application(application, documents, events, settings)


@router.get(
    "",
    response_model=ApplicationListResponse,
    summary="List the authenticated citizen's applications",
    responses=_AUTH_RESPONSES,
)
async def list_applications(
    principal: CitizenReader,
    session: SessionDependency,
    settings: SettingsDependency,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(alias="pageSize", ge=1, le=50)] = 20,
) -> ApplicationListResponse:
    rows, total, documents, events = await applications.list_citizen_applications(
        session, principal, page=page, page_size=page_size
    )
    return ApplicationListResponse(
        items=[_application(row, documents[row.id], events[row.id], settings) for row in rows],
        page=page,
        pageSize=page_size,
        total=total,
    )


@router.get(
    "/{application_id}",
    response_model=ApplicationResponse,
    summary="Read an owned application",
    responses={**_AUTH_RESPONSES, 404: {"description": "Application not found."}},
)
async def get_application(
    application_id: UUID,
    principal: CitizenReader,
    session: SessionDependency,
    settings: SettingsDependency,
) -> ApplicationResponse:
    application, documents, events = await applications.get_application(
        session, principal, application_id
    )
    return _application(application, documents, events, settings)


@router.patch(
    "/{application_id}",
    response_model=ApplicationResponse,
    summary="Save a partial citizen draft with optimistic concurrency",
    responses={**_AUTH_RESPONSES, 409: {"description": "Submitted or stale application."}},
)
async def update_application(
    application_id: UUID,
    body: ApplicationUpdateInput,
    principal: CitizenCreator,
    session: SessionDependency,
    settings: SettingsDependency,
) -> ApplicationResponse:
    patch = body.model_dump(exclude_unset=True)
    patch.pop("expected_version", None)
    application, documents, events = await applications.update_draft(
        session, settings, principal, application_id, body.expected_version, patch
    )
    return _application(application, documents, events, settings)


@router.post(
    "/{application_id}/documents",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a private supporting document to a draft",
    responses={
        **_AUTH_RESPONSES,
        409: {"description": "Submitted or stale application."},
        422: {"description": "Invalid document."},
    },
)
async def upload_document(
    application_id: UUID,
    principal: CitizenDocumentUploader,
    session: SessionDependency,
    settings: SettingsDependency,
    document_type: Annotated[DocumentType, Form(alias="documentType")],
    expected_version: Annotated[int, Form(alias="expectedVersion", ge=1)],
    file: Annotated[UploadFile, File()],
) -> DocumentUploadResponse:
    document, application = await applications.upload_document(
        session,
        settings,
        principal,
        application_id,
        expected_version,
        document_type,
        file,
    )
    return DocumentUploadResponse(
        document=_document(document), applicationVersion=application.version
    )


@router.delete(
    "/{application_id}/documents/{document_id}",
    response_model=ApplicationResponse,
    summary="Remove a draft document with retryable storage cleanup",
    responses={**_AUTH_RESPONSES, 409: {"description": "Submitted/stale/immutable document."}},
)
async def delete_document(
    application_id: UUID,
    document_id: UUID,
    body: DocumentDeleteInput,
    principal: CitizenDocumentUploader,
    session: SessionDependency,
    settings: SettingsDependency,
) -> ApplicationResponse:
    updated = await applications.delete_document(
        session, principal, application_id, document_id, body.expected_version
    )
    documents, events = await applications.application_details(session, updated.id)
    return _application(updated, documents, events, settings)


@router.get(
    "/{application_id}/documents/{document_id}/download",
    response_model=DocumentDownloadResponse,
    summary="Obtain a short-lived private document download URL",
    responses={**_AUTH_RESPONSES, 404: {"description": "Application or document not found."}},
)
async def document_download(
    application_id: UUID,
    document_id: UUID,
    principal: CitizenReader,
    session: SessionDependency,
    settings: SettingsDependency,
) -> DocumentDownloadResponse:
    # Parent BOLA check happens before resolving the document ID.
    await applications.get_application(session, principal, application_id)
    url = await applications.document_download_url(session, principal, application_id, document_id)
    return DocumentDownloadResponse(url=url, expiresInSeconds=settings.s3_presign_expiry_seconds)


@router.post(
    "/{application_id}/submit",
    response_model=ApplicationResponse,
    summary="Submit a complete application exactly once",
    responses={
        **_AUTH_RESPONSES,
        409: {"description": "Already submitted or stale application."},
        422: {"description": "Incomplete application."},
    },
)
async def submit_application(
    application_id: UUID,
    body: ApplicationSubmitInput,
    principal: CitizenSubmitter,
    session: SessionDependency,
    settings: SettingsDependency,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> ApplicationResponse:
    application, documents, events, _replayed = await applications.submit_application(
        session,
        settings,
        principal,
        application_id,
        body.expected_version,
        idempotency_key or "",
    )
    return _application(application, documents, events, settings)
