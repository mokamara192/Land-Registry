"""PR1-M6 officer review, survey decisions and land registration.

Everything an officer decides is decided here, server-side, against state read
inside the deciding transaction. Nothing the browser loaded earlier is trusted:
the application and survey are re-locked, their versions re-checked, and the
geometry re-validated by PostGIS before any change is written.

Distinct records are kept distinct (docs/prototype/PR1-M6-WORKFLOW.md):

    citizen claim + provisional geometry   registration_applications
    surveyor observations                  survey_points / survey_photos
    submitted survey geometry              surveys.draft_geometry (immutable)
    accepted survey geometry               survey_reviews.accepted_geometry (copy)
    authoritative registered geometry      parcels.geometry (copy of the accepted copy)
    ownership interest                     ownership_interests (+ trigger history)

Lock order is always application, then survey, then the parcel-register
advisory lock, so concurrent decisions serialise instead of deadlocking.

Scope: no Fabric transaction (M7), certificate or QR (M8) or transfer (M9) is
created. A registered parcel is `ledger_status = NOT_ANCHORED`.

PROTOTYPE: not a legal registration. LEGAL VALIDATION REQUIRED.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from fastapi import status
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.authz.context import ScopeSet
from app.core.config import Settings
from app.core.errors import DomainError
from app.core.logging import get_logger
from app.core.security import Principal
from app.db.errors import translate_db_error
from app.gis.errors import SpatialConflictError
from app.gis.validation import ValidationReport, report_to_dict
from app.repositories import applications as app_repo
from app.repositories import audit as audit_repo
from app.repositories import cadastre as cadastre_repo
from app.repositories import review as repo
from app.repositories import survey_qa as qa_repo
from app.services import audit
from app.services.applications import _required_document_types
from app.services.authorization import Capability
from app.services.cadastre import gis_service
from app.services.storage import (
    AccessGrant,
    ObjectNotFoundError,
    StorageBucket,
    get_object_storage,
)
from app.services.workflow import (
    EDITABLE_STATUSES,
    SURVEY_DECISION_STATUSES,
)
from app.workflow.applications import REGISTRATION_APPLICATION as APPLICATION_WORKFLOW

logger = get_logger(__name__)

#: PR2-M3: survey states a land officer's registry review may decide.
REGISTRY_REVIEWABLE_SURVEY_STATUSES = ("SUBMITTED_FOR_REVIEW", "QA_APPROVED")

MAX_IDEMPOTENCY_KEY_LENGTH = 200
MAX_TEXT = 2000

#: Single-applicant initial interests M6 can create. Placeholder vocabulary.
#: LEGAL VALIDATION REQUIRED.
INITIAL_INTEREST_TYPES = ("FREEHOLD_SOLE", "LEASEHOLD", "CUSTOMARY")

#: Survey decision -> (application target status, workflow action). PR2-M4 M4-A: the
#: targets come from the code-defined registry entry of each action.
SURVEY_DECISIONS = {
    decision: (APPLICATION_WORKFLOW.target(action), action)
    for decision, action in (
        ("ACCEPTED", "SURVEY_ACCEPTED"),
        ("REJECTED", "SURVEY_REJECTED"),
        ("CORRECTION_REQUESTED", "SURVEY_CORRECTION_REQUESTED"),
    )
}


class ReviewError(DomainError):
    """A sanitised M6 workflow refusal with a stable lower-snake-case code."""

    code = "review_error"
    http_status = status.HTTP_409_CONFLICT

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


def _err(code: str, message: str, http_status: int = 409, **details: Any) -> ReviewError:
    return ReviewError(code, message, http_status=http_status, details=details or None)


def _fingerprint(value: dict[str, Any]) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    return hashlib.sha256(encoded).hexdigest()


def _require_key(key: str) -> None:
    if not key.strip() or len(key) > MAX_IDEMPOTENCY_KEY_LENGTH:
        raise _err(
            "idempotency_key_required", "A valid Idempotency-Key is required.", http_status=422
        )


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > MAX_TEXT:
        raise _err(
            "text_too_long", f"Text fields are limited to {MAX_TEXT} characters.", http_status=422
        )
    return cleaned


def _not_found(kind: str) -> ReviewError:
    return _err(f"{kind}_not_found", f"The {kind} was not found.", http_status=404)


def _version_conflict(current: int) -> ReviewError:
    return _err(
        "review_version_conflict",
        "The case changed since it was loaded. Reload it before deciding.",
        currentVersion=current,
    )


def _state_invalid(current: str, allowed: tuple[str, ...]) -> ReviewError:
    return _err(
        "review_state_invalid",
        f"This action is not permitted while the application is {current}.",
        currentStatus=current,
        allowedStatuses=list(allowed),
    )


def _separation_of_duties(
    principal: Principal, *, applicant_subject: str | None, surveyor_subject: str | None
) -> None:
    """An officer may not decide their own application or their own survey."""
    if applicant_subject is not None and principal.subject == applicant_subject:
        raise _err(
            "officer_forbidden",
            "You cannot decide an application you submitted.",
            http_status=403,
            rule="applicant_cannot_decide",
        )
    if surveyor_subject is not None and principal.subject == surveyor_subject:
        raise _err(
            "officer_forbidden",
            "You cannot review a survey you captured.",
            http_status=403,
            rule="surveyor_cannot_decide",
        )


async def _guarded[T](coro: Awaitable[T]) -> T:
    try:
        return await coro
    except DBAPIError as exc:
        translated = translate_db_error(exc)
        if translated is None:
            raise
        if isinstance(translated, SpatialConflictError):
            raise _err(
                "parcel_conflict",
                "The boundary now intersects an active parcel.",
                rule="parcels_no_interior_overlap",
            ) from None
        raise translated from None


async def _audited[T](
    session: AsyncSession,
    principal: Principal,
    action: str,
    resource_type: str,
    resource_id: UUID | None,
    application_id: UUID | None,
    operation: Callable[[], Awaitable[T]],
) -> T:
    """Run a decision; record any refusal in its own transaction, then re-raise."""
    try:
        return await operation()
    except DomainError as exc:
        await audit.record_outside(
            session,
            principal,
            action,
            audit.outcome_for(exc),
            resource_type,
            resource_id,
            application_id,
            {"code": exc.code},
        )
        raise


# ---------------------------------------------------------------------------
# Read models
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class ApplicationReview:
    application: app_repo.ApplicationRow
    documents: list[app_repo.DocumentRow]
    surveys: list[repo.ReviewSurveyRow]
    survey_reviews: list[repo.SurveyReviewRow]
    decision: repo.RegistrationDecisionRow | None
    history: list[repo.StatusHistoryRow]
    audit_trail: list[audit_repo.AuditRow]


@dataclass(frozen=True, slots=True)
class SurveyReview:
    survey: repo.ReviewSurveyRow
    application: app_repo.ApplicationRow
    points: list[Any]
    photos: list[repo.PhotoRow]
    validation: ValidationReport
    nearby: list[repo.NearbyParcelRow]
    review: repo.SurveyReviewRow | None
    #: PR2-M3: QA_APPROVED, PR1_PRE_QA or None; and the QA history of the survey.
    qa_basis: str | None = None
    qa_reviews: tuple[qa_repo.QaReviewRow, ...] = ()


@dataclass(frozen=True, slots=True)
class SurveyDecisionResult:
    application: app_repo.ApplicationRow
    survey: repo.ReviewSurveyRow
    review: repo.SurveyReviewRow
    replayed: bool


@dataclass(frozen=True, slots=True)
class RegistrationResult:
    application: app_repo.ApplicationRow
    decision: repo.RegistrationDecisionRow
    parcel: cadastre_repo.ParcelRow | None
    interests: list[repo.InterestRow]
    replayed: bool


async def _reviewable_application(
    session: AsyncSession, application_id: UUID, *, for_update: bool = False
) -> app_repo.ApplicationRow:
    """Officers see submitted cases only. Citizen drafts are not reviewable."""
    application = await app_repo.find_application(session, application_id, for_update=for_update)
    if application is None or application.status in EDITABLE_STATUSES:
        raise _not_found("application")
    return application


async def review_queue(
    session: AsyncSession,
    *,
    statuses: list[str],
    district_code: str | None,
    community_code: str | None,
    reference_prefix: str | None,
    sort: str,
    descending: bool,
    page: int,
    page_size: int,
    scope: ScopeSet,
) -> tuple[list[repo.QueueRow], int]:
    return await repo.review_queue(
        session,
        statuses=statuses,
        district_code=district_code,
        community_code=community_code,
        reference_prefix=reference_prefix,
        sort=sort,
        descending=descending,
        page=page,
        page_size=page_size,
        scope=scope,
    )


async def get_application_review(
    session: AsyncSession, principal: Principal, application_id: UUID
) -> ApplicationReview:
    async def operation() -> ApplicationReview:
        async with session.begin():
            application = await _reviewable_application(session, application_id)
            result = ApplicationReview(
                application=application,
                documents=await app_repo.list_documents(session, application_id),
                surveys=await repo.list_application_surveys(session, application_id),
                survey_reviews=await repo.list_survey_reviews(session, application_id),
                decision=await repo.find_registration_decision(session, application_id),
                history=await repo.list_status_history(session, application_id),
                audit_trail=await audit_repo.list_for_application(session, application_id),
            )
            await audit.record(
                session,
                principal,
                "REVIEW_OPENED",
                "SUCCESS",
                "APPLICATION",
                application_id,
                application_id,
                {"status": application.status},
            )
            return result

    return await _audited(
        session,
        principal,
        "REVIEW_OPENED",
        "APPLICATION",
        application_id,
        application_id,
        operation,
    )


async def get_survey_review(
    session: AsyncSession, settings: Settings, principal: Principal, survey_id: UUID
) -> SurveyReview:
    async def operation() -> SurveyReview:
        async with session.begin():
            survey = await repo.get_review_survey(session, survey_id)
            if survey is None or survey.registration_application_id is None:
                raise _not_found("survey")
            application = await _reviewable_application(session, survey.registration_application_id)
            report = await gis_service(settings).validate(
                session, survey.draft_geometry, exclude_parcel_id=survey.parcel_id
            )
            focus = survey.draft_geometry or application.provisional_geometry
            nearby = await repo.nearby_parcels(session, focus) if focus else []
            result = SurveyReview(
                survey=survey,
                application=application,
                points=await cadastre_repo.list_m5_points(session, survey_id),
                photos=await repo.list_survey_photos(session, survey_id),
                validation=report,
                nearby=nearby,
                review=await repo.find_survey_review(session, survey_id),
                qa_basis=await qa_repo.qa_basis(session, survey_id),
                qa_reviews=tuple(await qa_repo.list_qa_reviews(session, survey_id)),
            )
            await audit.record(
                session,
                principal,
                "SURVEY_REVIEW_OPENED",
                "SUCCESS",
                "SURVEY",
                survey_id,
                application.id,
                {"surveyStatus": survey.status},
            )
            return result

    return await _audited(
        session, principal, "SURVEY_REVIEW_OPENED", "SURVEY", survey_id, None, operation
    )


# ---------------------------------------------------------------------------
# Start review
# ---------------------------------------------------------------------------
async def start_review(
    session: AsyncSession, principal: Principal, application_id: UUID, expected_version: int
) -> app_repo.ApplicationRow:
    async def operation() -> app_repo.ApplicationRow:
        async with session.begin():
            application = await _reviewable_application(session, application_id, for_update=True)
            transition = APPLICATION_WORKFLOW.transition("REVIEW_STARTED")
            if not transition.permits(application.status):
                raise _state_invalid(application.status, transition.sources)
            if application.version != expected_version:
                raise _version_conflict(application.version)
            _separation_of_duties(
                principal, applicant_subject=application.applicant_subject, surveyor_subject=None
            )
            target = APPLICATION_WORKFLOW.target(transition.action)
            if not await repo.update_review_status(
                session, application_id, expected_version, target
            ):
                raise _version_conflict(application.version)
            await repo.insert_status_history(
                session,
                application_id=application_id,
                from_status="SUBMITTED",
                to_status="UNDER_REVIEW",
                action="REVIEW_STARTED",
                actor_subject=principal.subject,
                actor_capability=Capability.APPLICATION_REVIEW.value,
            )
            await audit.record(
                session,
                principal,
                "REVIEW_STARTED",
                "SUCCESS",
                "APPLICATION",
                application_id,
                application_id,
                {"fromStatus": "SUBMITTED", "toStatus": "UNDER_REVIEW"},
            )
            updated = await app_repo.find_application(session, application_id)
        assert updated is not None
        return updated

    return await _audited(
        session,
        principal,
        "REVIEW_STARTED",
        "APPLICATION",
        application_id,
        application_id,
        operation,
    )


# ---------------------------------------------------------------------------
# Survey decisions
# ---------------------------------------------------------------------------
async def decide_survey(
    session: AsyncSession,
    settings: Settings,
    principal: Principal,
    survey_id: UUID,
    *,
    decision: str,
    expected_application_version: int,
    expected_survey_version: int,
    reason: str | None,
    internal_note: str | None,
    key: str,
) -> SurveyDecisionResult:
    """Accept, reject or request correction of one submitted survey revision.

    Exactly one decision per revision (unique `survey_reviews.survey_id`). A
    retry with the same Idempotency-Key and identical input replays the stored
    outcome even after the versions have moved on.
    """
    if decision not in SURVEY_DECISIONS:  # pragma: no cover - router passes a literal
        raise ValueError(decision)
    target_status, action = SURVEY_DECISIONS[decision]

    async def operation() -> SurveyDecisionResult:
        _require_key(key)
        clean_reason = _clean(reason)
        clean_note = _clean(internal_note)
        if decision != "ACCEPTED" and clean_reason is None:
            raise _err(
                "reason_required",
                "A reason is required to reject or request correction of a survey.",
                http_status=422,
            )
        fingerprint = _fingerprint(
            {
                "decision": decision,
                "surveyId": str(survey_id),
                "expectedApplicationVersion": expected_application_version,
                "expectedSurveyVersion": expected_survey_version,
                "reason": clean_reason,
                "internalNote": clean_note,
            }
        )
        async with session.begin():
            probe = await repo.get_review_survey(session, survey_id)
            if probe is None or probe.registration_application_id is None:
                raise _not_found("survey")
            application_id = probe.registration_application_id
            # Lock order: application, then survey.
            application = await _reviewable_application(session, application_id, for_update=True)
            survey = await repo.get_review_survey(session, survey_id, for_update=True)
            assert survey is not None

            existing = await repo.find_survey_review(session, survey_id)
            if existing is not None:
                if existing.idempotency_key == key:
                    if existing.request_sha256 != fingerprint:
                        raise _err(
                            "idempotency_key_reused",
                            "This Idempotency-Key was used for a different decision.",
                        )
                    await audit.record(
                        session,
                        principal,
                        action,
                        "REPLAYED",
                        "SURVEY",
                        survey_id,
                        application_id,
                        {"decision": existing.decision},
                    )
                    return SurveyDecisionResult(application, survey, existing, True)
                raise _err(
                    "survey_already_decided",
                    "This survey revision already has a review decision.",
                    decision=existing.decision,
                )

            decision_transition = APPLICATION_WORKFLOW.transition(action)
            if not decision_transition.permits(application.status):
                raise _state_invalid(application.status, decision_transition.sources)
            if application.version != expected_application_version:
                raise _version_conflict(application.version)
            # PR2-M3 (ADR-0022 C-4): registry review follows survey QA. A survey can be
            # rejected or sent back before QA, but accepted only once QA has approved its
            # current capture revision (the survey guard enforces the same rule).
            if survey.status not in REGISTRY_REVIEWABLE_SURVEY_STATUSES:
                raise _err(
                    "review_state_invalid",
                    f"Only a submitted survey can be reviewed; this one is {survey.status}.",
                    surveyStatus=survey.status,
                )
            if decision == "ACCEPTED" and (
                survey.status != "QA_APPROVED"
                or await qa_repo.qa_basis(session, survey_id) != "QA_APPROVED"
            ):
                raise _err(
                    "survey_qa_required",
                    "A survey can be accepted only after an approved technical QA review.",
                    surveyStatus=survey.status,
                )
            if survey.capture_version != expected_survey_version:
                raise _err(
                    "survey_version_conflict",
                    "The survey changed since it was loaded. Reload it before deciding.",
                    currentVersion=survey.capture_version,
                )
            _separation_of_duties(
                principal,
                applicant_subject=application.applicant_subject,
                surveyor_subject=survey.assigned_surveyor_subject,
            )

            report = await gis_service(settings).validate(
                session, survey.draft_geometry, exclude_parcel_id=survey.parcel_id
            )
            if decision == "ACCEPTED":
                if report.failure is not None:
                    raise _err(
                        "survey_geometry_invalid",
                        "The survey boundary is not a valid parcel geometry.",
                        http_status=422,
                        step=report.failure.step,
                        validationCode=report.failure.code,
                    )
                if report.has_conflicts:
                    raise _err(
                        "parcel_conflict",
                        "The survey boundary intersects an active parcel.",
                        conflicts=[
                            {"parcelRef": r.parcel_ref, "relationship": r.relationship.value}
                            for r in report.relations
                            if r.relationship.is_conflict
                        ],
                    )

            successor_id: UUID | None = None
            if decision == "CORRECTION_REQUESTED":
                assert clean_reason is not None
                successor_id = await _guarded(
                    repo.insert_successor_survey(
                        session,
                        survey,
                        principal.subject,
                        f"CORRECTION REQUESTED (revision {survey.revision}): {clean_reason}",
                    )
                )

            measurement = report.measurement
            await _guarded(
                repo.insert_survey_review(
                    session,
                    survey=survey,
                    application_id=application_id,
                    decision=decision,
                    area_sqm=measurement.area_sqm if measurement else None,
                    perimeter_m=measurement.perimeter_m if measurement else None,
                    measurement_srid=measurement.measurement_srid if measurement else None,
                    validation_report=report_to_dict(report),
                    reason=clean_reason,
                    internal_note=clean_note,
                    successor_survey_id=successor_id,
                    decided_by_subject=principal.subject,
                    idempotency_key=key,
                    request_sha256=fingerprint,
                )
            )
            if not await _guarded(repo.set_survey_decision(session, survey_id, decision)):
                raise _err("review_state_invalid", "The survey is no longer open for review.")
            if not await _guarded(
                repo.update_review_status(
                    session, application_id, expected_application_version, target_status
                )
            ):
                raise _version_conflict(application.version)
            await repo.insert_status_history(
                session,
                application_id=application_id,
                from_status=application.status,
                to_status=target_status,
                action=action,
                actor_subject=principal.subject,
                actor_capability=Capability.SURVEY_REVIEW.value,
                reason=clean_reason,
                survey_id=survey_id,
            )
            if decision == "CORRECTION_REQUESTED" and application.applicant_subject:
                await repo.insert_notification(
                    session,
                    application_id,
                    application.applicant_subject,
                    "SURVEY_CORRECTION_REQUESTED",
                )
            await audit.record(
                session,
                principal,
                action,
                "SUCCESS",
                "SURVEY",
                survey_id,
                application_id,
                {
                    "decision": decision,
                    "surveyRevision": survey.revision,
                    "surveyCaptureVersion": survey.capture_version,
                    "fromStatus": application.status,
                    "toStatus": target_status,
                    "successorSurveyId": str(successor_id) if successor_id else None,
                },
            )
            stored = await repo.find_survey_review(session, survey_id)
            updated_application = await app_repo.find_application(session, application_id)
            updated_survey = await repo.get_review_survey(session, survey_id)
        assert stored is not None and updated_application is not None
        assert updated_survey is not None
        logger.info(
            "survey_review_decided",
            survey_id=str(survey_id),
            decision=decision,
            subject=principal.subject,
        )
        return SurveyDecisionResult(updated_application, updated_survey, stored, False)

    return await _audited(session, principal, action, "SURVEY", survey_id, None, operation)


# ---------------------------------------------------------------------------
# Registration decisions
# ---------------------------------------------------------------------------
async def _registration_result(
    session: AsyncSession,
    application_id: UUID,
    decision: repo.RegistrationDecisionRow,
    *,
    replayed: bool,
) -> RegistrationResult:
    application = await app_repo.find_application(session, application_id)
    assert application is not None
    parcel = (
        await cadastre_repo.get_parcel(session, decision.parcel_id) if decision.parcel_id else None
    )
    interests = await repo.list_interests(session, decision.parcel_id) if decision.parcel_id else []
    return RegistrationResult(application, decision, parcel, interests, replayed)


async def approve_registration(
    session: AsyncSession,
    settings: Settings,
    principal: Principal,
    application_id: UUID,
    *,
    expected_version: int,
    interest_type: str,
    approval_note: str | None,
    internal_note: str | None,
    key: str,
) -> RegistrationResult:
    """Approve and register in ONE transaction.

    Decision, REGISTERED parcel, initial ownership interest, ownership history
    (database trigger), workflow history, events, notification and audit rows
    commit together or not at all. Fabric is not part of this transaction (M7).
    """

    async def operation() -> RegistrationResult:
        _require_key(key)
        if interest_type not in INITIAL_INTEREST_TYPES:  # pragma: no cover - schema literal
            raise _err("registration_precondition_failed", "Unsupported interest type.", 422)
        clean_note = _clean(approval_note)
        clean_internal = _clean(internal_note)
        fingerprint = _fingerprint(
            {
                "decision": "APPROVED",
                "applicationId": str(application_id),
                "expectedVersion": expected_version,
                "interestType": interest_type,
                "approvalNote": clean_note,
                "internalNote": clean_internal,
            }
        )
        approval = APPLICATION_WORKFLOW.transition("REGISTRATION_APPROVED")
        async with session.begin():
            application = await _reviewable_application(session, application_id, for_update=True)
            existing = await repo.find_registration_decision(session, application_id)
            if existing is not None:
                if existing.idempotency_key == key:
                    if existing.request_sha256 != fingerprint:
                        raise _err(
                            "idempotency_key_reused",
                            "This Idempotency-Key was used for a different decision.",
                        )
                    await audit.record(
                        session,
                        principal,
                        "REGISTRATION_APPROVED",
                        "REPLAYED",
                        "APPLICATION",
                        application_id,
                        application_id,
                        {"decision": existing.decision},
                    )
                    return await _registration_result(
                        session, application_id, existing, replayed=True
                    )
                if existing.decision == "APPROVED":
                    raise _err(
                        "registration_already_completed",
                        "This application is already registered.",
                        parcelId=str(existing.parcel_id),
                    )
                raise _state_invalid(application.status, approval.sources)

            if not approval.permits(application.status):
                if application.status in (*SURVEY_DECISION_STATUSES, "SUBMITTED"):
                    raise _err(
                        "survey_not_accepted",
                        "A survey must be accepted before registration can be approved.",
                        currentStatus=application.status,
                    )
                raise _state_invalid(application.status, approval.sources)
            if application.version != expected_version:
                raise _version_conflict(application.version)

            accepted = await repo.find_accepted_review(session, application_id)
            survey = await repo.get_review_survey(session, accepted.survey_id) if accepted else None
            if accepted is None or survey is None or survey.status != "ACCEPTED":
                raise _err(
                    "survey_not_accepted",
                    "No accepted survey exists for this application.",
                    http_status=422,
                )
            # PR2-M3 (ADR-0022 C-4): the accepted survey needs a QA basis - an approved
            # QA review of its capture revision, or the PR1_PRE_QA legacy marker
            # ("Accepted under PR1 (pre-QA)", L-1..L-4). The database repeats this check.
            if await qa_repo.qa_basis(session, survey.id) is None:
                raise _err(
                    "survey_qa_required",
                    "The accepted survey has no QA basis (QA approval or PR1_PRE_QA).",
                    http_status=422,
                )
            problems: list[str] = []
            if survey.registration_application_id != application_id:
                problems.append("accepted_survey_belongs_to_another_application")
            if survey.survey_purpose != "NEW_REGISTRATION":
                problems.append("accepted_survey_is_not_a_new_registration_survey")
            if survey.parcel_id is not None:
                problems.append("accepted_survey_already_references_a_parcel")
            if application.district_code is None:
                problems.append("application_has_no_district")
            documents = await app_repo.list_documents(session, application_id)
            active_types = {d.document_type for d in documents if d.status == "ACTIVE"}
            missing = sorted(set(_required_document_types(settings)) - active_types)
            if missing:
                problems.append("required_documents_missing")
            if problems:
                raise _err(
                    "registration_precondition_failed",
                    "The application does not meet the registration preconditions.",
                    http_status=422,
                    problems=problems,
                    missingDocumentTypes=missing,
                )
            _separation_of_duties(
                principal,
                applicant_subject=application.applicant_subject,
                surveyor_subject=survey.assigned_surveyor_subject,
            )

            # Final conflict check against the CURRENT register, serialised with
            # every other parcel writer (shared advisory lock with the trigger).
            await repo.lock_parcel_register(session)
            service = gis_service(settings)
            report = await service.validate(session, accepted.accepted_geometry)
            if report.failure is not None:
                raise _err(
                    "registration_geometry_invalid",
                    "The accepted geometry no longer passes validation.",
                    http_status=422,
                    step=report.failure.step,
                    validationCode=report.failure.code,
                )
            if report.has_conflicts:
                raise _err(
                    "parcel_conflict",
                    "The accepted boundary now intersects an active parcel.",
                    conflicts=[
                        {"parcelRef": r.parcel_ref, "relationship": r.relationship.value}
                        for r in report.relations
                        if r.relationship.is_conflict
                    ],
                )

            district_id, community_id, district_code = await repo.application_geography(
                session, application_id
            )
            assert district_id is not None and district_code is not None
            parcel_id = await _guarded(
                repo.insert_registered_parcel(
                    session,
                    survey_review_id=accepted.id,
                    district_id=district_id,
                    community_id=community_id,
                    district_code=district_code,
                    measurement_srid=service.crs.measurement_srid,
                    land_use=application.proposed_land_use,
                    tenure_type=application.proposed_tenure_type,
                    application_id=application_id,
                    survey_id=survey.id,
                    subject=principal.subject,
                )
            )
            decision_id = await _guarded(
                repo.insert_registration_decision(
                    session,
                    application_id=application_id,
                    decision="APPROVED",
                    application_version=application.version,
                    survey_review_id=accepted.id,
                    survey_id=survey.id,
                    parcel_id=parcel_id,
                    interest_type=interest_type,
                    final_validation_report=report_to_dict(report),
                    reason=clean_note,
                    internal_note=clean_internal,
                    decided_by_subject=principal.subject,
                    idempotency_key=key,
                    request_sha256=fingerprint,
                )
            )
            await repo.ownership_share_rule_immediate(session)
            interest_id = await _guarded(
                repo.insert_initial_interest(
                    session,
                    parcel_id=parcel_id,
                    person_id=application.applicant_person_id,
                    interest_type=interest_type,
                    subject=principal.subject,
                    registration_decision_id=decision_id,
                )
            )
            if not await _guarded(
                repo.update_review_status(
                    session,
                    application_id,
                    expected_version,
                    APPLICATION_WORKFLOW.target(approval.action),
                    registered_parcel_id=parcel_id,
                )
            ):
                raise _version_conflict(application.version)
            await repo.insert_status_history(
                session,
                application_id=application_id,
                from_status="SURVEY_ACCEPTED",
                to_status="REGISTERED",
                action="REGISTRATION_APPROVED",
                actor_subject=principal.subject,
                actor_capability=Capability.APPLICATION_APPROVE.value,
                reason=clean_note,
                survey_id=survey.id,
                parcel_id=parcel_id,
            )
            facts = {"parcelId": str(parcel_id), "surveyId": str(survey.id)}
            # REGISTRATION_APPROVED is the transition event above; these record
            # the two artefacts it created.
            for event in ("PARCEL_REGISTERED", "OWNERSHIP_REGISTERED"):
                await app_repo.add_event(session, application_id, event, principal.subject, facts)
            if application.applicant_subject:
                await repo.insert_notification(
                    session,
                    application_id,
                    application.applicant_subject,
                    "REGISTRATION_COMPLETED",
                )
            await audit.record(
                session,
                principal,
                "REGISTRATION_APPROVED",
                "SUCCESS",
                "APPLICATION",
                application_id,
                application_id,
                {
                    **facts,
                    "decisionId": str(decision_id),
                    "fromStatus": "SURVEY_ACCEPTED",
                    "toStatus": "REGISTERED",
                },
            )
            await audit.record(
                session,
                principal,
                "PARCEL_CREATED",
                "SUCCESS",
                "PARCEL",
                parcel_id,
                application_id,
                {"surveyReviewId": str(accepted.id), "ledgerStatus": "NOT_ANCHORED"},
            )
            await audit.record(
                session,
                principal,
                "OWNERSHIP_CREATED",
                "SUCCESS",
                "OWNERSHIP",
                interest_id,
                application_id,
                {"parcelId": str(parcel_id), "interestType": interest_type, "share": "1/1"},
            )
            stored = await repo.find_registration_decision(session, application_id)
            assert stored is not None
            result = await _registration_result(session, application_id, stored, replayed=False)
        logger.info(
            "registration_approved",
            application_id=str(application_id),
            parcel_id=str(parcel_id),
            subject=principal.subject,
        )
        return result

    return await _audited(
        session,
        principal,
        "REGISTRATION_APPROVED",
        "APPLICATION",
        application_id,
        application_id,
        operation,
    )


async def reject_registration(
    session: AsyncSession,
    principal: Principal,
    application_id: UUID,
    *,
    expected_version: int,
    reason: str | None,
    internal_note: str | None,
    key: str,
) -> RegistrationResult:
    """Reject the registration request. Creates no parcel and no ownership."""

    async def operation() -> RegistrationResult:
        _require_key(key)
        clean_reason = _clean(reason)
        clean_internal = _clean(internal_note)
        if clean_reason is None:
            raise _err(
                "reason_required",
                "A reason is required to reject a registration.",
                http_status=422,
            )
        fingerprint = _fingerprint(
            {
                "decision": "REJECTED",
                "applicationId": str(application_id),
                "expectedVersion": expected_version,
                "reason": clean_reason,
                "internalNote": clean_internal,
            }
        )
        rejection = APPLICATION_WORKFLOW.transition("REGISTRATION_REJECTED")
        async with session.begin():
            application = await _reviewable_application(session, application_id, for_update=True)
            existing = await repo.find_registration_decision(session, application_id)
            if existing is not None:
                if existing.idempotency_key == key:
                    if existing.request_sha256 != fingerprint:
                        raise _err(
                            "idempotency_key_reused",
                            "This Idempotency-Key was used for a different decision.",
                        )
                    await audit.record(
                        session,
                        principal,
                        "REGISTRATION_REJECTED",
                        "REPLAYED",
                        "APPLICATION",
                        application_id,
                        application_id,
                        {"decision": existing.decision},
                    )
                    return await _registration_result(
                        session, application_id, existing, replayed=True
                    )
                if existing.decision == "APPROVED":
                    raise _err(
                        "registration_already_completed",
                        "This application is already registered.",
                    )
                raise _state_invalid(application.status, rejection.sources)
            if not rejection.permits(application.status):
                raise _state_invalid(application.status, rejection.sources)
            if application.version != expected_version:
                raise _version_conflict(application.version)
            _separation_of_duties(
                principal, applicant_subject=application.applicant_subject, surveyor_subject=None
            )
            decision_id = await _guarded(
                repo.insert_registration_decision(
                    session,
                    application_id=application_id,
                    decision="REJECTED",
                    application_version=application.version,
                    survey_review_id=None,
                    survey_id=None,
                    parcel_id=None,
                    interest_type=None,
                    final_validation_report=None,
                    reason=clean_reason,
                    internal_note=clean_internal,
                    decided_by_subject=principal.subject,
                    idempotency_key=key,
                    request_sha256=fingerprint,
                )
            )
            if not await _guarded(
                repo.update_review_status(
                    session,
                    application_id,
                    expected_version,
                    APPLICATION_WORKFLOW.target(rejection.action),
                )
            ):
                raise _version_conflict(application.version)
            await repo.insert_status_history(
                session,
                application_id=application_id,
                from_status=application.status,
                to_status="REJECTED",
                action="REGISTRATION_REJECTED",
                actor_subject=principal.subject,
                actor_capability=Capability.APPLICATION_REJECT.value,
                reason=clean_reason,
            )
            if application.applicant_subject:
                await repo.insert_notification(
                    session,
                    application_id,
                    application.applicant_subject,
                    "APPLICATION_REJECTED",
                )
            await audit.record(
                session,
                principal,
                "REGISTRATION_REJECTED",
                "SUCCESS",
                "APPLICATION",
                application_id,
                application_id,
                {
                    "decisionId": str(decision_id),
                    "fromStatus": application.status,
                    "toStatus": "REJECTED",
                },
            )
            stored = await repo.find_registration_decision(session, application_id)
            assert stored is not None
            return await _registration_result(session, application_id, stored, replayed=False)

    return await _audited(
        session,
        principal,
        "REGISTRATION_REJECTED",
        "APPLICATION",
        application_id,
        application_id,
        operation,
    )


# ---------------------------------------------------------------------------
# Private evidence access (API-authorised presigned grants only)
# ---------------------------------------------------------------------------
async def document_download_url(
    session: AsyncSession, principal: Principal, application_id: UUID, document_id: UUID
) -> str:
    async def operation() -> str:
        async with session.begin():
            await _reviewable_application(session, application_id)
            document = await app_repo.find_document(session, document_id)
            if (
                document is None
                or document.application_id != application_id
                or document.status != "ACTIVE"
            ):
                raise _not_found("document")
            storage = get_object_storage()
            try:
                await storage.head_object(StorageBucket.DOCUMENTS, document.object_key)
            except ObjectNotFoundError:
                raise _err(
                    "evidence_unavailable",
                    "The document is temporarily unavailable.",
                    http_status=503,
                ) from None
            url = await storage.presign_download(
                StorageBucket.DOCUMENTS,
                document.object_key,
                AccessGrant(subject=principal.subject, reason="officer_application_review"),
            )
            await audit.record(
                session,
                principal,
                "DOCUMENT_ACCESS_GRANTED",
                "SUCCESS",
                "DOCUMENT",
                document_id,
                application_id,
                {"documentType": document.document_type},
            )
            return url

    return await _audited(
        session,
        principal,
        "DOCUMENT_ACCESS_GRANTED",
        "DOCUMENT",
        document_id,
        application_id,
        operation,
    )


async def photo_download_url(
    session: AsyncSession, principal: Principal, survey_id: UUID, photo_id: UUID
) -> str:
    async def operation() -> str:
        async with session.begin():
            survey = await repo.get_review_survey(session, survey_id)
            if survey is None or survey.registration_application_id is None:
                raise _not_found("survey")
            await _reviewable_application(session, survey.registration_application_id)
            photo = await repo.find_survey_photo(session, photo_id)
            if photo is None or photo.survey_id != survey_id or photo.status != "ACTIVE":
                raise _not_found("photo")
            storage = get_object_storage()
            try:
                await storage.head_object(StorageBucket.SURVEY_PHOTOS, photo.object_key)
            except ObjectNotFoundError:
                raise _err(
                    "evidence_unavailable",
                    "The photo is temporarily unavailable.",
                    http_status=503,
                ) from None
            url = await storage.presign_download(
                StorageBucket.SURVEY_PHOTOS,
                photo.object_key,
                AccessGrant(subject=principal.subject, reason="officer_survey_review"),
            )
            await audit.record(
                session,
                principal,
                "SURVEY_PHOTO_ACCESS_GRANTED",
                "SUCCESS",
                "SURVEY_PHOTO",
                photo_id,
                survey.registration_application_id,
                {"surveyId": str(survey_id)},
            )
            return url

    return await _audited(
        session,
        principal,
        "SURVEY_PHOTO_ACCESS_GRANTED",
        "SURVEY_PHOTO",
        photo_id,
        None,
        operation,
    )


# ---------------------------------------------------------------------------
# Ownership read model
# ---------------------------------------------------------------------------
async def parcel_ownership(
    session: AsyncSession, parcel_id: UUID
) -> tuple[cadastre_repo.ParcelRow, list[repo.InterestRow], list[repo.OwnershipHistoryRow]]:
    parcel = await cadastre_repo.get_parcel(session, parcel_id)
    if parcel is None:
        raise _not_found("parcel")
    return (
        parcel,
        await repo.list_interests(session, parcel_id),
        await repo.list_ownership_history(session, parcel_id),
    )
