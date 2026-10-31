"""PR2-M3 field evidence (ADR-0022 item 4, C-4): boundary markers, witness statements,
neighbour acknowledgements, site photos and survey documents.

* Survey evidence is recorded by the survey's ASSIGNED surveyor while the survey is open
  for capture (ASSIGNED / IN_PROGRESS). Recording or superseding it advances the survey's
  capture version, so QA always reviews a capture that includes it; once the survey is
  submitted the evidence is frozen (database guard).
* Resurvey-case and boundary-proposal evidence is recorded by staff holding
  `survey:assign` / `correction:request` (cases) or `correction:request` /
  `correction:review` (proposals) covering the parcel.
* A file is optional. It is validated by magic bytes against the PDF / JPEG / PNG
  allowlist and the document size cap, stored privately in the field-survey evidence
  bucket with its SHA-256, and only ever returned as a short-lived presigned URL after an
  authorization check (audited). Nothing is written to the ledger.
* Evidence is never edited or deleted: ACTIVE -> SUPERSEDED (with a reason) only.

Records are synthetic. A party is described by role, never by name. The evidential value
of any record: LEGAL VALIDATION REQUIRED.
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass
from uuid import UUID

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.authz.context import Jurisdiction
from app.authz.resolver import ResourceKind
from app.core.config import Settings
from app.core.logging import get_logger
from app.core.security import AuthorizationError, OutsideJurisdictionError, Principal
from app.gis.crs import resolve_measurement_crs
from app.repositories import boundary as boundary_repo
from app.repositories import cadastre as cadastre_repo
from app.repositories import field_evidence as repo
from app.repositories import resurvey as resurvey_repo
from app.services import audit
from app.services.authorization import Capability
from app.services.m3_common import audited, clean, err, fingerprint, guarded, require_key, where_of
from app.services.storage import (
    AccessGrant,
    ObjectNotFoundError,
    StorageBucket,
    build_object_key,
    get_object_storage,
)
from app.services.upload_validation import (
    UploadKind,
    UploadRejected,
    ValidatedUpload,
    validate_upload,
)

logger = get_logger(__name__)

EVIDENCE_NOTICE = (
    "Synthetic field evidence. Parties are described by role, never by name. Files are "
    "private and only hashed metadata is stored; nothing is written to the ledger. "
    "Evidential value: LEGAL VALIDATION REQUIRED."
)
#: Who may READ (and download) evidence, per parent kind.
SURVEY_EVIDENCE_READERS = (
    Capability.SURVEY_QA_REVIEW,
    Capability.SURVEY_QA_RETURN,
    Capability.SURVEY_REVIEW,
    Capability.SURVEY_ASSIGN,
    Capability.CORRECTION_REQUEST,
    Capability.CORRECTION_REVIEW,
)
CASE_EVIDENCE_WRITERS = (Capability.SURVEY_ASSIGN, Capability.CORRECTION_REQUEST)
PROPOSAL_EVIDENCE_WRITERS = (Capability.CORRECTION_REQUEST, Capability.CORRECTION_REVIEW)
CASE_EVIDENCE_READERS = (
    Capability.SURVEY_ASSIGN,
    Capability.SURVEY_REVIEW,
    Capability.CORRECTION_REQUEST,
    Capability.CORRECTION_REVIEW,
)


@dataclass(frozen=True, slots=True)
class EvidenceInput:
    kind: str
    description: str
    party_role: str | None
    acknowledgement: str | None
    longitude: float | None
    latitude: float | None


@dataclass(frozen=True, slots=True)
class EvidenceResult:
    item: repo.EvidenceItem
    replayed: bool


async def _read_limited(upload: UploadFile, maximum: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    try:
        while chunk := await upload.read(64 * 1024):
            total += len(chunk)
            if total > maximum:
                raise err("file_too_large", "The file exceeds the configured limit.", 413)
            chunks.append(chunk)
    finally:
        await upload.close()
    return b"".join(chunks)


def _validate_input(settings: Settings, data: EvidenceInput) -> EvidenceInput:
    if data.kind not in repo.EVIDENCE_KINDS:  # pragma: no cover - schema literal
        raise err("validation_error", "Unsupported evidence kind.", 422)
    if data.acknowledgement is not None and data.acknowledgement not in repo.ACKNOWLEDGEMENTS:
        raise err("validation_error", "Unsupported acknowledgement value.", 422)
    description = clean(data.description, required="A description")
    assert description is not None
    role = clean(data.party_role)
    if role is not None and len(role) > 120:
        raise err("text_too_long", "A party role is limited to 120 characters.", 422)
    if (data.longitude is None) != (data.latitude is None):
        raise err("location_invalid", "Give both longitude and latitude, or neither.", 422)
    if data.longitude is not None and data.latitude is not None:
        if not (-180.0 <= data.longitude <= 180.0 and -90.0 <= data.latitude <= 90.0):
            raise err("location_invalid", "The location is not a WGS 84 position.", 422)
        if not resolve_measurement_crs(settings).contains_longitude(data.longitude):
            raise err(
                "location_outside_measurement_zone",
                "The location lies outside the configured measurement zone (ADR-0009).",
                422,
            )
    return EvidenceInput(
        data.kind, description, role, data.acknowledgement, data.longitude, data.latitude
    )


async def _payload(
    settings: Settings, upload: UploadFile | None
) -> tuple[bytes, ValidatedUpload] | None:
    if upload is None:
        return None
    payload = await _read_limited(upload, settings.api_max_document_bytes)
    try:
        valid = validate_upload(
            payload,
            kind=UploadKind.DOCUMENT,
            declared_content_type=upload.content_type or "",
            document_cap=settings.api_max_document_bytes,
            photo_cap=settings.api_max_photo_bytes,
        )
    except UploadRejected as exc:
        raise err(exc.code, exc.message, 422) from None
    return payload, valid


async def _store(payload: bytes, valid: ValidatedUpload) -> tuple[str, str]:
    """Write the object privately and verify it; returns (object key, etag)."""
    key = build_object_key(StorageBucket.SURVEY_PHOTOS, extension=valid.extension)
    key = "field_evidence/" + key.split("/", 1)[1]
    storage = get_object_storage()
    etag = await storage.put_object(
        StorageBucket.SURVEY_PHOTOS,
        key,
        payload,
        content_type=valid.content_type,
        metadata={"sha256": valid.sha256, "prototype": "true"},
    )
    stored = await storage.head_object(StorageBucket.SURVEY_PHOTOS, key)
    if stored.size_bytes != valid.size_bytes or stored.user_metadata.get("sha256") != valid.sha256:
        raise err("storage_write_failed", "Evidence storage integrity verification failed.", 503)
    return key, etag


async def _delete_orphan(key: str) -> None:
    with contextlib.suppress(Exception):
        await get_object_storage().delete_object(StorageBucket.SURVEY_PHOTOS, key)


def _request_sha(
    parent: str, parent_id: UUID, data: EvidenceInput, valid: ValidatedUpload | None
) -> str:
    return fingerprint(
        {
            "parent": parent,
            "parentId": str(parent_id),
            "kind": data.kind,
            "description": data.description,
            "partyRole": data.party_role,
            "acknowledgement": data.acknowledgement,
            "longitude": data.longitude,
            "latitude": data.latitude,
            "sha256": getattr(valid, "sha256", None),
        }
    )


async def add_evidence(
    session: AsyncSession,
    settings: Settings,
    principal: Principal,
    *,
    parent: str,
    parent_id: UUID,
    data: EvidenceInput,
    upload: UploadFile | None,
    expected_version: int | None,
    key: str,
) -> EvidenceResult:
    """Record one evidence item on a SURVEY (assigned surveyor), RESURVEY_CASE or
    BOUNDARY_CORRECTION (staff in scope)."""
    resource_type = {
        "SURVEY": "SURVEY",
        "RESURVEY_CASE": "RESURVEY_CASE",
        "BOUNDARY_CORRECTION": "BOUNDARY_CORRECTION",
    }[parent]
    kind = {
        "SURVEY": ResourceKind.SURVEY,
        "RESURVEY_CASE": ResourceKind.RESURVEY_CASE,
        "BOUNDARY_CORRECTION": ResourceKind.BOUNDARY_CORRECTION,
    }[parent]
    permission = {
        "SURVEY": Capability.SURVEY_CAPTURE,
        "RESURVEY_CASE": Capability.SURVEY_ASSIGN,
        "BOUNDARY_CORRECTION": Capability.CORRECTION_REQUEST,
    }[parent]

    async def operation() -> EvidenceResult:
        require_key(key)
        clean_data = _validate_input(settings, data)
        file = await _payload(settings, upload)
        sha = _request_sha(parent, parent_id, clean_data, file[1] if file else None)
        object_key: str | None = None
        try:
            async with session.begin():
                existing = await repo.find_by_key(session, principal.subject, key)
                if existing is not None:
                    if existing.request_sha256 != sha:
                        raise err(
                            "idempotency_key_reused",
                            "This Idempotency-Key was used for a different request.",
                        )
                    return EvidenceResult(existing, True)
                district = None
                survey_version: int | None = None
                if parent == "SURVEY":
                    survey = await cadastre_repo.get_m5_survey(session, parent_id, for_update=True)
                    if survey is None:
                        raise err("survey_not_found", "Survey not found.", 404)
                    if survey.assigned_surveyor_subject != principal.subject:
                        raise err("survey_forbidden", "This survey is not assigned to you.", 403)
                    if survey.status not in ("ASSIGNED", "IN_PROGRESS"):
                        raise err(
                            "survey_immutable",
                            "Evidence can be added only while the survey is open for capture.",
                        )
                    if expected_version is None or survey.capture_version != expected_version:
                        raise err(
                            "survey_version_conflict",
                            "The survey changed elsewhere. Refresh before retrying.",
                            currentVersion=survey.capture_version,
                        )
                    await cadastre_repo.advance_capture(session, parent_id)
                    survey_version = expected_version + 1
                elif parent == "RESURVEY_CASE":
                    case = await resurvey_repo.get_case(session, parent_id, for_update=True)
                    if case is None:
                        raise err("not_found", "The resurvey case was not found.", 404)
                    where = await where_of(session, kind, parent_id)
                    _require_any(principal, CASE_EVIDENCE_WRITERS, where)
                    if case.status == "CLOSED":
                        raise err("case_state_invalid", "The resurvey case is closed.")
                    district = case.district_id
                else:
                    proposal = await boundary_repo.get_proposal(session, parent_id, for_update=True)
                    if proposal is None:
                        raise err("not_found", "The boundary proposal was not found.", 404)
                    where = await where_of(session, kind, parent_id)
                    _require_any(principal, PROPOSAL_EVIDENCE_WRITERS, where)
                    if proposal.status not in boundary_repo.OPEN_PROPOSAL_STATUSES:
                        raise err("proposal_state_invalid", "The proposal is closed.")
                    district = proposal.district_id
                etag: str | None = None
                if file is not None:
                    object_key, etag = await _store(file[0], file[1])
                valid = file[1] if file else None
                evidence_id = await guarded(
                    repo.insert_evidence(
                        session,
                        survey_id=parent_id if parent == "SURVEY" else None,
                        survey_capture_version=survey_version,
                        resurvey_case_id=parent_id if parent == "RESURVEY_CASE" else None,
                        boundary_correction_id=parent_id
                        if parent == "BOUNDARY_CORRECTION"
                        else None,
                        kind=clean_data.kind,
                        description=clean_data.description,
                        party_role=clean_data.party_role,
                        acknowledgement=clean_data.acknowledgement,
                        longitude=clean_data.longitude,
                        latitude=clean_data.latitude,
                        object_key=object_key,
                        content_type=getattr(valid, "content_type", None),
                        size_bytes=getattr(valid, "size_bytes", None),
                        sha256=getattr(valid, "sha256", None),
                        storage_etag=etag,
                        recorded_by_subject=principal.subject,
                        idempotency_key=key,
                        request_sha256=sha,
                    )
                )
                item = await repo.get_evidence(session, evidence_id)
                assert item is not None
                await audit.record(
                    session,
                    principal,
                    "FIELD_EVIDENCE_RECORDED",
                    "SUCCESS",
                    "FIELD_EVIDENCE",
                    evidence_id,
                    None,
                    {
                        "parent": parent,
                        "parentId": str(parent_id),
                        "kind": item.kind,
                        "sha256": item.sha256,
                        "surveyCaptureVersion": survey_version,
                    },
                    permission=permission.value,
                    district_id=district,
                )
        except Exception:
            if object_key is not None:
                await _delete_orphan(object_key)
            raise
        return EvidenceResult(item, False)

    return await audited(
        session,
        principal,
        "FIELD_EVIDENCE_RECORDED",
        resource_type,
        parent_id,
        kind,
        permission,
        operation,
    )


def _require_any(
    principal: Principal, permissions: tuple[Capability, ...], where: Jurisdiction
) -> None:
    if not any(principal.authz.has(p) for p in permissions):
        raise AuthorizationError("Your role does not permit this action.")
    if not any(principal.authz.covers(p, where) for p in permissions):
        raise OutsideJurisdictionError("This record is outside your jurisdiction.")


def _readers(item: repo.EvidenceItem) -> tuple[Capability, ...]:
    return SURVEY_EVIDENCE_READERS if item.parent_kind == "SURVEY" else CASE_EVIDENCE_READERS


async def supersede_evidence(
    session: AsyncSession, principal: Principal, evidence_id: UUID, *, reason: str
) -> repo.EvidenceItem:
    async def operation() -> repo.EvidenceItem:
        clean_reason = clean(reason, required="A reason")
        assert clean_reason is not None
        async with session.begin():
            item = await repo.get_evidence(session, evidence_id, for_update=True)
            if item is None:
                raise err("not_found", "The evidence was not found.", 404)
            if item.parent_kind == "SURVEY":
                survey = await cadastre_repo.get_m5_survey(session, item.parent_id, for_update=True)
                assert survey is not None
                if survey.assigned_surveyor_subject != principal.subject:
                    raise err("survey_forbidden", "This survey is not assigned to you.", 403)
                if survey.status not in ("ASSIGNED", "IN_PROGRESS"):
                    raise err("survey_immutable", "Evidence of a submitted survey is frozen.")
                await cadastre_repo.advance_capture(session, item.parent_id)
            else:
                where = await where_of(session, ResourceKind.FIELD_EVIDENCE, evidence_id)
                writers = (
                    CASE_EVIDENCE_WRITERS
                    if item.parent_kind == "RESURVEY_CASE"
                    else PROPOSAL_EVIDENCE_WRITERS
                )
                _require_any(principal, writers, where)
            if not await guarded(
                repo.supersede(session, evidence_id, principal.subject, clean_reason)
            ):
                raise err("evidence_state_invalid", "The evidence is already superseded.")
            await audit.record(
                session,
                principal,
                "FIELD_EVIDENCE_SUPERSEDED",
                "SUCCESS",
                "FIELD_EVIDENCE",
                evidence_id,
                None,
                {"parent": item.parent_kind, "parentId": str(item.parent_id)},
                permission=Capability.SURVEY_CAPTURE.value
                if item.parent_kind == "SURVEY"
                else Capability.SURVEY_ASSIGN.value,
            )
            updated = await repo.get_evidence(session, evidence_id)
        assert updated is not None
        return updated

    return await audited(
        session,
        principal,
        "FIELD_EVIDENCE_SUPERSEDED",
        "FIELD_EVIDENCE",
        evidence_id,
        ResourceKind.FIELD_EVIDENCE,
        Capability.SURVEY_ASSIGN,
        operation,
    )


async def download_url(session: AsyncSession, principal: Principal, evidence_id: UUID) -> str:
    """A short-lived presigned URL for an authorised reader (audited). 503 when the
    object is missing from storage; 404 when the evidence has no file."""

    async def operation() -> str:
        async with session.begin():
            item = await repo.get_evidence(session, evidence_id)
            if item is None:
                raise err("not_found", "The evidence was not found.", 404)
            where = await where_of(session, ResourceKind.FIELD_EVIDENCE, evidence_id)
            _require_any(principal, _readers(item), where)
            if item.object_key is None:
                raise err("not_found", "This evidence has no file.", 404)
            storage = get_object_storage()
            try:
                await storage.head_object(StorageBucket.SURVEY_PHOTOS, item.object_key)
            except ObjectNotFoundError:
                raise err(
                    "evidence_unavailable", "The evidence file is temporarily unavailable.", 503
                ) from None
            url = await storage.presign_download(
                StorageBucket.SURVEY_PHOTOS,
                item.object_key,
                AccessGrant(subject=principal.subject, reason="field_evidence_review"),
            )
            await audit.record(
                session,
                principal,
                "FIELD_EVIDENCE_ACCESS_GRANTED",
                "SUCCESS",
                "FIELD_EVIDENCE",
                evidence_id,
                None,
                {"parent": item.parent_kind, "parentId": str(item.parent_id)},
                permission=_readers(item)[0].value,
                district_id=where.district_id,
            )
            return url

    return await audited(
        session,
        principal,
        "FIELD_EVIDENCE_ACCESS_GRANTED",
        "FIELD_EVIDENCE",
        evidence_id,
        ResourceKind.FIELD_EVIDENCE,
        Capability.SURVEY_REVIEW,
        operation,
    )
