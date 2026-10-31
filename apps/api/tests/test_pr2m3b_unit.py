"""PR2-M3 increment 2: pure unit tests (no database, no Keycloak).

Pins the boundary-correction and GIS-export capability catalogue (no approve or apply
capability exists), the presentation hints of resurvey cases, boundary proposals and the
legacy QA route, the field-evidence staleness rules and input validation, and the
"proposed, not applied" / "not enforced" labels. The database half is
`tests/db/test_pr2m3_resurvey.py`.
"""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from app.core.config import get_settings
from app.db.identity_fixtures import GIS_EXPORT_GRANTS, STAFF
from app.repositories import field_evidence as evidence_repo
from app.services import boundary_corrections, field_evidence, gis_workspace, resurvey, survey_qa
from app.services.authorization import (
    ROLE_BASELINE,
    ROLE_CEILING,
    ROLE_GRANTABLE,
    ROLES,
    Capability,
)
from app.services.m3_common import M3Error, clean, fingerprint, require_key

C = Capability


def who(subject: str, *permissions: Capability) -> Any:
    """A duck-typed principal: allowed_actions reads only `subject` and `permissions`."""
    return SimpleNamespace(subject=subject, permissions=frozenset(p.value for p in permissions))


# ---------------------------------------------------------------------------
# Capability catalogue
# ---------------------------------------------------------------------------
class TestCatalogue:
    def test_no_capability_approves_or_applies_a_boundary_correction(self) -> None:
        values = {c.value for c in Capability}
        assert "correction:approve" not in values
        assert "parcel:boundary_correct" not in values
        assert not any(v.startswith("correction:") and "apply" in v for v in values)

    def test_correction_baselines(self) -> None:
        assert C.CORRECTION_REQUEST in ROLE_BASELINE["land_officer"]
        assert C.CORRECTION_REVIEW in ROLE_BASELINE["land_officer"]
        assert C.CORRECTION_REQUEST in ROLE_BASELINE["district_admin"]
        assert C.CORRECTION_REVIEW not in ROLE_CEILING["district_admin"]
        for role in ("citizen", "surveyor", "legal_finance_compliance", "national_admin"):
            assert C.CORRECTION_REQUEST not in ROLE_CEILING[role], role
            assert C.CORRECTION_REVIEW not in ROLE_CEILING[role], role

    def test_gis_export_is_grant_only(self) -> None:
        for role in ROLES:
            assert C.GIS_EXPORT not in ROLE_BASELINE[role], role
        assert {r for r in ROLES if C.GIS_EXPORT in ROLE_GRANTABLE[r]} == {
            "land_officer",
            "district_admin",
        }

    def test_only_registrar_wau_holds_the_export_grant_in_fixtures(self) -> None:
        holders = {
            spec.username
            for spec in STAFF
            for a in spec.assignments
            if set(GIS_EXPORT_GRANTS) <= set(a.grants)
        }
        assert holders == {"registrar.wau"}


# ---------------------------------------------------------------------------
# Boundary-correction proposal hints
# ---------------------------------------------------------------------------
def proposal_detail(status: str) -> Any:
    proposal = SimpleNamespace(
        status=status, requested_by_subject="requester", source_surveyor_subject="surveyor"
    )
    return SimpleNamespace(proposal=proposal)


class TestProposalActions:
    def test_reviewer_actions_by_state(self) -> None:
        reviewer = who("reviewer", C.CORRECTION_REVIEW)
        assert boundary_corrections.allowed_actions(reviewer, proposal_detail("REQUESTED")) == [
            "START_REVIEW",
            "ADD_NOTE",
            "ADD_EVIDENCE",
        ]
        assert boundary_corrections.allowed_actions(reviewer, proposal_detail("UNDER_REVIEW")) == [
            "REJECT",
            "ADD_NOTE",
            "ADD_EVIDENCE",
        ]
        for final in ("REJECTED", "WITHDRAWN"):
            assert boundary_corrections.allowed_actions(reviewer, proposal_detail(final)) == []

    def test_requester_and_surveyor_never_review(self) -> None:
        requester = who("requester", C.CORRECTION_REQUEST, C.CORRECTION_REVIEW)
        actions = boundary_corrections.allowed_actions(requester, proposal_detail("REQUESTED"))
        assert "START_REVIEW" not in actions and "WITHDRAW" in actions
        surveyor = who("surveyor", C.CORRECTION_REVIEW)
        actions = boundary_corrections.allowed_actions(surveyor, proposal_detail("UNDER_REVIEW"))
        assert "REJECT" not in actions

    @pytest.mark.parametrize("status", ["REQUESTED", "UNDER_REVIEW", "REJECTED", "WITHDRAWN"])
    def test_no_approve_or_apply_hint_ever(self, status: str) -> None:
        everyone = who("x", C.CORRECTION_REQUEST, C.CORRECTION_REVIEW)
        actions = boundary_corrections.allowed_actions(everyone, proposal_detail(status))
        assert not any("APPROVE" in a or "APPLY" in a for a in actions)

    def test_labels(self) -> None:
        assert "not applied" in boundary_corrections.PROPOSAL_LABEL
        assert "registered boundary is unchanged" in boundary_corrections.PROPOSAL_LABEL
        assert "LEGAL VALIDATION REQUIRED" in boundary_corrections.PROPOSAL_NOTICE
        assert "not enforced" in gis_workspace.RESTRICTED_LABEL
        assert "PR2-M5" in gis_workspace.DISPUTED_LABEL


# ---------------------------------------------------------------------------
# Resurvey case hints
# ---------------------------------------------------------------------------
def case_detail(
    status: str,
    *,
    survey_status: str | None = None,
    qa_basis: str | None = None,
    open_surveys: int = 0,
    proposals: tuple[str, ...] = (),
    conflicts: bool = False,
) -> Any:
    surveys = []
    if survey_status is not None:
        surveys.append(
            SimpleNamespace(
                survey=SimpleNamespace(status=survey_status, assigned_surveyor_subject="surveyor"),
                qa_basis=qa_basis,
            )
        )
    return SimpleNamespace(
        case=SimpleNamespace(status=status, open_surveys=open_surveys),
        surveys=surveys,
        proposals=[SimpleNamespace(status=s) for s in proposals],
        validation=SimpleNamespace(geometry_valid=True, has_conflicts=conflicts),
    )


class TestCaseActions:
    def test_officer_actions_by_state(self) -> None:
        officer = who("officer", C.SURVEY_ASSIGN, C.SURVEY_REVIEW, C.CORRECTION_REQUEST)
        assert resurvey.allowed_actions(officer, case_detail("OPEN")) == [
            "ASSIGN_SURVEY",
            "ADD_EVIDENCE",
            "CLOSE_CASE",
        ]
        qa_ok = case_detail(
            "OPEN", survey_status="QA_APPROVED", qa_basis="QA_APPROVED", open_surveys=1
        )
        assert resurvey.allowed_actions(officer, qa_ok) == [
            "ACCEPT_SURVEY",
            "REQUEST_CORRECTION",
            "REJECT_SURVEY",
            "ADD_EVIDENCE",
        ]
        accepted = case_detail("SURVEY_ACCEPTED", survey_status="ACCEPTED", qa_basis="QA_APPROVED")
        assert resurvey.allowed_actions(officer, accepted) == [
            "CREATE_PROPOSAL",
            "ADD_EVIDENCE",
            "CLOSE_CASE",
        ]
        assert resurvey.allowed_actions(officer, case_detail("CLOSED")) == []

    def test_accept_needs_qa_approval_and_no_conflict(self) -> None:
        officer = who("officer", C.SURVEY_REVIEW)
        submitted = case_detail("OPEN", survey_status="SUBMITTED_FOR_REVIEW", open_surveys=1)
        assert "ACCEPT_SURVEY" not in resurvey.allowed_actions(officer, submitted)
        conflict = case_detail(
            "OPEN",
            survey_status="QA_APPROVED",
            qa_basis="QA_APPROVED",
            open_surveys=1,
            conflicts=True,
        )
        assert "ACCEPT_SURVEY" not in resurvey.allowed_actions(officer, conflict)

    def test_assigned_surveyor_never_decides_and_open_proposal_blocks_close(self) -> None:
        surveyor = who("surveyor", C.SURVEY_REVIEW, C.SURVEY_ASSIGN)
        qa_ok = case_detail(
            "OPEN", survey_status="QA_APPROVED", qa_basis="QA_APPROVED", open_surveys=1
        )
        actions = resurvey.allowed_actions(surveyor, qa_ok)
        assert not {"ACCEPT_SURVEY", "REJECT_SURVEY", "REQUEST_CORRECTION"} & set(actions)
        officer = who("officer", C.SURVEY_ASSIGN, C.CORRECTION_REQUEST)
        with_open = case_detail(
            "SURVEY_ACCEPTED", survey_status="ACCEPTED", proposals=("REQUESTED",)
        )
        actions = resurvey.allowed_actions(officer, with_open)
        assert "CLOSE_CASE" not in actions and "CREATE_PROPOSAL" not in actions


# ---------------------------------------------------------------------------
# Legacy QA hints (C-4)
# ---------------------------------------------------------------------------
def qa_detail(
    *, failed: tuple[str, ...], qa_basis: str | None = None, reviewed_versions: tuple[int, ...] = ()
) -> survey_qa.QaDetail:
    survey = SimpleNamespace(
        status="ACCEPTED", assigned_surveyor_subject="capturer", capture_version=3
    )
    return survey_qa.QaDetail(
        survey=survey,  # type: ignore[arg-type]
        application_reference="APP-1",
        applicant_subject="citizen-1",
        application_status="REGISTERED",
        validation=None,  # type: ignore[arg-type]
        checks=[survey_qa.QaCheck("OVERLAP", "PASS", "x", False)],
        tolerance_m=Decimal("5.00"),
        evidence=survey_qa.EvidenceSummary(4, 0, Decimal("3.0"), 1),
        reviews=[],
        qa_basis=qa_basis,
        failed_criteria=failed,
        legacy_reviews=tuple(
            SimpleNamespace(survey_capture_version=v)  # type: ignore[misc]
            for v in reviewed_versions
        ),
    )


class TestLegacyActions:
    def test_failing_acceptance_offers_both_legacy_decisions(self) -> None:
        qa = who("qa-1", C.SURVEY_QA_REVIEW)
        assert survey_qa.allowed_actions(qa, qa_detail(failed=("L-4",))) == [
            "LEGACY_APPROVE",
            "LEGACY_NOT_APPROVE",
        ]

    def test_no_legacy_hint_when_not_needed_or_already_decided(self) -> None:
        qa = who("qa-1", C.SURVEY_QA_REVIEW)
        assert survey_qa.allowed_actions(qa, qa_detail(failed=())) == []
        assert (
            survey_qa.allowed_actions(qa, qa_detail(failed=("L-4",), qa_basis="PR1_PRE_QA")) == []
        )
        assert (
            survey_qa.allowed_actions(qa, qa_detail(failed=("L-4",), reviewed_versions=(3,))) == []
        )
        own = who("capturer", C.SURVEY_QA_REVIEW)
        assert survey_qa.allowed_actions(own, qa_detail(failed=("L-4",))) == []
        no_grant = who("qa-2", C.SURVEY_QA_RETURN)
        assert survey_qa.allowed_actions(no_grant, qa_detail(failed=("L-4",))) == []


# ---------------------------------------------------------------------------
# Field evidence
# ---------------------------------------------------------------------------
def evidence_row(**overrides: Any) -> Any:
    base: dict[str, Any] = {
        "id": uuid4(),
        "survey_id": None,
        "resurvey_case_id": None,
        "boundary_correction_id": None,
        "survey_revision": None,
        "survey_capture_version": None,
        "kind": "BOUNDARY_MARKER",
        "description": "Synthetic marker.",
        "party_role": None,
        "acknowledgement": None,
        "location": None,
        "object_key": None,
        "content_type": None,
        "size_bytes": None,
        "sha256": None,
        "status": "ACTIVE",
        "superseded_by_subject": None,
        "superseded_at": None,
        "supersede_reason": None,
        "recorded_by_subject": "s",
        "recorded_at": None,
        "idempotency_key": "k",
        "request_sha256": "0" * 64,
        "revision_superseded": False,
    }
    return SimpleNamespace(**{**base, **overrides})


class TestEvidence:
    def test_stale_reasons(self) -> None:
        current, earlier = uuid4(), uuid4()
        item = evidence_repo._item(evidence_row(survey_id=current), viewed_survey=current)
        assert item.parent_kind == "SURVEY" and item.stale_reason is None
        older = evidence_repo._item(evidence_row(survey_id=earlier), viewed_survey=current)
        assert older.stale_reason == "EARLIER_REVISION"
        replaced = evidence_repo._item(
            evidence_row(survey_id=current, status="SUPERSEDED"), viewed_survey=current
        )
        assert replaced.stale_reason == "SUPERSEDED"
        revised = evidence_repo._item(evidence_row(survey_id=current, revision_superseded=True))
        assert revised.stale_reason == "REVISION_SUPERSEDED"
        case_item = evidence_repo._item(evidence_row(resurvey_case_id=uuid4()))
        assert case_item.parent_kind == "RESURVEY_CASE" and not case_item.has_file

    @pytest.mark.parametrize(
        ("lon", "lat", "code"),
        [
            (-13.2, None, "location_invalid"),
            (-200.0, 8.4, "location_invalid"),
            (10.0, 8.4, "location_outside_measurement_zone"),
        ],
    )
    def test_location_validation(self, lon: float | None, lat: float | None, code: str) -> None:
        data = field_evidence.EvidenceInput("BOUNDARY_MARKER", "Marker.", None, None, lon, lat)
        with pytest.raises(M3Error) as caught:
            field_evidence._validate_input(get_settings(), data)
        assert caught.value.code == code

    def test_valid_input_is_trimmed(self) -> None:
        data = field_evidence.EvidenceInput(
            "NEIGHBOUR_ACKNOWLEDGEMENT",
            "  Marker found.  ",
            " neighbour, north ",
            "ACKNOWLEDGED",
            -13.2,
            8.42,
        )
        out = field_evidence._validate_input(get_settings(), data)
        assert out.description == "Marker found." and out.party_role == "neighbour, north"
        too_long = field_evidence.EvidenceInput("OTHER", "x", "r" * 121, None, None, None)
        with pytest.raises(M3Error):
            field_evidence._validate_input(get_settings(), too_long)
        bad_ack = field_evidence.EvidenceInput("OTHER", "x", None, "MAYBE", None, None)
        with pytest.raises(M3Error):
            field_evidence._validate_input(get_settings(), bad_ack)


class TestCommon:
    def test_clean_and_keys(self) -> None:
        assert clean("  a  ") == "a" and clean("   ") is None and clean(None) is None
        with pytest.raises(M3Error):
            clean("  ", required="A reason")
        with pytest.raises(M3Error):
            require_key(" ")
        with pytest.raises(M3Error):
            require_key("k" * 201)
        require_key("k" * 200)

    def test_fingerprint_is_order_independent(self) -> None:
        assert fingerprint({"a": 1, "b": "x"}) == fingerprint({"b": "x", "a": 1})
        assert fingerprint({"a": 1}) != fingerprint({"a": 2})
