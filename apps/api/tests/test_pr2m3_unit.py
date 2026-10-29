"""PR2-M3 survey QA: pure unit tests (no database, no Keycloak).

Pins the QA permission catalogue (surveyor grants, never baseline, never for other roles),
the scoping of surveyor QA grants, the deterministic QA checks, the presentation hints and
the separation-of-duties refusal. The database half is `tests/db/test_pr2m3_survey_qa.py`.
"""

from __future__ import annotations

from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from app.authz.context import Jurisdiction
from app.authz.loader import GrantRow, MembershipRow, ScopeRow, compute_context
from app.core.security import Principal
from app.db.identity_fixtures import QA_SURVEYOR_GRANTS, STAFF
from app.gis.validation import (
    Measurement,
    ParcelRelation,
    Relationship,
    ValidationFailure,
    ValidationReport,
)
from app.services import survey_qa
from app.services.authorization import (
    ROLE_BASELINE,
    ROLE_CEILING,
    ROLE_GRANTABLE,
    ROLES,
    Capability,
    is_grantable,
)

C = Capability
QA_PERMISSIONS = {C.SURVEY_QA_REVIEW, C.SURVEY_QA_RETURN, C.SURVEY_CERTIFY}
WAU = UUID("11111111-1111-4111-8111-111111111111")
WAR = UUID("22222222-2222-4222-8222-222222222222")


def surveyor_membership() -> MembershipRow:
    return MembershipRow(
        membership_id=uuid4(),
        organization_id=uuid4(),
        organization_code="SLP-DLO-WAU",
        organization_type="DISTRICT_LAND_OFFICE",
        organization_district_id=WAU,
        role="surveyor",
    )


def qa_context(grants: tuple[str, ...] = QA_SURVEYOR_GRANTS, roles=("surveyor",)):  # type: ignore[no-untyped-def]
    m = surveyor_membership()
    return compute_context(
        user_account_id=uuid4(),
        account_status="ACTIVE",
        token_roles=roles,
        memberships=[m],
        scopes=[ScopeRow(m.membership_id, "DISTRICT", WAU, None, None)],
        grants=[GrantRow(m.membership_id, g) for g in grants],
    )


class TestCatalogue:
    def test_qa_permissions_are_surveyor_grants_only(self) -> None:
        for p in QA_PERMISSIONS:
            assert is_grantable("surveyor", p)
            for role in ROLES:
                assert p not in ROLE_BASELINE[role], (role, p)
                if role != "surveyor":
                    assert p not in ROLE_CEILING[role], (role, p)

    def test_surveyor_ceiling_never_reaches_registry_decisions(self) -> None:
        for p in (C.SURVEY_REVIEW, C.APPLICATION_APPROVE, C.PARCEL_REGISTER):
            assert p not in ROLE_CEILING["surveyor"]

    def test_seeded_qa_surveyors_and_the_pr1_capturer(self) -> None:
        by_name = {s.username: s for s in STAFF}
        for name in ("surveyor.wau", "surveyor.war"):
            (assignment,) = by_name[name].assignments
            assert assignment.role == "surveyor" and set(assignment.grants) == set(
                QA_SURVEYOR_GRANTS
            )
        # The PR1 capturer has no QA grant, so PR1 surveys are QA'd by another user.
        assert all(not a.grants for a in by_name["musa.surveyor"].assignments)
        for staff in STAFF:
            for a in staff.assignments:
                assert set(a.grants) <= {p.value for p in ROLE_GRANTABLE[a.role]}


class TestScoping:
    def test_qa_grants_are_jurisdiction_scoped(self) -> None:
        ctx = qa_context()
        for p in QA_PERMISSIONS:
            assert ctx.has(p)
            assert ctx.covers(p, Jurisdiction(WAU))
            assert not ctx.covers(p, Jurisdiction(WAR))
            assert not ctx.scope_for(p).relation
        # Field permissions stay assignment (relationship) scoped.
        assert ctx.scope_for(C.SURVEY_CAPTURE).relation

    def test_without_the_role_in_the_token_the_grants_are_inert(self) -> None:
        ctx = qa_context(roles=("citizen",))
        assert not any(ctx.has(p) for p in QA_PERMISSIONS)

    def test_a_grant_outside_the_surveyor_ceiling_is_inert(self) -> None:
        ctx = qa_context(grants=("application:approve", "survey:review"))
        assert not ctx.has(C.APPLICATION_APPROVE) and not ctx.has(C.SURVEY_REVIEW)

    def test_membership_without_grants_adds_nothing(self) -> None:
        ctx = qa_context(grants=())
        assert not any(ctx.has(p) for p in QA_PERMISSIONS)


def report(
    *,
    failure_step: str | None = None,
    conflict: bool = False,
    neighbours: int = 1,
) -> ValidationReport:
    r = ValidationReport(storage_srid=4326, measurement_srid=32628)
    if failure_step is not None:
        r.failure = ValidationFailure("geometry_invalid", "invalid", failure_step)
    else:
        r.measurement = Measurement(Decimal("487.25"), Decimal("88.30"), 32628, -13.2, 8.4)
    for i in range(neighbours):
        r.relations.append(
            ParcelRelation(
                uuid4(), f"SL-WAU-00000{i}", Relationship.TOUCHING, None, None, None, None
            )
        )
    if conflict:
        r.relations.append(
            ParcelRelation(
                uuid4(), "SL-WAU-999999", Relationship.OVERLAP, Decimal(5), None, None, None
            )
        )
    return r


def evidence(
    points: int = 4, missing: int = 0, worst: str | None = "3.5", photos: int = 1
) -> survey_qa.EvidenceSummary:
    return survey_qa.EvidenceSummary(points, missing, Decimal(worst) if worst else None, photos)


def codes(checks: list[survey_qa.QaCheck], status: str) -> set[str]:
    return {c.code for c in checks if c.status == status}


class TestChecks:
    def test_clean_survey_passes_every_check(self) -> None:
        checks = survey_qa.run_checks(report(), evidence(), None)
        assert {c.code for c in checks} == {
            "POINT_COUNT",
            "SELF_INTERSECTION",
            "GEOMETRY_VALID",
            "AREA_PERIMETER",
            "OVERLAP",
            "ADJACENT_PARCELS",
            "ACCURACY",
            "EVIDENCE",
        }
        assert codes(checks, "FAIL") == set() and codes(checks, "WARN") == set()
        adjacent = next(c for c in checks if c.code == "ADJACENT_PARCELS")
        assert "SL-WAU-000000" in adjacent.detail

    @pytest.mark.parametrize(
        ("kwargs", "ev", "failed"),
        [
            ({"conflict": True}, {}, {"OVERLAP"}),
            (
                {"failure_step": "no_self_intersection"},
                {},
                {"SELF_INTERSECTION", "GEOMETRY_VALID", "AREA_PERIMETER"},
            ),
            ({}, {"points": 2}, {"POINT_COUNT"}),
        ],
    )
    def test_blocking_failures(self, kwargs, ev, failed) -> None:  # type: ignore[no-untyped-def]
        checks = survey_qa.run_checks(report(**kwargs), evidence(**ev), None)
        assert codes(checks, "FAIL") == failed
        assert all(c.blocking for c in checks if c.status == "FAIL")

    def test_accuracy_and_evidence_are_warnings_not_blockers(self) -> None:
        checks = survey_qa.run_checks(report(), evidence(worst="7.5", photos=0), None)
        assert codes(checks, "WARN") == {"ACCURACY", "EVIDENCE"}
        assert not any(c.blocking for c in checks)
        missing = survey_qa.run_checks(report(), evidence(missing=2), None)
        assert codes(missing, "WARN") == {"ACCURACY"}

    def test_the_assignment_accuracy_target_is_the_tolerance(self) -> None:
        strict = survey_qa.run_checks(report(), evidence(worst="3.5"), Decimal("2.00"))
        assert "ACCURACY" in codes(strict, "WARN")
        loose = survey_qa.run_checks(report(), evidence(worst="7.5"), Decimal("10.00"))
        assert "ACCURACY" not in codes(loose, "WARN")


def principal(subject: str, permissions: set[Capability]) -> Principal:
    ctx = qa_context(grants=tuple(p.value for p in permissions & QA_PERMISSIONS))
    return Principal(
        subject=subject,
        username=subject,
        email=None,
        roles=frozenset({"surveyor"}),
        client_id="test",
        authz=ctx,
    )


def detail(
    status: str, *, surveyor: str = "capturer", blocking: bool = False
) -> survey_qa.QaDetail:
    checks = [survey_qa.QaCheck("OVERLAP", "FAIL" if blocking else "PASS", "x", blocking)]
    survey = type("S", (), {"status": status, "assigned_surveyor_subject": surveyor})()
    return survey_qa.QaDetail(
        survey=survey,  # type: ignore[arg-type]
        application_reference="APP-1",
        applicant_subject="citizen-1",
        application_status="UNDER_REVIEW",
        validation=report(),
        checks=checks,
        tolerance_m=Decimal("5.00"),
        evidence=evidence(),
        reviews=[],
        qa_basis=None,
    )


class TestActionsAndSeparationOfDuties:
    def test_reviewer_actions_by_state(self) -> None:
        qa = principal("qa-1", QA_PERMISSIONS)
        assert survey_qa.allowed_actions(qa, detail("SUBMITTED_FOR_REVIEW")) == ["START_QA"]
        assert survey_qa.allowed_actions(qa, detail("QA_IN_REVIEW")) == [
            "APPROVE_QA",
            "APPROVE_AND_CERTIFY",
            "RETURN_QA",
        ]
        assert survey_qa.allowed_actions(qa, detail("QA_IN_REVIEW", blocking=True)) == ["RETURN_QA"]
        for final in ("QA_APPROVED", "QA_RETURNED", "ACCEPTED"):
            assert survey_qa.allowed_actions(qa, detail(final)) == []

    def test_no_actions_for_the_assigned_surveyor_or_the_applicant(self) -> None:
        own = principal("capturer", QA_PERMISSIONS)
        assert survey_qa.allowed_actions(own, detail("SUBMITTED_FOR_REVIEW")) == []
        applicant = principal("citizen-1", QA_PERMISSIONS)
        assert survey_qa.allowed_actions(applicant, detail("QA_IN_REVIEW")) == []

    def test_certification_needs_its_own_grant(self) -> None:
        qa = principal("qa-1", {C.SURVEY_QA_REVIEW, C.SURVEY_QA_RETURN})
        assert "APPROVE_AND_CERTIFY" not in survey_qa.allowed_actions(qa, detail("QA_IN_REVIEW"))

    @pytest.mark.parametrize(
        ("subject", "rule"),
        [("capturer", "assigned_surveyor_cannot_qa"), ("citizen-1", "applicant_cannot_qa")],
    )
    def test_sod_refusals(self, subject: str, rule: str) -> None:
        with pytest.raises(survey_qa.SurveyQaError) as caught:
            survey_qa._sod(
                principal(subject, QA_PERMISSIONS),
                surveyor_subject="capturer",
                applicant_subject="citizen-1",
            )
        assert caught.value.http_status == 403 and caught.value.details["rule"] == rule

    def test_a_distinct_reviewer_passes(self) -> None:
        survey_qa._sod(
            principal("qa-1", QA_PERMISSIONS),
            surveyor_subject="capturer",
            applicant_subject="citizen-1",
        )


def test_notices_state_the_limits() -> None:
    assert "LEGAL VALIDATION REQUIRED" in survey_qa.QA_NOTICE
    assert "does not accept the survey" in survey_qa.QA_NOTICE
    assert survey_qa.PR1_PRE_QA_LABEL == "Accepted under PR1 (pre-QA)"
