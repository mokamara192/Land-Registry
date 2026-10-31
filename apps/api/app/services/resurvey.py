"""PR2-M3 parcel-only resurvey cases (resolves ADR-0022 OI-9).

A registered parcel may need resurvey without an application. A resurvey case is a
first-class record linked to the parcel (and so to its jurisdiction):

    OPEN --(survey assigned, captured, QA-approved, registry-accepted)--> SURVEY_ACCEPTED
    OPEN | SURVEY_ACCEPTED --(closed with a reason)--> CLOSED

* Creating or assigning: `survey:assign` covering the parcel. The named surveyor must hold
  an active surveyor membership covering it.
* Field capture and technical QA are the PR1-M5 and PR2-M3 QA workflows, unchanged.
* Registry review of a case survey: `survey:review` covering the parcel, never by the
  assigned surveyor. The decision is a `survey_reviews` row whose parent is the CASE
  (no application is fabricated). ACCEPTED requires an APPROVED QA review of the current
  capture version.
* An accepted resurvey can be the source of a boundary-correction PROPOSAL. Nothing in
  this module changes the parcel, its geometry, status, geometry history or anchor.

PROTOTYPE, synthetic data. Who may order or accept a resurvey: LEGAL VALIDATION REQUIRED.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.authz.context import ScopeSet
from app.authz.resolver import ResourceKind
from app.core.config import Settings
from app.core.logging import get_logger
from app.core.security import Principal
from app.gis.validation import ValidationReport, report_to_dict
from app.repositories import boundary as boundary_repo
from app.repositories import field_evidence as evidence_repo
from app.repositories import identity as identity_repo
from app.repositories import land_rights as land_repo
from app.repositories import resurvey as repo
from app.repositories import review as review_repo
from app.repositories import survey_qa as qa_repo
from app.services import audit
from app.services.authorization import Capability
from app.services.cadastre import gis_service
from app.services.m3_common import (
    audited,
    clean,
    err,
    fingerprint,
    guarded,
    require,
    require_key,
    where_of,
)

logger = get_logger(__name__)

RESURVEY_NOTICE = (
    "PROTOTYPE resurvey case on synthetic data. A resurvey records evidence only: it never "
    "changes the registered parcel, its boundary, status or ledger anchor. Who may order "
    "or accept a resurvey: LEGAL VALIDATION REQUIRED."
)
#: Who may read a case.
CASE_READ_PERMISSIONS = (
    Capability.SURVEY_ASSIGN,
    Capability.SURVEY_REVIEW,
    Capability.CORRECTION_REQUEST,
    Capability.CORRECTION_REVIEW,
)
CAPTURE_METHODS = ("GNSS_HANDHELD", "GNSS_RTK", "TOTAL_STATION", "DIGITISED")
#: The proposals of an already-authorized case lie on the same parcel, so they are read
#: without a further geographic filter.
_NATIONAL = ScopeSet(national=True)
CASE_DECISIONS = {
    "ACCEPTED": "RESURVEY_SURVEY_ACCEPTED",
    "REJECTED": "RESURVEY_SURVEY_REJECTED",
    "CORRECTION_REQUESTED": "RESURVEY_SURVEY_CORRECTION_REQUESTED",
}


@dataclass(frozen=True, slots=True)
class CaseSurvey:
    survey: review_repo.ReviewSurveyRow
    review: review_repo.SurveyReviewRow | None
    qa_basis: str | None


@dataclass(frozen=True, slots=True)
class CaseDetail:
    case: repo.CaseRow
    surveys: list[CaseSurvey]
    events: list[repo.CaseEventRow]
    evidence: list[evidence_repo.EvidenceItem]
    proposals: list[boundary_repo.ProposalRow]
    validation: ValidationReport | None


@dataclass(frozen=True, slots=True)
class CaseResult:
    case: repo.CaseRow
    replayed: bool


def _audit_details(case: repo.CaseRow, **extra: Any) -> dict[str, Any]:
    return {"caseRef": case.case_ref, "parcelRef": case.parcel_ref, **extra}


# ---------------------------------------------------------------------------
# Create / list / read
# ---------------------------------------------------------------------------
async def create_case(
    session: AsyncSession, principal: Principal, *, parcel_ref: str, reason: str, key: str
) -> CaseResult:
    async def operation() -> CaseResult:
        require_key(key)
        clean_reason = clean(reason, required="A reason")
        assert clean_reason is not None
        sha = fingerprint({"parcelRef": parcel_ref, "reason": clean_reason})
        async with session.begin():
            existing = await repo.find_case_by_key(session, principal.subject, key)
            if existing is not None:
                if existing.request_sha256 != sha:
                    raise err(
                        "idempotency_key_reused",
                        "This Idempotency-Key was used for a different request.",
                    )
                return CaseResult(existing, True)
            parcel = await land_repo.find_parcel_in_scope(
                session, parcel_ref, principal.authz.scope_for(Capability.SURVEY_ASSIGN)
            )
            if parcel is None:
                raise err("parcel_not_found", "No such parcel in your jurisdiction.", 404)
            await land_repo.get_parcel(session, parcel.id, for_update=True)
            if parcel.status != "REGISTERED":
                raise err(
                    "parcel_not_registered",
                    "A resurvey case is opened only for a REGISTERED parcel.",
                    parcelStatus=parcel.status,
                )
            if await repo.find_open_case_for_parcel(session, parcel.id):
                raise err("resurvey_case_exists", "This parcel already has an open resurvey case.")
            case_id = await guarded(
                repo.insert_case(
                    session,
                    parcel_id=parcel.id,
                    reason=clean_reason,
                    subject=principal.subject,
                    key=key,
                    request_sha256=sha,
                )
            )
            case = await repo.get_case(session, case_id)
            assert case is not None
            await audit.record(
                session,
                principal,
                "RESURVEY_CASE_CREATED",
                "SUCCESS",
                "RESURVEY_CASE",
                case_id,
                None,
                _audit_details(case),
                permission=Capability.SURVEY_ASSIGN.value,
                district_id=case.district_id,
                new_state={"status": case.status},
            )
        logger.info("resurvey_case_created", case_ref=case.case_ref)
        return CaseResult(case, False)

    return await audited(
        session,
        principal,
        "RESURVEY_CASE_CREATED",
        "RESURVEY_CASE",
        None,
        None,
        Capability.SURVEY_ASSIGN,
        operation,
    )


async def list_cases(
    session: AsyncSession,
    principal: Principal,
    *,
    status: str | None,
    page: int,
    page_size: int,
) -> tuple[list[repo.CaseRow], int]:
    scope = principal.authz.scope_for(*CASE_READ_PERMISSIONS)
    async with session.begin():
        return await repo.list_cases(
            session,
            scope,
            status=status,
            parcel_id=None,
            limit=page_size,
            offset=(page - 1) * page_size,
        )


async def _case_detail(session: AsyncSession, settings: Settings, case: repo.CaseRow) -> CaseDetail:
    surveys: list[CaseSurvey] = []
    for survey_id in await repo.case_survey_ids(session, case.id):
        survey = await review_repo.get_review_survey(session, survey_id)
        assert survey is not None
        surveys.append(
            CaseSurvey(
                survey,
                await review_repo.find_survey_review(session, survey_id),
                await qa_repo.qa_basis(session, survey_id),
            )
        )
    current = surveys[-1].survey if surveys else None
    validation = None
    if current is not None and current.draft_geometry is not None:
        validation = await gis_service(settings).validate(
            session, current.draft_geometry, exclude_parcel_id=case.parcel_id
        )
    proposals, _ = await boundary_repo.list_proposals(
        session,
        _NATIONAL,
        status=None,
        parcel_id=None,
        case_id=case.id,
        limit=50,
        offset=0,
    )
    return CaseDetail(
        case=case,
        surveys=surveys,
        events=await repo.case_events(session, case.id),
        evidence=await evidence_repo.list_for_case(session, case.id),
        proposals=proposals,
        validation=validation,
    )


async def case_detail(
    session: AsyncSession, settings: Settings, principal: Principal, case_id: UUID
) -> CaseDetail:
    async with session.begin():
        case = await repo.get_case(session, case_id)
        if case is None:
            raise err("not_found", "The resurvey case was not found.", 404)
        return await _case_detail(session, settings, case)


def allowed_actions(principal: Principal, detail: CaseDetail) -> list[str]:
    """Presentation hint only; every action re-checks permission, scope, state and SoD."""
    c = detail.case
    held = set(principal.permissions)
    actions: list[str] = []
    current = detail.surveys[-1].survey if detail.surveys else None
    open_proposal = any(p.status in boundary_repo.OPEN_PROPOSAL_STATUSES for p in detail.proposals)
    if c.status == "OPEN" and c.open_surveys == 0 and Capability.SURVEY_ASSIGN.value in held:
        actions.append("ASSIGN_SURVEY")
    if (
        current is not None
        and c.status == "OPEN"
        and Capability.SURVEY_REVIEW.value in held
        and principal.subject != current.assigned_surveyor_subject
    ):
        if (
            current.status == "QA_APPROVED"
            and detail.surveys[-1].qa_basis == "QA_APPROVED"
            and detail.validation is not None
            and detail.validation.geometry_valid
            and not detail.validation.has_conflicts
        ):
            actions.append("ACCEPT_SURVEY")
        if current.status in ("SUBMITTED_FOR_REVIEW", "QA_APPROVED"):
            actions.extend(["REQUEST_CORRECTION", "REJECT_SURVEY"])
    if (
        c.status == "SURVEY_ACCEPTED"
        and not open_proposal
        and Capability.CORRECTION_REQUEST.value in held
    ):
        actions.append("CREATE_PROPOSAL")
    if c.status != "CLOSED" and (
        Capability.SURVEY_ASSIGN.value in held or Capability.CORRECTION_REQUEST.value in held
    ):
        actions.append("ADD_EVIDENCE")
    if (
        c.status != "CLOSED"
        and c.open_surveys == 0
        and not open_proposal
        and Capability.SURVEY_ASSIGN.value in held
    ):
        actions.append("CLOSE_CASE")
    return actions


# ---------------------------------------------------------------------------
# Assign a survey
# ---------------------------------------------------------------------------
async def assign_survey(
    session: AsyncSession,
    principal: Principal,
    case_id: UUID,
    *,
    surveyor_subject: str,
    capture_method: str,
    accuracy_target_m: Decimal | None,
    instructions: str | None,
    expected_version: int,
) -> repo.CaseRow:
    async def operation() -> repo.CaseRow:
        clean_instructions = clean(instructions)
        if capture_method not in CAPTURE_METHODS:  # pragma: no cover - schema literal
            raise err("validation_error", "Unsupported capture method.", 422)
        async with session.begin():
            case = await repo.get_case(session, case_id, for_update=True)
            if case is None:
                raise err("not_found", "The resurvey case was not found.", 404)
            where = await where_of(session, ResourceKind.RESURVEY_CASE, case_id)
            require(principal, Capability.SURVEY_ASSIGN, where)
            if case.status != "OPEN":
                raise err(
                    "case_state_invalid",
                    "Surveys are assigned only to an OPEN resurvey case.",
                    caseStatus=case.status,
                )
            if case.version != expected_version:
                raise err(
                    "case_version_conflict",
                    "The case changed since it was loaded. Reload it first.",
                    currentVersion=case.version,
                )
            if case.open_surveys > 0:
                raise err("survey_already_assigned", "This case already has an open survey.")
            if not await identity_repo.surveyor_covers(session, surveyor_subject, where):
                raise err(
                    "surveyor_not_eligible",
                    "The surveyor holds no active surveyor membership covering this parcel.",
                    422,
                )
            survey_id = await guarded(
                repo.insert_case_survey(
                    session,
                    case=case,
                    surveyor=surveyor_subject,
                    assigned_by=principal.subject,
                    capture_method=capture_method,
                    accuracy_target=accuracy_target_m,
                    instructions=clean_instructions,
                )
            )
            if not await repo.bump_case_version(session, case_id, expected_version):
                raise err("case_version_conflict", "The case changed. Reload it first.")
            await audit.record(
                session,
                principal,
                "RESURVEY_SURVEY_ASSIGNED",
                "SUCCESS",
                "RESURVEY_CASE",
                case_id,
                None,
                _audit_details(case, surveyId=str(survey_id), captureMethod=capture_method),
                permission=Capability.SURVEY_ASSIGN.value,
                district_id=case.district_id,
            )
            updated = await repo.get_case(session, case_id)
        assert updated is not None
        return updated

    return await audited(
        session,
        principal,
        "RESURVEY_SURVEY_ASSIGNED",
        "RESURVEY_CASE",
        case_id,
        ResourceKind.RESURVEY_CASE,
        Capability.SURVEY_ASSIGN,
        operation,
    )


# ---------------------------------------------------------------------------
# Registry review of a case survey (the parent of the review is the CASE)
# ---------------------------------------------------------------------------
async def decide_survey(
    session: AsyncSession,
    settings: Settings,
    principal: Principal,
    case_id: UUID,
    survey_id: UUID,
    *,
    decision: str,
    expected_case_version: int,
    expected_survey_version: int,
    reason: str | None,
    internal_note: str | None,
    key: str,
) -> tuple[repo.CaseRow, review_repo.SurveyReviewRow, bool]:
    if decision not in CASE_DECISIONS:  # pragma: no cover - router passes a literal
        raise ValueError(decision)
    action = CASE_DECISIONS[decision]

    async def operation() -> tuple[repo.CaseRow, review_repo.SurveyReviewRow, bool]:
        require_key(key)
        clean_reason = clean(reason, required="A reason" if decision != "ACCEPTED" else None)
        clean_note = clean(internal_note)
        sha = fingerprint(
            {
                "decision": decision,
                "caseId": str(case_id),
                "surveyId": str(survey_id),
                "expectedCaseVersion": expected_case_version,
                "expectedSurveyVersion": expected_survey_version,
                "reason": clean_reason,
                "internalNote": clean_note,
            }
        )
        async with session.begin():
            # Lock order: case, then survey.
            case = await repo.get_case(session, case_id, for_update=True)
            if case is None:
                raise err("not_found", "The resurvey case was not found.", 404)
            where = await where_of(session, ResourceKind.RESURVEY_CASE, case_id)
            require(principal, Capability.SURVEY_REVIEW, where)
            if await repo.case_of_survey(session, survey_id) != case_id:
                raise err("not_found", "The survey is not part of this resurvey case.", 404)
            survey = await review_repo.get_review_survey(session, survey_id, for_update=True)
            assert survey is not None
            existing = await review_repo.find_survey_review(session, survey_id)
            if existing is not None:
                if existing.idempotency_key == key:
                    if existing.request_sha256 != sha:
                        raise err(
                            "idempotency_key_reused",
                            "This Idempotency-Key was used for a different decision.",
                        )
                    return case, existing, True
                raise err(
                    "survey_already_decided",
                    "This survey revision already has a review decision.",
                    decision=existing.decision,
                )
            if principal.subject == survey.assigned_surveyor_subject:
                raise err(
                    "officer_forbidden",
                    "You cannot review a survey you captured.",
                    403,
                    rule="surveyor_cannot_decide",
                )
            if case.status != "OPEN":
                raise err(
                    "case_state_invalid",
                    "Only an OPEN resurvey case takes survey decisions.",
                    caseStatus=case.status,
                )
            if case.version != expected_case_version:
                raise err(
                    "case_version_conflict",
                    "The case changed since it was loaded. Reload it first.",
                    currentVersion=case.version,
                )
            if survey.status not in ("SUBMITTED_FOR_REVIEW", "QA_APPROVED"):
                raise err(
                    "review_state_invalid",
                    f"Only a submitted survey can be reviewed; this one is {survey.status}.",
                    surveyStatus=survey.status,
                )
            if decision == "ACCEPTED" and (
                survey.status != "QA_APPROVED"
                or await qa_repo.qa_basis(session, survey_id) != "QA_APPROVED"
            ):
                raise err(
                    "survey_qa_required",
                    "A resurvey can be accepted only after an approved technical QA review.",
                    surveyStatus=survey.status,
                )
            if survey.capture_version != expected_survey_version:
                raise err(
                    "survey_version_conflict",
                    "The survey changed since it was loaded. Reload it before deciding.",
                    currentVersion=survey.capture_version,
                )
            report = await gis_service(settings).validate(
                session, survey.draft_geometry, exclude_parcel_id=case.parcel_id
            )
            if decision == "ACCEPTED":
                if report.failure is not None:
                    raise err(
                        "survey_geometry_invalid",
                        "The resurvey boundary is not a valid parcel geometry.",
                        422,
                        step=report.failure.step,
                    )
                if report.has_conflicts:
                    raise err(
                        "parcel_conflict",
                        "The resurvey boundary intersects another active parcel.",
                        conflicts=[
                            {"parcelRef": r.parcel_ref, "relationship": r.relationship.value}
                            for r in report.relations
                            if r.relationship.is_conflict
                        ],
                    )
            successor_id: UUID | None = None
            if decision == "CORRECTION_REQUESTED":
                assert clean_reason is not None
                successor_id = await guarded(
                    review_repo.insert_successor_survey(
                        session,
                        survey,
                        principal.subject,
                        f"CORRECTION REQUESTED (revision {survey.revision}): {clean_reason}",
                    )
                )
            m = report.measurement
            review_id = await guarded(
                repo.insert_case_survey_review(
                    session,
                    survey_id=survey_id,
                    case_id=case_id,
                    decision=decision,
                    area_sqm=m.area_sqm if m else None,
                    perimeter_m=m.perimeter_m if m else None,
                    measurement_srid=m.measurement_srid if m else None,
                    validation_report=report_to_dict(report),
                    reason=clean_reason,
                    internal_note=clean_note,
                    successor_survey_id=successor_id,
                    decided_by_subject=principal.subject,
                    idempotency_key=key,
                    request_sha256=sha,
                )
            )
            if not await guarded(review_repo.set_survey_decision(session, survey_id, decision)):
                raise err("review_state_invalid", "The survey is no longer open for review.")
            if decision == "ACCEPTED":
                moved = await guarded(
                    repo.mark_survey_accepted(session, case_id, review_id, expected_case_version)
                )
            else:
                moved = await repo.bump_case_version(session, case_id, expected_case_version)
            if not moved:
                raise err("case_version_conflict", "The case changed. Reload it first.")
            await audit.record(
                session,
                principal,
                action,
                "SUCCESS",
                "RESURVEY_CASE",
                case_id,
                None,
                _audit_details(
                    case,
                    surveyId=str(survey_id),
                    decision=decision,
                    surveyRevision=survey.revision,
                    surveyCaptureVersion=survey.capture_version,
                    successorSurveyId=str(successor_id) if successor_id else None,
                ),
                permission=Capability.SURVEY_REVIEW.value,
                district_id=case.district_id,
            )
            stored = await review_repo.find_survey_review(session, survey_id)
            updated = await repo.get_case(session, case_id)
        assert stored is not None and updated is not None
        return updated, stored, False

    return await audited(
        session,
        principal,
        action,
        "RESURVEY_CASE",
        case_id,
        ResourceKind.RESURVEY_CASE,
        Capability.SURVEY_REVIEW,
        operation,
    )


# ---------------------------------------------------------------------------
# Close
# ---------------------------------------------------------------------------
async def close_case(
    session: AsyncSession,
    principal: Principal,
    case_id: UUID,
    *,
    reason: str,
    expected_version: int,
) -> repo.CaseRow:
    async def operation() -> repo.CaseRow:
        clean_reason = clean(reason, required="A reason")
        assert clean_reason is not None
        async with session.begin():
            case = await repo.get_case(session, case_id, for_update=True)
            if case is None:
                raise err("not_found", "The resurvey case was not found.", 404)
            where = await where_of(session, ResourceKind.RESURVEY_CASE, case_id)
            require(principal, Capability.SURVEY_ASSIGN, where)
            if case.status == "CLOSED":
                raise err("case_state_invalid", "The resurvey case is already closed.")
            if case.version != expected_version:
                raise err(
                    "case_version_conflict",
                    "The case changed since it was loaded. Reload it first.",
                    currentVersion=case.version,
                )
            if case.open_surveys > 0:
                raise err("case_has_open_survey", "Finish or decide the open survey first.")
            if not await guarded(
                repo.close_case(session, case_id, principal.subject, clean_reason, expected_version)
            ):
                raise err("case_version_conflict", "The case changed. Reload it first.")
            await audit.record(
                session,
                principal,
                "RESURVEY_CASE_CLOSED",
                "SUCCESS",
                "RESURVEY_CASE",
                case_id,
                None,
                _audit_details(case),
                permission=Capability.SURVEY_ASSIGN.value,
                district_id=case.district_id,
                previous_state={"status": case.status},
                new_state={"status": "CLOSED"},
            )
            updated = await repo.get_case(session, case_id)
        assert updated is not None
        return updated

    return await audited(
        session,
        principal,
        "RESURVEY_CASE_CLOSED",
        "RESURVEY_CASE",
        case_id,
        ResourceKind.RESURVEY_CASE,
        Capability.SURVEY_ASSIGN,
        operation,
    )
