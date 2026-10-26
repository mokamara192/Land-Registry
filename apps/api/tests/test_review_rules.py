"""Pure unit tests for the PR1-M6 workflow definitions (no database or network)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from app.core.security import Principal
from app.services.authorization import ROLE_BASELINE, ROLE_CEILING, Capability
from app.services.review import ReviewError, _separation_of_duties
from app.services.workflow import (
    CITIZEN_STATUS_LABELS,
    EDITABLE_STATUSES,
    REVIEW_QUEUE_STATUSES,
    TERMINAL_STATUSES,
    TRANSITIONS,
)

MIGRATION = (
    Path(__file__).resolve().parents[1] / "migrations/versions/0009_m6_officer_registration.py"
)


def _principal(subject: str) -> Principal:
    return Principal(
        subject=subject,
        username=subject,
        email=None,
        roles=frozenset({"land_officer"}),
        client_id="sl-dlrbvp-test-harness",
    )


def test_editable_states_are_an_explicit_allow_list() -> None:
    assert EDITABLE_STATUSES == ("DRAFT", "READY_FOR_SUBMISSION")
    assert not set(EDITABLE_STATUSES) & set(REVIEW_QUEUE_STATUSES)


def test_every_state_has_simple_citizen_wording() -> None:
    assert set(CITIZEN_STATUS_LABELS) == set(EDITABLE_STATUSES) | set(REVIEW_QUEUE_STATUSES)


def test_no_transition_leaves_a_terminal_state() -> None:
    for transition in TRANSITIONS.values():
        assert not set(transition.sources) & set(TERMINAL_STATUSES), transition.action


def test_service_matrix_matches_the_database_guard() -> None:
    """Every service transition must be one the 0009 guard admits."""
    sql = MIGRATION.read_text()
    for transition in TRANSITIONS.values():
        for source in transition.sources:
            pattern = rf"OLD\.status = '{source}' AND NEW\.status IN\s*\(([^)]*)\)"
            match = re.search(pattern, sql)
            assert match, f"no guard rule for {source}"
            assert f"'{transition.target}'" in match.group(1), (source, transition.target)


def test_reason_is_required_for_every_negative_decision() -> None:
    for action in ("SURVEY_CORRECTION_REQUESTED", "SURVEY_REJECTED", "REGISTRATION_REJECTED"):
        assert TRANSITIONS[action].reason_required


def test_approval_requires_all_three_registration_capabilities() -> None:
    required = set(TRANSITIONS["REGISTRATION_APPROVED"].capabilities)
    assert required == {
        Capability.APPLICATION_APPROVE,
        Capability.PARCEL_REGISTER,
        Capability.OWNERSHIP_REGISTER,
    }
    # PR2-M1: final approval is a land-officer GRANT, not part of the baseline, and no
    # other role can ever carry all three (ceiling = baseline + grantable).
    assert required <= ROLE_CEILING["land_officer"]
    assert not required <= ROLE_BASELINE["land_officer"]
    for role in (
        "citizen",
        "surveyor",
        "district_admin",
        "legal_finance_compliance",
        "national_admin",
    ):
        assert not required <= ROLE_CEILING[role], role


@pytest.mark.parametrize(
    ("applicant", "surveyor", "rule"),
    [("officer-1", None, "applicant_cannot_decide"), (None, "officer-1", "surveyor_cannot_decide")],
)
def test_officer_cannot_decide_own_application_or_own_survey(
    applicant: str | None, surveyor: str | None, rule: str
) -> None:
    with pytest.raises(ReviewError) as caught:
        _separation_of_duties(
            _principal("officer-1"), applicant_subject=applicant, surveyor_subject=surveyor
        )
    assert caught.value.http_status == 403
    assert caught.value.details["rule"] == rule


def test_unrelated_officer_passes_separation_of_duties() -> None:
    _separation_of_duties(
        _principal("officer-1"), applicant_subject="citizen-9", surveyor_subject="surveyor-9"
    )
