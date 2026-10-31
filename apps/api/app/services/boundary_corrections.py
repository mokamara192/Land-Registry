"""PR2-M3 boundary-correction PROPOSALS (ADR-0022 C-1..C-3; W-07 BOUNDARY, proposal only).

    REQUESTED --(review started)--> UNDER_REVIEW --(rejected, reason)--> REJECTED
    REQUESTED | UNDER_REVIEW --(withdrawn by the requester, reason)--> WITHDRAWN

* Source: the registry-ACCEPTED, QA-APPROVED resurvey of a SURVEY_ACCEPTED resurvey case
  of a REGISTERED parcel. The database guard copies the geometry, computes its hash
  (SHA-256/EWKB-NDR/SRID4326) and pins the authoritative geometry version it would
  replace.
* `correction:request` creates and withdraws; `correction:review` starts review, adds
  notes and rejects. The reviewer is never the requester or the resurvey surveyor
  (service and database). Proposal review is evidence, not maker-checker.
* There is NO approve or apply step in PR2-M3. Applying a correction to a registered
  parcel needs PR2-M4 maker-checker and the PR2-M10 BOUNDARY_VERSIONED ledger event, both
  implemented and verified, and an authorized milestone (ADR-0022 C-2, OI-2). Nothing
  here writes `parcels`, `parcel_geometry_versions` or any registration anchor.

PROTOTYPE, synthetic data. The legal effect of a boundary correction and who may approve
it: LEGAL VALIDATION REQUIRED.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.authz.resolver import ResourceKind
from app.core.config import Settings
from app.core.logging import get_logger
from app.core.security import Principal
from app.gis.validation import report_to_dict
from app.repositories import boundary as repo
from app.repositories import field_evidence as evidence_repo
from app.repositories import resurvey as resurvey_repo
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

PROPOSAL_LABEL = "Proposed — not applied; the registered boundary is unchanged"
PROPOSAL_NOTICE = (
    "PROTOTYPE boundary-correction PROPOSAL on synthetic data. It is not an approved or "
    "applied correction and not a legal decision. Applying a correction needs PR2-M4 "
    "maker-checker and the PR2-M10 BOUNDARY_VERSIONED ledger event; neither exists in "
    "PR2-M3. LEGAL VALIDATION REQUIRED."
)
PROPOSAL_READ_PERMISSIONS = (Capability.CORRECTION_REQUEST, Capability.CORRECTION_REVIEW)


@dataclass(frozen=True, slots=True)
class ProposalDetail:
    proposal: repo.ProposalRow
    events: list[repo.ProposalEventRow]
    evidence: list[evidence_repo.EvidenceItem]


@dataclass(frozen=True, slots=True)
class ProposalResult:
    proposal: repo.ProposalRow
    replayed: bool


def _details(p: repo.ProposalRow, **extra: object) -> dict[str, object]:
    return {
        "proposalRef": p.proposal_ref,
        "parcelRef": p.parcel_ref,
        "caseRef": p.case_ref,
        "proposedGeometrySha256": p.proposed_geometry_sha256,
        **extra,
    }


async def create_proposal(
    session: AsyncSession,
    settings: Settings,
    principal: Principal,
    case_id: UUID,
    *,
    reason: str,
    key: str,
) -> ProposalResult:
    async def operation() -> ProposalResult:
        require_key(key)
        clean_reason = clean(reason, required="A reason")
        assert clean_reason is not None
        sha = fingerprint({"caseId": str(case_id), "reason": clean_reason})
        async with session.begin():
            existing = await repo.find_by_key(session, principal.subject, key)
            if existing is not None:
                if existing.request_sha256 != sha:
                    raise err(
                        "idempotency_key_reused",
                        "This Idempotency-Key was used for a different request.",
                    )
                return ProposalResult(existing, True)
            case = await resurvey_repo.get_case(session, case_id, for_update=True)
            if case is None:
                raise err("not_found", "The resurvey case was not found.", 404)
            where = await where_of(session, ResourceKind.RESURVEY_CASE, case_id)
            require(principal, Capability.CORRECTION_REQUEST, where)
            if case.status != "SURVEY_ACCEPTED" or case.accepted_survey_review_id is None:
                raise err(
                    "case_state_invalid",
                    "A proposal needs a resurvey case whose resurvey was accepted.",
                    caseStatus=case.status,
                )
            if case.parcel_status != "REGISTERED":
                raise err("parcel_not_registered", "The parcel is not REGISTERED.")
            reviews = await resurvey_repo.case_reviews(session, case_id)
            accepted = next((r for r in reviews if r.id == case.accepted_survey_review_id), None)
            assert accepted is not None
            survey = await review_repo.get_review_survey(session, accepted.survey_id)
            assert survey is not None
            if principal.subject == survey.assigned_surveyor_subject:
                raise err(
                    "separation_of_duties",
                    "The resurvey surveyor cannot request the correction.",
                    403,
                )
            qa = await qa_repo.find_qa_review(
                session, accepted.survey_id, accepted.survey_capture_version
            )
            if qa is None or qa.decision != "APPROVED":
                raise err(
                    "survey_qa_required",
                    "The accepted resurvey has no approved QA review of its capture version.",
                )
            open_list, _ = await repo.list_proposals(
                session,
                principal.authz.scope_for(Capability.CORRECTION_REQUEST),
                status=None,
                parcel_id=case.parcel_id,
                case_id=None,
                limit=50,
                offset=0,
            )
            if any(p.status in repo.OPEN_PROPOSAL_STATUSES for p in open_list):
                raise err("proposal_exists", "This parcel already has an open boundary proposal.")
            assert accepted.accepted_geometry is not None
            report = await gis_service(settings).validate(
                session, accepted.accepted_geometry, exclude_parcel_id=case.parcel_id
            )
            if report.failure is not None or report.has_conflicts:
                raise err(
                    "proposal_geometry_invalid",
                    "The accepted resurvey boundary is invalid or overlaps another parcel.",
                    422,
                )
            proposal_id = await guarded(
                repo.insert_proposal(
                    session,
                    parcel_id=case.parcel_id,
                    case_id=case_id,
                    source_survey_id=accepted.survey_id,
                    source_survey_review_id=accepted.id,
                    source_qa_review_id=qa.id,
                    validation_report=report_to_dict(report),
                    reason=clean_reason,
                    subject=principal.subject,
                    key=key,
                    request_sha256=sha,
                )
            )
            proposal = await repo.get_proposal(session, proposal_id)
            assert proposal is not None
            await audit.record(
                session,
                principal,
                "BOUNDARY_PROPOSAL_REQUESTED",
                "SUCCESS",
                "BOUNDARY_CORRECTION",
                proposal_id,
                None,
                _details(proposal, currentGeometrySha256=proposal.current_geometry_sha256),
                permission=Capability.CORRECTION_REQUEST.value,
                district_id=proposal.district_id,
                new_state={"status": proposal.status},
            )
        logger.info("boundary_proposal_requested", proposal_ref=proposal.proposal_ref)
        return ProposalResult(proposal, False)

    return await audited(
        session,
        principal,
        "BOUNDARY_PROPOSAL_REQUESTED",
        "RESURVEY_CASE",
        case_id,
        ResourceKind.RESURVEY_CASE,
        Capability.CORRECTION_REQUEST,
        operation,
    )


async def list_proposals(
    session: AsyncSession,
    principal: Principal,
    *,
    status: str | None,
    page: int,
    page_size: int,
) -> tuple[list[repo.ProposalRow], int]:
    scope = principal.authz.scope_for(*PROPOSAL_READ_PERMISSIONS)
    async with session.begin():
        return await repo.list_proposals(
            session,
            scope,
            status=status,
            parcel_id=None,
            case_id=None,
            limit=page_size,
            offset=(page - 1) * page_size,
        )


async def proposal_detail(session: AsyncSession, proposal_id: UUID) -> ProposalDetail:
    async with session.begin():
        proposal = await repo.get_proposal(session, proposal_id)
        if proposal is None:
            raise err("not_found", "The boundary proposal was not found.", 404)
        return ProposalDetail(
            proposal,
            await repo.proposal_events(session, proposal_id),
            await evidence_repo.list_for_proposal(session, proposal_id),
        )


def allowed_actions(principal: Principal, detail: ProposalDetail) -> list[str]:
    """Presentation hint only. There is never an APPROVE or APPLY action in PR2-M3."""
    p = detail.proposal
    held = set(principal.permissions)
    excluded = principal.subject in (p.requested_by_subject, p.source_surveyor_subject)
    actions: list[str] = []
    if p.status not in repo.OPEN_PROPOSAL_STATUSES:
        return actions
    if Capability.CORRECTION_REVIEW.value in held and not excluded:
        if p.status == "REQUESTED":
            actions.append("START_REVIEW")
        if p.status == "UNDER_REVIEW":
            actions.append("REJECT")
    if Capability.CORRECTION_REVIEW.value in held or Capability.CORRECTION_REQUEST.value in held:
        actions.append("ADD_NOTE")
        actions.append("ADD_EVIDENCE")
    if Capability.CORRECTION_REQUEST.value in held and principal.subject == p.requested_by_subject:
        actions.append("WITHDRAW")
    return actions


async def _transition(
    session: AsyncSession,
    principal: Principal,
    proposal_id: UUID,
    *,
    action: str,
    permission: Capability,
    expected_version: int,
    reason: str | None,
) -> repo.ProposalRow:
    async def operation() -> repo.ProposalRow:
        clean_reason = clean(reason, required="A reason" if action != "START_REVIEW" else None)
        async with session.begin():
            proposal = await repo.get_proposal(session, proposal_id, for_update=True)
            if proposal is None:
                raise err("not_found", "The boundary proposal was not found.", 404)
            where = await where_of(session, ResourceKind.BOUNDARY_CORRECTION, proposal_id)
            require(principal, permission, where)
            if proposal.version != expected_version:
                raise err(
                    "proposal_version_conflict",
                    "The proposal changed since it was loaded. Reload it first.",
                    currentVersion=proposal.version,
                )
            if action in ("START_REVIEW", "REJECT") and principal.subject in (
                proposal.requested_by_subject,
                proposal.source_surveyor_subject,
            ):
                raise err(
                    "separation_of_duties",
                    "The requester or the resurvey surveyor cannot review this proposal.",
                    403,
                )
            if action == "WITHDRAW" and principal.subject != proposal.requested_by_subject:
                raise err(
                    "separation_of_duties", "Only the requester can withdraw a proposal.", 403
                )
            if action == "START_REVIEW":
                ok = await guarded(
                    repo.start_review(session, proposal_id, principal.subject, expected_version)
                )
            elif action == "REJECT":
                assert clean_reason is not None
                ok = await guarded(
                    repo.reject(
                        session, proposal_id, principal.subject, clean_reason, expected_version
                    )
                )
            else:
                assert clean_reason is not None
                ok = await guarded(
                    repo.withdraw(
                        session, proposal_id, principal.subject, clean_reason, expected_version
                    )
                )
            if not ok:
                raise err(
                    "proposal_state_invalid",
                    f"That action is not possible while the proposal is {proposal.status}.",
                    proposalStatus=proposal.status,
                )
            updated = await repo.get_proposal(session, proposal_id)
            assert updated is not None
            await audit.record(
                session,
                principal,
                f"BOUNDARY_PROPOSAL_{action}",
                "SUCCESS",
                "BOUNDARY_CORRECTION",
                proposal_id,
                None,
                _details(updated),
                permission=permission.value,
                district_id=updated.district_id,
                previous_state={"status": proposal.status},
                new_state={"status": updated.status},
            )
        return updated

    return await audited(
        session,
        principal,
        f"BOUNDARY_PROPOSAL_{action}",
        "BOUNDARY_CORRECTION",
        proposal_id,
        ResourceKind.BOUNDARY_CORRECTION,
        permission,
        operation,
    )


async def start_review(
    session: AsyncSession, principal: Principal, proposal_id: UUID, *, expected_version: int
) -> repo.ProposalRow:
    return await _transition(
        session,
        principal,
        proposal_id,
        action="START_REVIEW",
        permission=Capability.CORRECTION_REVIEW,
        expected_version=expected_version,
        reason=None,
    )


async def reject(
    session: AsyncSession,
    principal: Principal,
    proposal_id: UUID,
    *,
    expected_version: int,
    reason: str,
) -> repo.ProposalRow:
    return await _transition(
        session,
        principal,
        proposal_id,
        action="REJECT",
        permission=Capability.CORRECTION_REVIEW,
        expected_version=expected_version,
        reason=reason,
    )


async def withdraw(
    session: AsyncSession,
    principal: Principal,
    proposal_id: UUID,
    *,
    expected_version: int,
    reason: str,
) -> repo.ProposalRow:
    return await _transition(
        session,
        principal,
        proposal_id,
        action="WITHDRAW",
        permission=Capability.CORRECTION_REQUEST,
        expected_version=expected_version,
        reason=reason,
    )


async def add_note(
    session: AsyncSession, principal: Principal, proposal_id: UUID, *, note: str
) -> repo.ProposalRow:
    async def operation() -> repo.ProposalRow:
        clean_note = clean(note, required="A note")
        assert clean_note is not None
        async with session.begin():
            proposal = await repo.get_proposal(session, proposal_id, for_update=True)
            if proposal is None:
                raise err("not_found", "The boundary proposal was not found.", 404)
            where = await where_of(session, ResourceKind.BOUNDARY_CORRECTION, proposal_id)
            if not (
                principal.authz.covers(Capability.CORRECTION_REVIEW, where)
                or principal.authz.covers(Capability.CORRECTION_REQUEST, where)
            ):
                require(principal, Capability.CORRECTION_REVIEW, where)
            if proposal.status not in repo.OPEN_PROPOSAL_STATUSES:
                raise err(
                    "proposal_state_invalid",
                    "Notes can be added only to an open proposal.",
                    proposalStatus=proposal.status,
                )
            await guarded(repo.add_note(session, proposal_id, principal.subject, clean_note))
            await audit.record(
                session,
                principal,
                "BOUNDARY_PROPOSAL_NOTE_ADDED",
                "SUCCESS",
                "BOUNDARY_CORRECTION",
                proposal_id,
                None,
                _details(proposal),
                permission=Capability.CORRECTION_REVIEW.value,
                district_id=proposal.district_id,
            )
        return proposal

    return await audited(
        session,
        principal,
        "BOUNDARY_PROPOSAL_NOTE_ADDED",
        "BOUNDARY_CORRECTION",
        proposal_id,
        ResourceKind.BOUNDARY_CORRECTION,
        Capability.CORRECTION_REVIEW,
        operation,
    )
