"""PR1-M4 citizen application and private-document workflow.

Scope boundary: this service creates and submits an application only. It never
creates a parcel, ownership interest, certificate, survey assignment or Fabric
transaction. A citizen's provisional geometry remains an approximate application
attachment; M5 survey evidence and M6 approval are separate milestones.

Consistency strategy for documents:
1. validate bounded bytes with the existing magic-byte boundary;
2. upload to private S3 DOCUMENTS bucket under an opaque generated key;
3. HEAD verifies the stored bytes/metadata;
4. persist private metadata in one DB transaction;
5. if DB persistence fails, attempt compensating object delete and log any
   cleanup failure (the key is opaque and never returned to the citizen).

Storage and PostgreSQL cannot share a transaction. Draft deletion is therefore
retryable: ACTIVE -> REMOVE_PENDING commits first, S3 delete runs, then metadata
becomes REMOVED. A retry of a pending removal is deterministic and does not
silently overwrite evidence.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import PurePath
from typing import Any
from uuid import UUID

from fastapi import UploadFile, status
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import DomainError
from app.core.logging import get_logger
from app.core.security import Principal
from app.db.errors import translate_db_error
from app.gis.errors import GeometryRejectedError
from app.repositories import applications as repo
from app.repositories import review as review_repo
from app.services.authorization import Capability
from app.services.cadastre import gis_service
from app.services.storage import (
    AccessGrant,
    ObjectNotFoundError,
    StorageBucket,
    build_object_key,
    get_object_storage,
)
from app.services.upload_validation import UploadKind, UploadRejected, validate_upload
from app.services.workflow import EDITABLE_STATUSES

logger = get_logger(__name__)

DOCUMENT_TYPES = frozenset(
    {
        "PROOF_OF_CLAIM",
        "DEED_OR_AGREEMENT",
        "SURVEY_SUPPORT",
        "IDENTITY_SUPPORT",
        "CONSENT_SUPPORT",
        "MISCELLANEOUS",
    }
)


class ApplicationError(DomainError):
    code = "application_error"
    http_status = status.HTTP_422_UNPROCESSABLE_CONTENT
    safe_message = "The application could not be processed."

    def __init__(
        self,
        code: str,
        message: str,
        *,
        http_status: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.code = code
        if http_status is not None:
            self.http_status = http_status
        super().__init__(message, details=details)


def application_not_found() -> ApplicationError:
    return ApplicationError(
        "application_not_found",
        "The application was not found.",
        http_status=status.HTTP_404_NOT_FOUND,
    )


def application_forbidden() -> ApplicationError:
    return ApplicationError(
        "application_forbidden",
        "You are not authorised to access this application.",
        http_status=status.HTTP_403_FORBIDDEN,
    )


def document_not_found() -> ApplicationError:
    return ApplicationError(
        "document_not_found", "The document was not found.", http_status=status.HTTP_404_NOT_FOUND
    )


def document_immutable() -> ApplicationError:
    return ApplicationError(
        "document_immutable",
        "Submitted application documents cannot be changed by the citizen.",
        http_status=status.HTTP_409_CONFLICT,
    )


def version_conflict(current: int) -> ApplicationError:
    return ApplicationError(
        "application_version_conflict",
        "This draft changed elsewhere. Refresh it before saving again.",
        http_status=status.HTTP_409_CONFLICT,
        details={"currentVersion": current},
    )


@dataclass(frozen=True, slots=True)
class SubmissionRequirements:
    missing_fields: tuple[str, ...]
    missing_document_types: tuple[str, ...]
    provisional_geometry_valid: bool | None

    @property
    def complete(self) -> bool:
        return (
            not self.missing_fields
            and not self.missing_document_types
            and self.provisional_geometry_valid is not False
        )


async def _guarded(coro: Any) -> Any:
    try:
        return await coro
    except DBAPIError as exc:
        translated = translate_db_error(exc)
        if translated is None:
            raise
        raise translated from None


def _profile_name(principal: Principal) -> str:
    # `sub` is identity. Name is merely a synthetic display value for the local
    # person row, never used as a lookup key.
    return (principal.full_name or principal.username or "Synthetic citizen").strip()[:200]


def _safe_filename(filename: str | None) -> str:
    name = PurePath(filename or "upload").name.replace("\x00", "").strip()
    # Metadata only: do not preserve path separators/control characters or let
    # a hostile filename become difficult to render.
    name = re.sub(r"[\x00-\x1f\\/:*?\"<>|]+", "_", name)
    return (name or "upload")[:200]


async def _read_limited(upload: UploadFile, max_bytes: int) -> bytes:
    """Read at most cap+1 bytes before validating; bounded by the configured M4 cap."""
    chunks: list[bytes] = []
    total = 0
    try:
        while True:
            chunk = await upload.read(64 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                # Do not buffer the remainder of an oversized multipart body.
                raise UploadRejected(
                    "file_too_large",
                    f"The file exceeds the {max_bytes // (1024 * 1024)} MB document limit.",
                )
            chunks.append(chunk)
    finally:
        await upload.close()
    return b"".join(chunks)


async def _owned_application(
    session: AsyncSession, application_id: UUID, principal: Principal, *, for_update: bool = False
) -> repo.ApplicationRow:
    application = await repo.find_application(session, application_id, for_update=for_update)
    if application is None:
        raise application_not_found()
    if application.applicant_subject != principal.subject:
        logger.warning(
            "application_access_denied",
            application_id=str(application_id),
            actor_subject=principal.subject,
            owner_present=application.applicant_subject is not None,
        )
        # The app exists but is hidden from the other citizen in response shape.
        # A 403 is deliberate so clients can distinguish BOLA denial from their
        # own missing draft; no owner name/reference/object key is exposed.
        raise application_forbidden()
    return application


async def _documents_and_events(
    session: AsyncSession, application_id: UUID
) -> tuple[list[repo.DocumentRow], list[repo.EventRow]]:
    return await repo.list_documents(session, application_id), await repo.list_events(
        session, application_id
    )


def _requirements(
    application: repo.ApplicationRow,
    documents: list[repo.DocumentRow],
    required_types: tuple[str, ...],
) -> SubmissionRequirements:
    required_fields = {
        "applicantName": application.applicant_name,
        "contactEmail": application.contact_email,
        "contactPhone": application.contact_phone,
        "districtCode": application.district_code,
        "communityCode": application.community_code,
        "propertyDescription": application.property_description,
        "approximateLocation": application.approximate_location,
        "proposedLandUse": application.proposed_land_use,
        "proposedTenureType": application.proposed_tenure_type,
        "acquisitionBasis": application.acquisition_basis,
    }
    missing_fields = tuple(
        name for name, value in required_fields.items() if value is None or not str(value).strip()
    )
    active_types = {document.document_type for document in documents if document.status == "ACTIVE"}
    missing_document_types = tuple(sorted(set(required_types) - active_types))
    geometry_valid: bool | None = None
    if application.provisional_geometry is not None:
        report = application.provisional_geometry_report or {}
        geometry_valid = report.get("geometryValid") is True
    return SubmissionRequirements(missing_fields, missing_document_types, geometry_valid)


def _readiness_status(requirements: SubmissionRequirements) -> str:
    return "READY_FOR_SUBMISSION" if requirements.complete else "DRAFT"


def _all_draft_values(application: repo.ApplicationRow) -> dict[str, Any]:
    return {
        "applicant_name": application.applicant_name,
        "contact_email": application.contact_email,
        "contact_phone": application.contact_phone,
        "property_description": application.property_description,
        "approximate_location": application.approximate_location,
        "proposed_land_use": application.proposed_land_use,
        "proposed_tenure_type": application.proposed_tenure_type,
        "acquisition_basis": application.acquisition_basis,
        "neighbour_descriptions": application.neighbour_descriptions,
        "supporting_notes": application.supporting_notes,
    }


def _geometry_report_payload(report: Any) -> dict[str, Any]:
    return {
        "geometryValid": report.geometry_valid,
        "failure": (
            {"code": report.failure.code, "step": report.failure.step}
            if report.failure is not None
            else None
        ),
        "spatialStatus": report.spatial_status.value,
        "hasConflicts": report.has_conflicts,
        "measurementSrid": report.measurement_srid,
    }


async def application_details(
    session: AsyncSession, application_id: UUID
) -> tuple[list[repo.DocumentRow], list[repo.EventRow]]:
    """Public read-model helper used after an owned application is resolved."""
    return await _documents_and_events(session, application_id)


def submission_requirements(
    application: repo.ApplicationRow, documents: list[repo.DocumentRow], settings: Settings
) -> SubmissionRequirements:
    """Public read-model helper for the API response projection."""
    return _requirements(application, documents, _required_document_types(settings))


async def create_draft(session: AsyncSession, principal: Principal) -> repo.ApplicationRow:
    async with session.begin():
        person_id = await repo.ensure_citizen_profile(
            session, principal.subject, _profile_name(principal)
        )
        application_id = await _guarded(
            repo.create_application(session, person_id=person_id, subject=principal.subject)
        )
        if application_id is None:
            raise ApplicationError(
                "application_reference_exhausted",
                "No further prototype application references are available for this year.",
                http_status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        await repo.add_event(session, application_id, "DRAFT_CREATED", principal.subject, {})
        application = await repo.find_application(session, application_id)
    assert application is not None
    logger.info(
        "application_draft_created", application_id=str(application.id), subject=principal.subject
    )
    return application


async def get_application(
    session: AsyncSession, principal: Principal, application_id: UUID
) -> tuple[repo.ApplicationRow, list[repo.DocumentRow], list[repo.EventRow]]:
    application = await _owned_application(session, application_id, principal)
    documents, events = await _documents_and_events(session, application_id)
    return application, documents, events


async def list_citizen_applications(
    session: AsyncSession, principal: Principal, *, page: int, page_size: int
) -> tuple[
    list[repo.ApplicationRow],
    int,
    dict[UUID, list[repo.DocumentRow]],
    dict[UUID, list[repo.EventRow]],
]:
    applications, total = await repo.list_applications(
        session, principal.subject, page=page, page_size=page_size
    )
    application_ids = [application.id for application in applications]
    documents = await repo.list_documents_for_applications(session, application_ids)
    events = await repo.list_events_for_applications(session, application_ids)
    return applications, total, documents, events


async def update_draft(
    session: AsyncSession,
    settings: Settings,
    principal: Principal,
    application_id: UUID,
    expected_version: int,
    patch: dict[str, Any],
) -> tuple[repo.ApplicationRow, list[repo.DocumentRow], list[repo.EventRow]]:
    async with session.begin():
        application = await _owned_application(session, application_id, principal, for_update=True)
        if application.status not in EDITABLE_STATUSES:
            raise document_immutable()
        if application.version != expected_version:
            await repo.add_event(
                session,
                application_id,
                "STALE_UPDATE_REJECTED",
                principal.subject,
                {"expectedVersion": expected_version, "currentVersion": application.version},
            )
            raise version_conflict(application.version)

        values = _all_draft_values(application)
        geography_changed = "district_code" in patch or "community_code" in patch
        for key in values:
            if key in patch:
                values[key] = patch[key]
        district_code = patch.get("district_code", application.district_code)
        community_code = patch.get("community_code", application.community_code)
        try:
            district_id, community_id = await repo.resolve_geography(
                session, district_code, community_code
            )
        except ValueError:
            raise ApplicationError(
                "application_geography_invalid", "A community requires a district."
            ) from None
        except LookupError as exc:
            raise ApplicationError(
                "application_geography_invalid",
                "The selected prototype geography is not available.",
                details={"field": str(exc)},
            ) from None

        geometry_json: str | None = None
        geometry_report: dict[str, Any] | None = None
        if "provisional_geometry" in patch:
            geometry = patch["provisional_geometry"]
            if geometry is not None:
                report = await gis_service(settings).validate(session, geometry)
                if report.failure is not None:
                    raise GeometryRejectedError(
                        report.failure.code,
                        "The provisional location geometry is invalid.",
                        details={"step": report.failure.step, **report.failure.details},
                    )
                geometry_json = json.dumps(geometry)
                geometry_report = _geometry_report_payload(report)

        documents = await repo.list_documents(session, application_id)
        candidate = dataclass_replace(
            application,
            district_code=district_code,
            community_code=community_code,
            provisional_geometry=patch.get(
                "provisional_geometry", application.provisional_geometry
            ),
            provisional_geometry_report=(
                geometry_report
                if "provisional_geometry" in patch
                else application.provisional_geometry_report
            ),
            **values,
        )
        requirements = _requirements(candidate, documents, _required_document_types(settings))
        updated = await _guarded(
            repo.update_draft(
                session,
                application_id=application_id,
                expected_version=expected_version,
                values=values,
                district_id=district_id,
                community_id=community_id,
                provisional_geometry_json=geometry_json,
                provisional_geometry_report=geometry_report,
                geometry_set="provisional_geometry" in patch,
                next_status=_readiness_status(requirements),
            )
        )
        if not updated:
            refreshed = await repo.find_application(session, application_id)
            raise version_conflict(refreshed.version if refreshed else expected_version)
        await repo.add_event(
            session,
            application_id,
            "DRAFT_UPDATED",
            principal.subject,
            {"geographyChanged": geography_changed},
        )
        updated_application = await repo.find_application(session, application_id)
        if (
            updated_application is not None
            and updated_application.status == "READY_FOR_SUBMISSION"
            and application.status != "READY_FOR_SUBMISSION"
        ):
            await repo.add_event(
                session, application_id, "APPLICATION_READY", principal.subject, {}
            )
        documents, events = await _documents_and_events(session, application_id)
    assert updated_application is not None
    return updated_application, documents, events


async def upload_document(
    session: AsyncSession,
    settings: Settings,
    principal: Principal,
    application_id: UUID,
    expected_version: int,
    document_type: str,
    upload: UploadFile,
) -> tuple[repo.DocumentRow, repo.ApplicationRow]:
    if document_type not in DOCUMENT_TYPES:
        raise ApplicationError("document_type_not_allowed", "The document type is not allowed.")
    payload = await _read_limited(upload, settings.api_max_document_bytes)
    try:
        validated = validate_upload(
            payload,
            kind=UploadKind.DOCUMENT,
            declared_content_type=upload.content_type or "",
            document_cap=settings.api_max_document_bytes,
            photo_cap=settings.api_max_photo_bytes,
        )
    except UploadRejected as exc:
        raise ApplicationError(exc.code, exc.message) from None

    storage = get_object_storage()
    key = build_object_key(StorageBucket.DOCUMENTS, extension=validated.extension)
    try:
        etag = await storage.put_object(
            StorageBucket.DOCUMENTS,
            key,
            payload,
            content_type=validated.content_type,
            metadata={"sha256": validated.sha256, "prototype": "true"},
        )
        stored = await storage.head_object(StorageBucket.DOCUMENTS, key)
        if (
            stored.size_bytes != validated.size_bytes
            or stored.user_metadata.get("sha256") != validated.sha256
        ):
            raise ApplicationError(
                "storage_write_failed",
                "Document storage integrity verification failed.",
                http_status=503,
            )
    except ApplicationError:
        await _try_delete_orphan(key)
        raise
    except Exception as exc:
        # `put_object` may have succeeded even if HEAD lost its response; make
        # the compensating delete attempt for every post-key storage failure.
        await _try_delete_orphan(key)
        logger.warning(
            "application_document_storage_write_failed", exception_type=type(exc).__name__
        )
        raise ApplicationError(
            "storage_write_failed",
            "The document could not be stored. Please retry.",
            http_status=503,
        ) from None

    try:
        async with session.begin():
            application = await _owned_application(
                session, application_id, principal, for_update=True
            )
            if application.status not in EDITABLE_STATUSES:
                raise document_immutable()
            if application.version != expected_version:
                await repo.add_event(
                    session,
                    application_id,
                    "STALE_UPDATE_REJECTED",
                    principal.subject,
                    {"expectedVersion": expected_version, "currentVersion": application.version},
                )
                raise version_conflict(application.version)
            document_id = await _guarded(
                repo.insert_document(
                    session,
                    application_id=application_id,
                    document_type=document_type,
                    original_filename=_safe_filename(upload.filename),
                    object_key=key,
                    content_type=validated.content_type,
                    size_bytes=validated.size_bytes,
                    sha256=validated.sha256,
                    etag=etag,
                    subject=principal.subject,
                )
            )
            documents = await repo.list_documents(session, application_id)
            requirements = _requirements(application, documents, _required_document_types(settings))
            if not await repo.update_application_status(
                session, application_id, expected_version, _readiness_status(requirements)
            ):
                raise version_conflict(application.version)
            await repo.add_event(
                session,
                application_id,
                "DOCUMENT_UPLOADED",
                principal.subject,
                {"documentType": document_type},
            )
            document = await repo.find_document(session, document_id)
            updated_application = await repo.find_application(session, application_id)
            if (
                updated_application is not None
                and updated_application.status == "READY_FOR_SUBMISSION"
                and application.status != "READY_FOR_SUBMISSION"
            ):
                await repo.add_event(
                    session, application_id, "APPLICATION_READY", principal.subject, {}
                )
    except Exception:
        await _try_delete_orphan(key)
        raise
    assert document is not None and updated_application is not None
    return document, updated_application


async def delete_document(
    session: AsyncSession,
    principal: Principal,
    application_id: UUID,
    document_id: UUID,
    expected_version: int,
) -> repo.ApplicationRow:
    """Retryable two-phase draft document removal; returns the new app version."""
    async with session.begin():
        document = await repo.find_document(session, document_id, for_update=True)
        if document is None:
            raise document_not_found()
        if document.application_id != application_id:
            raise document_not_found()
        application = await _owned_application(
            session, document.application_id, principal, for_update=True
        )
        if application.status not in EDITABLE_STATUSES:
            raise document_immutable()
        if application.version != expected_version:
            raise version_conflict(application.version)
        if document.status == "REMOVED":
            raise ApplicationError(
                "document_already_removed", "The document was already removed.", http_status=409
            )
        if document.status == "ACTIVE":
            await repo.request_document_removal(session, document_id)
            if not await repo.update_application_status(
                session, application.id, expected_version, "DRAFT"
            ):
                raise version_conflict(application.version)
            await repo.add_event(
                session, application.id, "DOCUMENT_REMOVE_REQUESTED", principal.subject, {}
            )
        key = document.object_key
        application_id = application.id

    storage = get_object_storage()
    try:
        await storage.delete_object(StorageBucket.DOCUMENTS, key)
    except Exception as exc:
        logger.warning("application_document_delete_failed", exception_type=type(exc).__name__)
        raise ApplicationError(
            "storage_write_failed",
            "The document removal is pending. Retry the removal.",
            http_status=503,
        ) from None

    async with session.begin():
        document = await repo.find_document(session, document_id, for_update=True)
        application = await _owned_application(session, application_id, principal, for_update=True)
        if document is None:
            raise document_not_found()
        if document.status == "REMOVE_PENDING":
            await repo.complete_document_removal(session, document_id, principal.subject)
            await repo.add_event(session, application.id, "DOCUMENT_REMOVED", principal.subject, {})
        updated = await repo.find_application(session, application.id)
    assert updated is not None
    return updated


async def submit_application(
    session: AsyncSession,
    settings: Settings,
    principal: Principal,
    application_id: UUID,
    expected_version: int,
    idempotency_key: str,
) -> tuple[repo.ApplicationRow, list[repo.DocumentRow], list[repo.EventRow], bool]:
    if not idempotency_key.strip() or len(idempotency_key) > 200:
        raise ApplicationError(
            "idempotency_key_required", "A valid Idempotency-Key is required for submission."
        )
    async with session.begin():
        application = await _owned_application(session, application_id, principal, for_update=True)
        if application.status not in EDITABLE_STATUSES:
            # Already submitted, possibly since moved on by an officer (M6). The
            # same key still replays the current record; any other key is refused.
            if application.submission_idempotency_key == idempotency_key:
                documents, events = await _documents_and_events(session, application_id)
                return application, documents, events, True
            raise ApplicationError(
                "application_already_submitted",
                "The application was already submitted.",
                http_status=409,
            )
        if application.version != expected_version:
            await repo.add_event(
                session,
                application_id,
                "STALE_UPDATE_REJECTED",
                principal.subject,
                {"expectedVersion": expected_version, "currentVersion": application.version},
            )
            raise version_conflict(application.version)
        documents = await repo.list_documents(session, application_id)
        requirements = _requirements(application, documents, _required_document_types(settings))
        if not requirements.complete:
            raise ApplicationError(
                "application_incomplete",
                "Complete the required fields and documents before submitting.",
                details={
                    "missingFields": list(requirements.missing_fields),
                    "missingDocumentTypes": list(requirements.missing_document_types),
                },
            )
        snapshot = {
            "name": application.applicant_name or "",
            "email": application.contact_email or "",
            "phone": application.contact_phone or "",
        }
        if not await repo.update_application_status(
            session,
            application_id,
            expected_version,
            "SUBMITTED",
            submission_key=idempotency_key,
            submitted_snapshot=snapshot,
        ):
            raise version_conflict(application.version)
        # Workflow history (M6): the database requires a history row for every
        # post-submission status change, in the same transaction.
        await review_repo.insert_status_history(
            session,
            application_id=application_id,
            from_status=application.status,
            to_status="SUBMITTED",
            action="APPLICATION_SUBMITTED",
            actor_subject=principal.subject,
            actor_capability=Capability.APPLICATION_SUBMIT.value,
        )
        await repo.add_event(
            session, application_id, "APPLICATION_SUBMITTED", principal.subject, {}
        )
        await repo.insert_submission_notification(session, application_id, principal.subject)
        submitted = await repo.find_application(session, application_id)
        documents, events = await _documents_and_events(session, application_id)
    assert submitted is not None
    return submitted, documents, events, False


async def document_download_url(
    session: AsyncSession, principal: Principal, application_id: UUID, document_id: UUID
) -> str:
    document = await repo.find_document(session, document_id)
    if document is None:
        raise document_not_found()
    if document.application_id != application_id:
        raise document_not_found()
    application = await _owned_application(session, document.application_id, principal)
    if document.status != "ACTIVE":
        raise document_not_found()
    storage = get_object_storage()
    try:
        await storage.head_object(StorageBucket.DOCUMENTS, document.object_key)
    except ObjectNotFoundError:
        logger.error(
            "application_document_object_missing",
            application_id=str(application.id),
            document_id=str(document_id),
        )
        raise ApplicationError(
            "storage_write_failed", "The document is temporarily unavailable.", http_status=503
        ) from None
    return await storage.presign_download(
        StorageBucket.DOCUMENTS,
        document.object_key,
        AccessGrant(subject=principal.subject, reason="citizen_application_document_download"),
    )


async def _try_delete_orphan(key: str) -> None:
    try:
        await get_object_storage().delete_object(StorageBucket.DOCUMENTS, key)
    except Exception as exc:
        logger.error(
            "application_document_orphan_cleanup_failed", exception_type=type(exc).__name__
        )


def _required_document_types(settings: Settings) -> tuple[str, ...]:
    types = settings.application_required_document_type_list
    invalid = sorted(set(types) - DOCUMENT_TYPES)
    if invalid:
        # Configuration error, not user error; it is safe to name the invalid
        # non-secret value because the deployer supplied it.
        raise ApplicationError(
            "application_configuration_error",
            "Document requirements are misconfigured.",
            http_status=500,
        )
    return types


def dataclass_replace(application: repo.ApplicationRow, **changes: Any) -> repo.ApplicationRow:
    """Avoid importing a second application model just to assess draft readiness."""
    data = {field: getattr(application, field) for field in application.__dataclass_fields__}
    data.update(changes)
    return repo.ApplicationRow(**data)
