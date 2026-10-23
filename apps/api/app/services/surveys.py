"""PR1-M5 bounded surveyor capture, evidence and submit-for-review workflow.

Scope boundary: this module takes a survey from the field through assignment
listing, idempotent point synchronisation, private photo evidence, authoritative
PostGIS validation and submission for review. It never approves, rejects or
registers a survey, never creates a parcel, ownership, certificate or ledger
record. Those are M6+ and are deliberately absent.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from fastapi import UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import DomainError
from app.core.security import Principal
from app.gis.validation import ValidationReport
from app.repositories import cadastre as repo
from app.services.cadastre import gis_service
from app.services.storage import StorageBucket, build_object_key, get_object_storage
from app.services.upload_validation import UploadKind, UploadRejected, validate_upload

#: An idempotency key must be present and bounded.
MAX_IDEMPOTENCY_KEY_LENGTH = 200
#: PR1 submission requires a minimal closed boundary.
MINIMUM_SUBMISSION_POINTS = 3
#: Upper bound on points held by one survey.
MAX_SURVEY_POINTS = 10_000


class SurveyWorkflowError(DomainError):
    """A sanitized M5 workflow failure mapped to a stable HTTP status."""

    code = "survey_workflow_error"
    http_status = status.HTTP_422_UNPROCESSABLE_CONTENT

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


def _error(code: str, message: str, http_status: int = 422, **details: Any) -> SurveyWorkflowError:
    return SurveyWorkflowError(code, message, http_status=http_status, details=details or None)


def _hash(value: Any) -> str:
    """Stable request fingerprint used to detect idempotency-key reuse."""
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    return hashlib.sha256(encoded).hexdigest()


async def _owned(
    session: AsyncSession, survey_id: UUID, principal: Principal, *, for_update: bool = False
) -> Any:
    """Load a survey and enforce assigned-surveyor ownership (BOLA)."""
    survey = await repo.get_m5_survey(session, survey_id, for_update=for_update)
    if survey is None:
        raise _error("survey_not_found", "Survey not found.", 404)
    if survey.assigned_surveyor_subject != principal.subject:
        raise _error("survey_forbidden", "This survey is not assigned to you.", 403)
    return survey


def _mutable(survey: Any, expected_version: int) -> None:
    """Refuse mutation of a submitted/closed survey or a stale version."""
    if survey.status == "SUBMITTED_FOR_REVIEW":
        raise _error("survey_immutable", "Submitted surveys cannot be changed.", 409)
    if survey.status not in ("ASSIGNED", "IN_PROGRESS"):
        raise _error("invalid_state", "Survey is not open for capture.", 409)
    if survey.capture_version != expected_version:
        raise _error(
            "survey_version_conflict",
            "Survey changed elsewhere. Refresh before retrying.",
            409,
            currentVersion=survey.capture_version,
        )


async def sync_points(
    session: AsyncSession,
    principal: Principal,
    survey_id: UUID,
    expected_version: int,
    points: list[dict[str, Any]],
    key: str,
) -> tuple[Any, list[Any], bool]:
    """Idempotently append a bounded, ordered batch of captured points."""
    if not key.strip() or len(key) > MAX_IDEMPOTENCY_KEY_LENGTH:
        raise _error("idempotency_key_required", "A valid Idempotency-Key is required.")
    request_hash = _hash({"expectedVersion": expected_version, "points": points})
    async with session.begin():
        survey = await _owned(session, survey_id, principal, for_update=True)
        previous = await repo.find_idempotency(session, survey_id, "POINT_SYNC", key)
        if previous is not None:
            if previous.request_sha256 != request_hash:
                raise _error(
                    "idempotency_key_reused",
                    "Idempotency-Key was used for different input.",
                    409,
                )
            return survey, await repo.list_m5_points(session, survey_id), True
        _mutable(survey, expected_version)
        ids = [str(p["client_point_uuid"]) for p in points]
        sequences = [p["sequence"] for p in points]
        if len(set(ids)) != len(ids) or len(set(sequences)) != len(sequences):
            raise _error("duplicate_point", "Client point UUIDs and sequences must be unique.", 409)
        existing = await repo.list_m5_points(session, survey_id)
        max_sequence = existing[-1].sequence if existing else 0
        if min(sequences) <= max_sequence or sequences != sorted(sequences):
            raise _error(
                "point_order_invalid",
                "Points must append in strictly increasing sequence order.",
                409,
            )
        if len(existing) + len(points) > MAX_SURVEY_POINTS:
            raise _error(
                "point_limit_exceeded",
                f"A survey may contain at most {MAX_SURVEY_POINTS} points.",
                422,
            )
        await repo.append_sync_points(session, survey_id, points)
        await repo.advance_capture(session, survey_id)
        updated = await repo.get_m5_survey(session, survey_id)
        assert updated is not None
        await repo.add_idempotency(
            session, survey_id, "POINT_SYNC", key, request_hash, updated.capture_version
        )
        return updated, await repo.list_m5_points(session, survey_id), False


async def _read_limited(upload: UploadFile, maximum: int) -> bytes:
    """Read an upload into memory, bounded by the configured photo cap."""
    chunks: list[bytes] = []
    total = 0
    try:
        while chunk := await upload.read(64 * 1024):
            total += len(chunk)
            if total > maximum:
                raise _error("file_too_large", "The photo exceeds the configured limit.", 413)
            chunks.append(chunk)
    finally:
        await upload.close()
    return b"".join(chunks)


@dataclass(frozen=True, slots=True)
class PhotoResult:
    id: UUID
    content_type: str
    size_bytes: int
    sha256: str
    uploaded_at: Any
    version: int
    replayed: bool


async def upload_photo(
    session: AsyncSession,
    settings: Settings,
    principal: Principal,
    survey_id: UUID,
    expected_version: int,
    upload: UploadFile,
    key: str,
) -> PhotoResult:
    """Idempotently validate and store private field-photo evidence.

    Validation occurs before the transaction, but the survey lock and
    idempotency lookup occur before the object key is generated or S3 is
    written. This prevents a lost response from producing duplicate evidence:
    the same Idempotency-Key and same validated payload replay the stored photo
    result without a second storage write or capture-version increment.
    """
    if not key.strip() or len(key) > MAX_IDEMPOTENCY_KEY_LENGTH:
        raise _error("idempotency_key_required", "A valid Idempotency-Key is required.")
    payload = await _read_limited(upload, settings.api_max_photo_bytes)
    try:
        valid = validate_upload(
            payload,
            kind=UploadKind.SURVEY_PHOTO,
            declared_content_type=upload.content_type or "",
            document_cap=settings.api_max_document_bytes,
            photo_cap=settings.api_max_photo_bytes,
        )
    except UploadRejected as exc:
        raise _error(exc.code, exc.message) from None

    request_hash = _hash(
        {
            "expectedVersion": expected_version,
            "sha256": valid.sha256,
            "sizeBytes": valid.size_bytes,
            "contentType": valid.content_type,
        }
    )
    object_key: str | None = None
    try:
        async with session.begin():
            survey = await _owned(session, survey_id, principal, for_update=True)
            previous = await repo.find_idempotency(session, survey_id, "PHOTO_UPLOAD", key)
            if previous is not None:
                if previous.request_sha256 != request_hash:
                    raise _error(
                        "idempotency_key_reused",
                        "Idempotency-Key was used for different input.",
                        409,
                    )
                replay = await repo.get_photo_idempotency_result(session, survey_id, key)
                if replay is None:
                    raise RuntimeError("Photo idempotency record has no stored evidence result.")
                return PhotoResult(
                    replay.id,
                    replay.content_type,
                    replay.size_bytes,
                    replay.sha256,
                    replay.uploaded_at,
                    replay.result_capture_version,
                    True,
                )

            _mutable(survey, expected_version)
            object_key = build_object_key(StorageBucket.SURVEY_PHOTOS, extension=valid.extension)
            storage = get_object_storage()
            etag = await storage.put_object(
                StorageBucket.SURVEY_PHOTOS,
                object_key,
                payload,
                content_type=valid.content_type,
                metadata={"sha256": valid.sha256, "prototype": "true"},
            )
            stored = await storage.head_object(StorageBucket.SURVEY_PHOTOS, object_key)
            if (
                stored.size_bytes != valid.size_bytes
                or stored.user_metadata.get("sha256") != valid.sha256
            ):
                raise _error(
                    "storage_write_failed", "Photo storage integrity verification failed.", 503
                )

            photo_id = await repo.insert_survey_photo(
                session,
                survey_id,
                object_key,
                valid.content_type,
                valid.size_bytes,
                valid.sha256,
                etag,
                principal.subject,
            )
            await repo.advance_capture(session, survey_id)
            updated = await repo.get_m5_survey(session, survey_id)
            assert updated is not None
            await repo.add_idempotency(
                session,
                survey_id,
                "PHOTO_UPLOAD",
                key,
                request_hash,
                updated.capture_version,
                result_photo_id=photo_id,
            )
    except Exception:
        if object_key is not None:
            await _try_delete_orphan(object_key)
        raise

    return PhotoResult(
        photo_id,
        valid.content_type,
        valid.size_bytes,
        valid.sha256,
        updated.updated_at,
        updated.capture_version,
        False,
    )


async def _try_delete_orphan(key: str) -> None:
    """Best-effort compensating delete for an object whose DB write failed."""
    # A failed cleanup must not mask the original error; storage logs its own failures.
    with contextlib.suppress(Exception):
        await get_object_storage().delete_object(StorageBucket.SURVEY_PHOTOS, key)


async def _validate_draft(
    session: AsyncSession, settings: Settings, survey: Any
) -> ValidationReport:
    geometry = json.loads(survey.draft_geometry) if survey.draft_geometry else None
    return await gis_service(settings).validate(
        session, geometry, exclude_parcel_id=survey.parcel_id
    )


async def submit(
    session: AsyncSession,
    settings: Settings,
    principal: Principal,
    survey_id: UUID,
    expected_version: int,
    key: str,
) -> tuple[Any, ValidationReport, bool]:
    """Validate and submit a survey for later officer review (M6)."""
    if not key.strip() or len(key) > MAX_IDEMPOTENCY_KEY_LENGTH:
        raise _error("idempotency_key_required", "A valid Idempotency-Key is required.")
    request_hash = _hash({"expectedVersion": expected_version})
    async with session.begin():
        survey = await _owned(session, survey_id, principal, for_update=True)
        previous = await repo.find_idempotency(session, survey_id, "SUBMIT", key)
        if previous is not None:
            if previous.request_sha256 != request_hash:
                raise _error(
                    "idempotency_key_reused",
                    "Idempotency-Key was used for different input.",
                    409,
                )
            return survey, await _validate_draft(session, settings, survey), True
        _mutable(survey, expected_version)
        points = await repo.list_m5_points(session, survey_id)
        if len(points) < MINIMUM_SUBMISSION_POINTS:
            raise _error(
                "survey_incomplete",
                "At least three captured points are required before submission.",
            )
        report = await _validate_draft(session, settings, survey)
        if report.failure is not None:
            raise _error(
                "survey_geometry_invalid",
                "Correct the captured boundary before submitting.",
                step=report.failure.step,
                validationCode=report.failure.code,
            )
        await repo.submit_for_review(session, survey_id, key)
        updated = await repo.get_m5_survey(session, survey_id)
        assert updated is not None
        await repo.add_idempotency(
            session, survey_id, "SUBMIT", key, request_hash, updated.capture_version
        )
        return updated, report, False
