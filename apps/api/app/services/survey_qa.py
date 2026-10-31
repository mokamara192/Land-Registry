"""PR2-M3 survey QA between field capture and registry review (ADR-0022 C-1, C-3, C-4).

Field Capture -> Survey QA -> Registry Review -> Authoritative Parcel.

* A QA reviewer is a surveyor holding `survey:qa_review` (and `survey:qa_return`,
  `survey:certify` for those actions) through an active surveyor membership whose scope
  covers the survey. The guard checks the permission and the jurisdiction; this service
  re-checks the jurisdiction for the certification flag.
* SoD-2: reviewer subject != `surveys.assigned_surveyor_subject`. Checked here, and again
  by the `survey_qa_reviews` insert guard in PostgreSQL (persistence boundary).
* SoD-3: the applicant of the case cannot QA it.
* QA approval is technical evidence only. It is not a maker-checker approval, it does not
  accept the survey (the land officer's registry review does that), and it never changes
  registered parcel geometry, status or anchors.
* Every decision is idempotent (Idempotency-Key + request fingerprint) and audited in the
  same transaction; every refusal is audited after rollback.

PROTOTYPE, synthetic data. Who may QA or certify a survey and the QA tolerances:
LEGAL VALIDATION REQUIRED. Tolerances here are configurable synthetic values.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi import status
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.authz.context import Jurisdiction
from app.authz.resolver import ResourceKind, resolve_in_transaction
from app.core.config import Settings
from app.core.errors import DomainError
from app.core.logging import get_logger
from app.core.security import AuthorizationError, OutsideJurisdictionError, Principal
from app.db.errors import pg_attribute, translate_db_error
from app.gis.validation import ValidationReport, report_to_dict
from app.repositories import field_evidence as evidence_repo
from app.repositories import review as review_repo
from app.repositories import survey_qa as repo
from app.services import audit
from app.services.authorization import Capability
from app.services.cadastre import gis_service

logger = get_logger(__name__)

QA_NOTICE = (
    "Technical survey QA on synthetic data. QA approval is evidence for the registry "
    "review; it does not accept the survey, register land or change any registered "
    "boundary. Who may QA or certify a survey and the QA tolerances: LEGAL VALIDATION "
    "REQUIRED."
)
PR1_PRE_QA_LABEL = "Accepted under PR1 (pre-QA)"

MAX_TEXT = 2000
MAX_KEY = 200
MIN_POINTS = 3
#: Synthetic default when an assignment sets no accuracy target. Not a statutory value.
DEFAULT_MAX_HORIZONTAL_ACCURACY_M = Decimal("5.00")
#: Synthetic minimum of photo evidence for the evidence-completeness check.
MIN_PHOTOS = 1

DECISIONS = ("APPROVED", "RETURNED")


class SurveyQaError(DomainError):
    """A sanitised QA refusal with a stable lower-snake-case code."""

    code = "survey_qa_error"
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


def _err(code: str, message: str, http_status: int = 409, **details: Any) -> SurveyQaError:
    return SurveyQaError(code, message, http_status=http_status, details=details or None)


def _fingerprint(value: dict[str, Any]) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    return hashlib.sha256(encoded).hexdigest()


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > MAX_TEXT:
        raise _err("text_too_long", f"Text fields are limited to {MAX_TEXT} characters.", 422)
    return cleaned


def _require_key(key: str) -> None:
    if not key.strip() or len(key) > MAX_KEY:
        raise _err("idempotency_key_required", "A valid Idempotency-Key is required.", 422)


def _sod(principal: Principal, *, surveyor_subject: str, applicant_subject: str | None) -> None:
    """SoD-2 and SoD-3 (the database repeats SoD-2 at the insert)."""
    if principal.subject == surveyor_subject:
        raise _err(
            "qa_forbidden",
            "You cannot QA a survey you were assigned to capture.",
            403,
            rule="assigned_surveyor_cannot_qa",
        )
    if applicant_subject is not None and principal.subject == applicant_subject:
        raise _err(
            "qa_forbidden",
            "You cannot QA a survey of an application you submitted.",
            403,
            rule="applicant_cannot_qa",
        )


async def _guarded[T](coro: Awaitable[T]) -> T:
    try:
        return await coro
    except DBAPIError as exc:
        if (pg_attribute(exc, "sqlstate") or pg_attribute(exc, "pgcode")) == "42501":
            raise _err(
                "qa_forbidden",
                "The database refused this QA reviewer (separation of duties).",
                403,
                rule="assigned_surveyor_cannot_qa",
            ) from None
        translated = translate_db_error(exc)
        if translated is None:
            raise
        raise translated from None


async def _audited[T](
    session: AsyncSession,
    principal: Principal,
    action: str,
    survey_id: UUID,
    operation: Callable[[], Awaitable[T]],
) -> T:
    """Run an operation; record any refusal in its own transaction, then re-raise.

    The refusal carries the survey's district, so auditors scoped to that district see it
    (the audit search is filtered by jurisdiction).
    """
    try:
        return await operation()
    except DomainError as exc:
        await audit.record_outside(
            session,
            principal,
            action,
            audit.outcome_for(exc),
            "SURVEY_QA",
            survey_id,
            None,
            {"code": exc.code},
            permission=Capability.SURVEY_QA_REVIEW.value,
            district_id=await _district_after_refusal(session, survey_id),
        )
        raise


async def _district_after_refusal(session: AsyncSession, survey_id: UUID) -> UUID | None:
    """The survey's district, read in a fresh transaction after a refused operation."""
    try:
        if session.in_transaction():
            await session.rollback()
        async with session.begin():
            where = await resolve_in_transaction(session, ResourceKind.SURVEY, survey_id)
    except DBAPIError:  # never mask the refusal itself
        return None
    return where.district_id if where else None


# ---------------------------------------------------------------------------
# QA checks (prompt §19). Recorded with every decision.
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class QaCheck:
    code: str
    status: str  # PASS | WARN | FAIL
    detail: str
    blocking: bool


@dataclass(frozen=True, slots=True)
class EvidenceSummary:
    point_count: int
    points_without_accuracy: int
    max_horizontal_accuracy_m: Decimal | None
    active_photos: int


async def _evidence(session: AsyncSession, survey_id: UUID) -> EvidenceSummary:
    r = (
        await session.execute(
            text(
                """
                SELECT (SELECT count(*) FROM survey_points p WHERE p.survey_id = s.id) AS points,
                       (SELECT count(*) FROM survey_points p
                         WHERE p.survey_id = s.id AND p.horizontal_accuracy_m IS NULL)
                           AS no_accuracy,
                       (SELECT max(p.horizontal_accuracy_m) FROM survey_points p
                         WHERE p.survey_id = s.id) AS max_accuracy,
                       (SELECT count(*) FROM survey_photos ph
                         WHERE ph.survey_id = s.id AND ph.status = 'ACTIVE') AS photos
                  FROM surveys s WHERE s.id = CAST(:s AS uuid)
                """
            ),
            {"s": str(survey_id)},
        )
    ).one()
    return EvidenceSummary(r.points, r.no_accuracy, r.max_accuracy, r.photos)


def run_checks(
    report: ValidationReport, evidence: EvidenceSummary, accuracy_target_m: Decimal | None
) -> list[QaCheck]:
    """Deterministic QA checks over the live PostGIS report and the stored evidence.

    FAIL + blocking means the survey cannot be QA-approved (it can be returned). WARN is
    recorded for the reviewer's judgement. Pure function: unit-tested without a database.
    """
    checks: list[QaCheck] = []
    checks.append(
        QaCheck(
            "POINT_COUNT",
            "PASS" if evidence.point_count >= MIN_POINTS else "FAIL",
            f"{evidence.point_count} boundary points (minimum {MIN_POINTS}).",
            evidence.point_count < MIN_POINTS,
        )
    )
    failure = report.failure
    self_intersection = failure is not None and failure.step == "no_self_intersection"
    checks.append(
        QaCheck(
            "SELF_INTERSECTION",
            "FAIL" if self_intersection else ("PASS" if failure is None else "WARN"),
            "Boundary self-intersects."
            if self_intersection
            else "No self-intersection found."
            if failure is None
            else "Not evaluated: an earlier validation step failed.",
            self_intersection,
        )
    )
    checks.append(
        QaCheck(
            "GEOMETRY_VALID",
            "PASS" if report.geometry_valid else "FAIL",
            "PostGIS validation passed."
            if report.geometry_valid
            else f"PostGIS validation failed at {failure.step if failure else 'unknown'}.",
            not report.geometry_valid,
        )
    )
    measurement = report.measurement
    checks.append(
        QaCheck(
            "AREA_PERIMETER",
            "PASS" if measurement is not None else "FAIL",
            (
                f"Recomputed in EPSG:{measurement.measurement_srid}: "
                f"{measurement.area_sqm} m2, perimeter {measurement.perimeter_m} m."
            )
            if measurement is not None
            else "Area and perimeter could not be computed.",
            measurement is None,
        )
    )
    checks.append(
        QaCheck(
            "OVERLAP",
            "FAIL" if report.has_conflicts else "PASS",
            "Interior overlaps an active parcel."
            if report.has_conflicts
            else "No interior overlap with an active parcel.",
            report.has_conflicts,
        )
    )
    adjacent = [r.parcel_ref for r in report.relations if not r.relationship.is_conflict]
    checks.append(
        QaCheck(
            "ADJACENT_PARCELS",
            "PASS",
            f"{len(adjacent)} touching or nearby parcel(s): {', '.join(adjacent) or 'none'}.",
            False,
        )
    )
    tolerance = accuracy_target_m or DEFAULT_MAX_HORIZONTAL_ACCURACY_M
    worst = evidence.max_horizontal_accuracy_m
    if evidence.points_without_accuracy:
        accuracy_status, accuracy_detail = (
            "WARN",
            f"{evidence.points_without_accuracy} point(s) have no accuracy metadata.",
        )
    elif worst is not None and worst > tolerance:
        accuracy_status, accuracy_detail = (
            "WARN",
            f"Worst horizontal accuracy {worst} m exceeds the {tolerance} m tolerance.",
        )
    else:
        accuracy_status, accuracy_detail = (
            "PASS",
            f"Worst horizontal accuracy {worst} m within the {tolerance} m tolerance.",
        )
    checks.append(QaCheck("ACCURACY", accuracy_status, accuracy_detail, False))
    checks.append(
        QaCheck(
            "EVIDENCE",
            "PASS" if evidence.active_photos >= MIN_PHOTOS else "WARN",
            f"{evidence.active_photos} photo(s) attached (synthetic minimum {MIN_PHOTOS}).",
            False,
        )
    )
    return checks


def _checks_document(
    checks: list[QaCheck], report: ValidationReport, tolerance: Decimal
) -> dict[str, Any]:
    return {
        "checks": [
            {"code": c.code, "status": c.status, "detail": c.detail, "blocking": c.blocking}
            for c in checks
        ],
        "toleranceM": str(tolerance),
        "toleranceNote": "Configurable synthetic value. LEGAL VALIDATION REQUIRED.",
        "validation": report_to_dict(report),
    }


# ---------------------------------------------------------------------------
# Read models
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class QaDetail:
    survey: review_repo.ReviewSurveyRow
    application_reference: str | None
    applicant_subject: str | None
    application_status: str | None
    validation: ValidationReport
    checks: list[QaCheck]
    tolerance_m: Decimal
    evidence: EvidenceSummary
    reviews: list[repo.QaReviewRow]
    qa_basis: str | None
    #: PR2-M3 legacy exception: L-1..L-4 criteria an ACCEPTED survey fails (else empty).
    failed_criteria: tuple[str, ...] = ()
    legacy_reviews: tuple[repo.LegacyQaReviewRow, ...] = ()
    #: The resurvey case (id, reference) of a parcel-only RESURVEY, if any.
    resurvey_case: tuple[UUID, str] | None = None
    #: PR2-M3 field evidence of this survey lineage (`field_evidence.EvidenceItem`).
    field_evidence: tuple[Any, ...] = ()


@dataclass(frozen=True, slots=True)
class QaDecisionResult:
    survey: review_repo.ReviewSurveyRow
    review: repo.QaReviewRow | None
    replayed: bool


async def _application(session: AsyncSession, application_id: UUID | None) -> Any:
    if application_id is None:
        return None
    return (
        await session.execute(
            text(
                """
                SELECT id, reference_no, applicant_subject, status
                  FROM registration_applications WHERE id = CAST(:a AS uuid)
                """
            ),
            {"a": str(application_id)},
        )
    ).one_or_none()


async def _own_parcel(session: AsyncSession, survey: review_repo.ReviewSurveyRow) -> UUID | None:
    """The parcel a survey describes, excluded from its own overlap check: the surveyed
    parcel of a RESURVEY, or the parcel registered from this survey (legacy QA)."""
    if survey.parcel_id is not None:
        return survey.parcel_id
    found: UUID | None = (
        await session.execute(
            text("SELECT id FROM parcels WHERE source_survey_id = CAST(:s AS uuid)"),
            {"s": str(survey.id)},
        )
    ).scalar_one_or_none()
    return found


async def _lock_application(session: AsyncSession, application_id: UUID | None) -> None:
    """Same lock order as the officer decision: application, then survey."""
    if application_id is not None:
        await session.execute(
            text("SELECT 1 FROM registration_applications WHERE id = CAST(:a AS uuid) FOR UPDATE"),
            {"a": str(application_id)},
        )


async def queue(
    session: AsyncSession, principal: Principal, *, page: int, page_size: int
) -> tuple[list[repo.QaQueueRow], int]:
    scope = principal.authz.scope_for(Capability.SURVEY_QA_REVIEW)
    async with session.begin():
        return await repo.qa_queue(
            session,
            scope,
            list(repo.QA_QUEUE_STATUSES),
            limit=page_size,
            offset=(page - 1) * page_size,
        )


async def detail(
    session: AsyncSession, settings: Settings, principal: Principal, survey_id: UUID
) -> QaDetail:
    async def operation() -> QaDetail:
        async with session.begin():
            survey = await review_repo.get_review_survey(session, survey_id)
            if survey is None:
                raise _err("survey_not_found", "The survey was not found.", 404)
            application = await _application(session, survey.registration_application_id)
            report = await gis_service(settings).validate(
                session,
                survey.draft_geometry,
                exclude_parcel_id=await _own_parcel(session, survey),
            )
            evidence = await _evidence(session, survey_id)
            tolerance = survey.horizontal_accuracy_target_m or DEFAULT_MAX_HORIZONTAL_ACCURACY_M
            basis = await repo.qa_basis(session, survey_id)
            failed: list[str] = []
            if survey.status == "ACCEPTED" and basis in (None, "LEGACY_QA_APPROVED"):
                failed = await repo.failed_legacy_criteria(session, survey_id)
            result = QaDetail(
                survey=survey,
                application_reference=application.reference_no if application else None,
                applicant_subject=application.applicant_subject if application else None,
                application_status=application.status if application else None,
                validation=report,
                checks=run_checks(report, evidence, survey.horizontal_accuracy_target_m),
                tolerance_m=tolerance,
                evidence=evidence,
                reviews=await repo.list_qa_reviews(session, survey_id),
                qa_basis=basis,
                failed_criteria=tuple(failed),
                legacy_reviews=tuple(await repo.list_legacy_reviews(session, survey_id)),
                resurvey_case=await repo.resurvey_case_of(session, survey_id),
                field_evidence=tuple(
                    await evidence_repo.list_for_survey_lineage(session, survey_id)
                ),
            )
            await audit.record(
                session,
                principal,
                "SURVEY_QA_OPENED",
                "SUCCESS",
                "SURVEY_QA",
                survey_id,
                application.id if application else None,
                {"surveyStatus": survey.status},
                permission=Capability.SURVEY_QA_REVIEW.value,
            )
            return result

    return await _audited(session, principal, "SURVEY_QA_OPENED", survey_id, operation)


def allowed_actions(principal: Principal, detail: QaDetail) -> list[str]:
    """Presentation hint only. The API re-checks every rule on each action."""
    s = detail.survey
    if principal.subject == s.assigned_surveyor_subject or (
        detail.applicant_subject is not None and principal.subject == detail.applicant_subject
    ):
        return []
    held = set(principal.permissions)
    actions: list[str] = []
    if s.status == "SUBMITTED_FOR_REVIEW" and Capability.SURVEY_QA_REVIEW.value in held:
        actions.append("START_QA")
    if (
        s.status == "ACCEPTED"
        and detail.failed_criteria
        and detail.qa_basis is None
        and not any(r.survey_capture_version == s.capture_version for r in detail.legacy_reviews)
        and Capability.SURVEY_QA_REVIEW.value in held
    ):
        if not any(c.blocking and c.status == "FAIL" for c in detail.checks):
            actions.append("LEGACY_APPROVE")
        actions.append("LEGACY_NOT_APPROVE")
    if s.status == "QA_IN_REVIEW":
        if Capability.SURVEY_QA_REVIEW.value in held and not any(
            c.blocking and c.status == "FAIL" for c in detail.checks
        ):
            actions.append("APPROVE_QA")
            if Capability.SURVEY_CERTIFY.value in held:
                actions.append("APPROVE_AND_CERTIFY")
        if Capability.SURVEY_QA_RETURN.value in held:
            actions.append("RETURN_QA")
    return actions


async def start(
    session: AsyncSession, principal: Principal, survey_id: UUID, *, expected_version: int
) -> QaDecisionResult:
    """SUBMITTED_FOR_REVIEW -> QA_IN_REVIEW. Nothing else about the survey changes."""

    async def operation() -> QaDecisionResult:
        async with session.begin():
            probe = await review_repo.get_review_survey(session, survey_id)
            if probe is None:
                raise _err("survey_not_found", "The survey was not found.", 404)
            await _lock_application(session, probe.registration_application_id)
            survey = await review_repo.get_review_survey(session, survey_id, for_update=True)
            assert survey is not None
            application = await _application(session, survey.registration_application_id)
            _sod(
                principal,
                surveyor_subject=survey.assigned_surveyor_subject,
                applicant_subject=application.applicant_subject if application else None,
            )
            if survey.status == "QA_IN_REVIEW":
                await audit.record(
                    session,
                    principal,
                    "SURVEY_QA_STARTED",
                    "REPLAYED",
                    "SURVEY_QA",
                    survey_id,
                    application.id if application else None,
                    {"surveyStatus": survey.status},
                    permission=Capability.SURVEY_QA_REVIEW.value,
                )
                return QaDecisionResult(survey, None, True)
            if survey.status != "SUBMITTED_FOR_REVIEW":
                raise _err(
                    "qa_state_invalid",
                    f"Only a submitted survey can enter QA; this one is {survey.status}.",
                    surveyStatus=survey.status,
                )
            if survey.capture_version != expected_version:
                raise _err(
                    "survey_version_conflict",
                    "The survey changed since it was loaded. Reload it first.",
                    currentVersion=survey.capture_version,
                )
            if not await _guarded(
                repo.set_survey_status(session, survey_id, "SUBMITTED_FOR_REVIEW", "QA_IN_REVIEW")
            ):
                raise _err("qa_state_invalid", "The survey is no longer awaiting QA.")
            await audit.record(
                session,
                principal,
                "SURVEY_QA_STARTED",
                "SUCCESS",
                "SURVEY_QA",
                survey_id,
                application.id if application else None,
                {
                    "fromStatus": "SUBMITTED_FOR_REVIEW",
                    "toStatus": "QA_IN_REVIEW",
                    "surveyCaptureVersion": survey.capture_version,
                },
                permission=Capability.SURVEY_QA_REVIEW.value,
            )
            updated = await review_repo.get_review_survey(session, survey_id)
        assert updated is not None
        return QaDecisionResult(updated, None, False)

    return await _audited(session, principal, "SURVEY_QA_STARTED", survey_id, operation)


async def decide(
    session: AsyncSession,
    settings: Settings,
    principal: Principal,
    survey_id: UUID,
    *,
    decision: str,
    expected_version: int,
    certify: bool,
    reason: str | None,
    comment: str | None,
    key: str,
) -> QaDecisionResult:
    """QA_IN_REVIEW -> QA_APPROVED (optionally certified) or QA_RETURNED.

    A return opens the next survey revision for the same surveyor (the PR1 successor
    rule); the returned revision is never reopened. The application status is unchanged.
    """
    if decision not in DECISIONS:  # pragma: no cover - router passes a literal
        raise ValueError(decision)
    action = "SURVEY_QA_APPROVED" if decision == "APPROVED" else "SURVEY_QA_RETURNED"

    async def operation() -> QaDecisionResult:
        _require_key(key)
        clean_reason = _clean(reason)
        clean_comment = _clean(comment)
        if decision == "RETURNED" and clean_reason is None:
            raise _err("reason_required", "A reason is required to return a survey from QA.", 422)
        if decision == "RETURNED" and certify:
            raise _err("certify_not_allowed", "Only an approval can be certified.", 422)
        fingerprint = _fingerprint(
            {
                "decision": decision,
                "surveyId": str(survey_id),
                "expectedVersion": expected_version,
                "certify": certify,
                "reason": clean_reason,
                "comment": clean_comment,
            }
        )
        async with session.begin():
            probe = await review_repo.get_review_survey(session, survey_id)
            if probe is None:
                raise _err("survey_not_found", "The survey was not found.", 404)
            await _lock_application(session, probe.registration_application_id)
            survey = await review_repo.get_review_survey(session, survey_id, for_update=True)
            assert survey is not None
            application = await _application(session, survey.registration_application_id)

            existing = await repo.find_by_key(session, survey_id, key)
            if existing is not None:
                if existing.request_sha256 != fingerprint:
                    raise _err(
                        "idempotency_key_reused",
                        "This Idempotency-Key was used for a different QA decision.",
                    )
                await audit.record(
                    session,
                    principal,
                    action,
                    "REPLAYED",
                    "SURVEY_QA",
                    survey_id,
                    application.id if application else None,
                    {"decision": existing.decision},
                    permission=Capability.SURVEY_QA_REVIEW.value,
                )
                return QaDecisionResult(survey, existing, True)

            _sod(
                principal,
                surveyor_subject=survey.assigned_surveyor_subject,
                applicant_subject=application.applicant_subject if application else None,
            )
            if survey.status != "QA_IN_REVIEW":
                raise _err(
                    "qa_state_invalid",
                    f"Only a survey in QA review can take a QA decision; this one is "
                    f"{survey.status}.",
                    surveyStatus=survey.status,
                )
            if survey.capture_version != expected_version:
                raise _err(
                    "survey_version_conflict",
                    "The survey changed since it was loaded. Reload it first.",
                    currentVersion=survey.capture_version,
                )
            if certify:
                where = await resolve_in_transaction(session, ResourceKind.SURVEY, survey_id)
                if not principal.authz.has(Capability.SURVEY_CERTIFY):
                    raise AuthorizationError("Your role does not permit certification.")
                if where is None or not principal.authz.covers(Capability.SURVEY_CERTIFY, where):
                    raise OutsideJurisdictionError("This record is outside your jurisdiction.")
            if decision == "RETURNED":
                _require_return(principal, await _where(session, survey_id))

            report = await gis_service(settings).validate(
                session, survey.draft_geometry, exclude_parcel_id=await _own_parcel(session, survey)
            )
            evidence = await _evidence(session, survey_id)
            checks = run_checks(report, evidence, survey.horizontal_accuracy_target_m)
            tolerance = survey.horizontal_accuracy_target_m or DEFAULT_MAX_HORIZONTAL_ACCURACY_M
            blocking = [c.code for c in checks if c.blocking and c.status == "FAIL"]
            if decision == "APPROVED" and blocking:
                raise _err(
                    "qa_checks_failed",
                    "The survey fails blocking QA checks and cannot be approved; return it.",
                    422,
                    failedChecks=blocking,
                )

            successor_id: UUID | None = None
            if decision == "RETURNED":
                assert clean_reason is not None
                successor_id = await _guarded(
                    review_repo.insert_successor_survey(
                        session,
                        survey,
                        principal.subject,
                        f"QA RETURNED (revision {survey.revision}): {clean_reason}",
                    )
                )
            await _guarded(
                repo.insert_qa_review(
                    session,
                    survey_id=survey_id,
                    capture_version=survey.capture_version,
                    revision=survey.revision,
                    decision=decision,
                    certified=certify,
                    checks=_checks_document(checks, report, tolerance),
                    reason=clean_reason,
                    reviewer_comment=clean_comment,
                    successor_survey_id=successor_id,
                    reviewed_by_subject=principal.subject,
                    idempotency_key=key,
                    request_sha256=fingerprint,
                )
            )
            target = "QA_APPROVED" if decision == "APPROVED" else "QA_RETURNED"
            if not await _guarded(
                repo.set_survey_status(session, survey_id, "QA_IN_REVIEW", target)
            ):
                raise _err("qa_state_invalid", "The survey is no longer in QA review.")
            await audit.record(
                session,
                principal,
                action,
                "SUCCESS",
                "SURVEY_QA",
                survey_id,
                application.id if application else None,
                {
                    "decision": decision,
                    "certified": certify,
                    "surveyRevision": survey.revision,
                    "surveyCaptureVersion": survey.capture_version,
                    "fromStatus": "QA_IN_REVIEW",
                    "toStatus": target,
                    "warnings": [c.code for c in checks if c.status == "WARN"],
                    "successorSurveyId": str(successor_id) if successor_id else None,
                },
                permission=(
                    Capability.SURVEY_QA_REVIEW.value
                    if decision == "APPROVED"
                    else Capability.SURVEY_QA_RETURN.value
                ),
            )
            stored = await repo.find_qa_review(session, survey_id, survey.capture_version)
            updated = await review_repo.get_review_survey(session, survey_id)
        assert stored is not None and updated is not None
        logger.info(
            "survey_qa_decided", survey_id=str(survey_id), decision=decision, certified=certify
        )
        return QaDecisionResult(updated, stored, False)

    return await _audited(session, principal, action, survey_id, operation)


async def _where(session: AsyncSession, survey_id: UUID) -> Jurisdiction | None:
    return await resolve_in_transaction(session, ResourceKind.SURVEY, survey_id)


# ---------------------------------------------------------------------------
# Legacy QA exception route (ADR-0022 C-4): an ACCEPTED survey failing L-1..L-4
# ---------------------------------------------------------------------------
LEGACY_DECISIONS = ("APPROVED", "NOT_APPROVED")
LEGACY_QA_LABEL = "Accepted under PR1; QA-approved later through the legacy exception route"


@dataclass(frozen=True, slots=True)
class LegacyDecisionResult:
    survey: review_repo.ReviewSurveyRow
    review: repo.LegacyQaReviewRow
    replayed: bool


async def legacy_exceptions(
    session: AsyncSession, principal: Principal, *, page: int, page_size: int
) -> tuple[list[repo.LegacyExceptionRow], int]:
    """ACCEPTED surveys in the caller's QA jurisdiction failing L-1..L-4 (filtered in SQL)."""
    scope = principal.authz.scope_for(Capability.SURVEY_QA_REVIEW)
    async with session.begin():
        return await repo.legacy_exceptions(
            session, scope, limit=page_size, offset=(page - 1) * page_size
        )


async def legacy_decide(
    session: AsyncSession,
    settings: Settings,
    principal: Principal,
    survey_id: UUID,
    *,
    decision: str,
    expected_version: int,
    reason: str | None,
    comment: str | None,
    key: str,
) -> LegacyDecisionResult:
    """Record a separate, append-only QA decision for an ACCEPTED survey that fails one
    or more of L-1..L-4. The survey row, its stored status and its `survey_reviews`
    history are never changed; registration may rely on an APPROVED decision of the
    survey's current capture version only."""
    if decision not in LEGACY_DECISIONS:  # pragma: no cover - router passes a literal
        raise ValueError(decision)
    action = (
        "SURVEY_QA_LEGACY_APPROVED" if decision == "APPROVED" else "SURVEY_QA_LEGACY_NOT_APPROVED"
    )

    async def operation() -> LegacyDecisionResult:
        _require_key(key)
        clean_reason = _clean(reason)
        clean_comment = _clean(comment)
        if decision == "NOT_APPROVED" and clean_reason is None:
            raise _err("reason_required", "A reason is required to refuse legacy QA.", 422)
        fingerprint = _fingerprint(
            {
                "legacyDecision": decision,
                "surveyId": str(survey_id),
                "expectedVersion": expected_version,
                "reason": clean_reason,
                "comment": clean_comment,
            }
        )
        async with session.begin():
            probe = await review_repo.get_review_survey(session, survey_id)
            if probe is None:
                raise _err("survey_not_found", "The survey was not found.", 404)
            await _lock_application(session, probe.registration_application_id)
            survey = await review_repo.get_review_survey(session, survey_id, for_update=True)
            assert survey is not None
            application = await _application(session, survey.registration_application_id)

            existing = await repo.find_legacy_by_key(session, survey_id, key)
            if existing is not None:
                if existing.request_sha256 != fingerprint:
                    raise _err(
                        "idempotency_key_reused",
                        "This Idempotency-Key was used for a different QA decision.",
                    )
                await audit.record(
                    session,
                    principal,
                    action,
                    "REPLAYED",
                    "SURVEY_QA",
                    survey_id,
                    application.id if application else None,
                    {"decision": existing.decision},
                    permission=Capability.SURVEY_QA_REVIEW.value,
                )
                return LegacyDecisionResult(survey, existing, True)

            _sod(
                principal,
                surveyor_subject=survey.assigned_surveyor_subject,
                applicant_subject=application.applicant_subject if application else None,
            )
            if survey.status != "ACCEPTED":
                raise _err(
                    "legacy_qa_not_applicable",
                    "The legacy QA route is only for surveys accepted before the QA gate.",
                    surveyStatus=survey.status,
                )
            basis = await repo.qa_basis(session, survey_id)
            if basis in ("QA_APPROVED", "PR1_PRE_QA"):
                raise _err(
                    "legacy_qa_not_required",
                    "This survey already has a QA basis; no legacy QA review applies.",
                    qaBasis=basis,
                )
            if await repo.find_legacy_review(session, survey_id, survey.capture_version):
                raise _err(
                    "legacy_qa_already_decided",
                    "This capture version already has a legacy QA decision.",
                )
            failed = await repo.failed_legacy_criteria(session, survey_id)
            if not failed:
                raise _err(
                    "legacy_qa_not_required",
                    "This survey passes L-1..L-4; it is not a legacy exception.",
                )
            if survey.capture_version != expected_version:
                raise _err(
                    "survey_version_conflict",
                    "The survey changed since it was loaded. Reload it first.",
                    currentVersion=survey.capture_version,
                )

            report = await gis_service(settings).validate(
                session, survey.draft_geometry, exclude_parcel_id=await _own_parcel(session, survey)
            )
            evidence = await _evidence(session, survey_id)
            checks = run_checks(report, evidence, survey.horizontal_accuracy_target_m)
            tolerance = survey.horizontal_accuracy_target_m or DEFAULT_MAX_HORIZONTAL_ACCURACY_M
            blocking = [c.code for c in checks if c.blocking and c.status == "FAIL"]
            if decision == "APPROVED" and blocking:
                raise _err(
                    "qa_checks_failed",
                    "The survey fails blocking QA checks and cannot be QA-approved.",
                    422,
                    failedChecks=blocking,
                )
            document = _checks_document(checks, report, tolerance)
            document["failedLegacyCriteria"] = failed
            await _guarded(
                repo.insert_legacy_review(
                    session,
                    survey_id=survey_id,
                    capture_version=survey.capture_version,
                    revision=survey.revision,
                    decision=decision,
                    checks=document,
                    reason=clean_reason,
                    reviewer_comment=clean_comment,
                    reviewed_by_subject=principal.subject,
                    idempotency_key=key,
                    request_sha256=fingerprint,
                )
            )
            await audit.record(
                session,
                principal,
                action,
                "SUCCESS",
                "SURVEY_QA",
                survey_id,
                application.id if application else None,
                {
                    "decision": decision,
                    "failedCriteria": failed,
                    "surveyRevision": survey.revision,
                    "surveyCaptureVersion": survey.capture_version,
                    "warnings": [c.code for c in checks if c.status == "WARN"],
                },
                permission=Capability.SURVEY_QA_REVIEW.value,
            )
            stored = await repo.find_legacy_review(session, survey_id, survey.capture_version)
        assert stored is not None
        logger.info("survey_legacy_qa_decided", survey_id=str(survey_id), decision=decision)
        return LegacyDecisionResult(survey, stored, False)

    return await _audited(session, principal, action, survey_id, operation)


def _require_return(principal: Principal, where: Jurisdiction | None) -> None:
    if not principal.authz.has(Capability.SURVEY_QA_RETURN):
        raise AuthorizationError("Your role does not permit returning a survey from QA.")
    if where is None or not principal.authz.covers(Capability.SURVEY_QA_RETURN, where):
        raise OutsideJurisdictionError("This record is outside your jurisdiction.")
