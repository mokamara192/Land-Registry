"""PR2-M4 increment M4-A: the code-defined workflow registry preserves the PR1 matrices.

Pure unit tests (no database or network). The "legacy" tables below are copied verbatim
from the PR1 code as it was before M4-A (`app/services/workflow.py` TRANSITIONS and status
tuples, `routers/officer.py::_application_actions`, the transfer service checks and
`routers/transfers.py::_actions`). Every comparison is exhaustive over states and
permission sets, so no transition can have become newly available or unavailable.
"""

from __future__ import annotations

import dataclasses
import itertools
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from app.api.v1.routers import officer as officer_router
from app.api.v1.routers import transfers as transfers_router
from app.repositories import transfers as transfer_repo
from app.services import review
from app.services import workflow as legacy_view
from app.services.authorization import Capability
from app.workflow import OWNERSHIP_TRANSFER, REGISTRATION_APPLICATION, REGISTRY, workflow
from app.workflow.registry import (
    Transition,
    UnknownTransitionError,
    WorkflowDefinition,
    WorkflowDefinitionError,
    freeze,
    transitions_of,
)

C = Capability
API = Path(__file__).resolve().parents[1]
MIGRATIONS = API / "migrations" / "versions"

# ---------------------------------------------------------------------------
# PR1 behaviour as it was before M4-A (verbatim copies)
# ---------------------------------------------------------------------------
LEGACY_EDITABLE = ("DRAFT", "READY_FOR_SUBMISSION")
LEGACY_QUEUE = (
    "SUBMITTED",
    "UNDER_REVIEW",
    "SURVEY_CORRECTION_REQUESTED",
    "SURVEY_ACCEPTED",
    "REGISTERED",
    "REJECTED",
)
LEGACY_TERMINAL = ("REGISTERED", "REJECTED")
LEGACY_SURVEY_DECISION = ("UNDER_REVIEW", "SURVEY_CORRECTION_REQUESTED")
LEGACY_REJECTABLE = ("SUBMITTED", "UNDER_REVIEW", "SURVEY_CORRECTION_REQUESTED", "SURVEY_ACCEPTED")
LEGACY_ASSIGNABLE = ("SUBMITTED", "UNDER_REVIEW", "SURVEY_CORRECTION_REQUESTED")

#: action -> (sources, target, capabilities, reason_required, note)
LEGACY_APPLICATION_MATRIX: dict[str, tuple[Any, ...]] = {
    "REVIEW_STARTED": (
        ("SUBMITTED",),
        "UNDER_REVIEW",
        (C.APPLICATION_REVIEW,),
        False,
        "Officer opens the case for review.",
    ),
    "SURVEY_CORRECTION_REQUESTED": (
        LEGACY_SURVEY_DECISION,
        "SURVEY_CORRECTION_REQUESTED",
        (C.SURVEY_REVIEW,),
        True,
        "Submitted survey is kept immutable; a new survey revision is assigned.",
    ),
    "SURVEY_ACCEPTED": (
        LEGACY_SURVEY_DECISION,
        "SURVEY_ACCEPTED",
        (C.SURVEY_REVIEW,),
        False,
        "Survey evidence accepted for the registration decision; not a registration.",
    ),
    "SURVEY_REJECTED": (
        LEGACY_SURVEY_DECISION,
        "UNDER_REVIEW",
        (C.SURVEY_REVIEW,),
        True,
        "Survey evidence rejected and retained; the case stays under review.",
    ),
    "REGISTRATION_APPROVED": (
        ("SURVEY_ACCEPTED",),
        "REGISTERED",
        (C.APPLICATION_APPROVE, C.PARCEL_REGISTER, C.OWNERSHIP_REGISTER),
        False,
        "Atomic: decision, registered parcel, initial ownership and history together.",
    ),
    "REGISTRATION_REJECTED": (
        LEGACY_REJECTABLE,
        "REJECTED",
        (C.APPLICATION_REJECT,),
        True,
        "No parcel or ownership is created; documents and surveys are retained.",
    ),
}

LEGACY_SURVEY_DECISIONS = {
    "ACCEPTED": ("SURVEY_ACCEPTED", "SURVEY_ACCEPTED"),
    "REJECTED": ("UNDER_REVIEW", "SURVEY_REJECTED"),
    "CORRECTION_REQUESTED": ("SURVEY_CORRECTION_REQUESTED", "SURVEY_CORRECTION_REQUESTED"),
}


def legacy_application_actions(held: set[str], status: str) -> list[str]:
    approval = {C.APPLICATION_APPROVE.value, C.PARCEL_REGISTER.value, C.OWNERSHIP_REGISTER.value}
    actions: list[str] = []
    if status == "SUBMITTED" and C.APPLICATION_REVIEW.value in held:
        actions.append("START_REVIEW")
    if status in LEGACY_ASSIGNABLE and C.SURVEY_ASSIGN.value in held:
        actions.append("ASSIGN_SURVEY")
    if status == "SURVEY_ACCEPTED" and approval <= held:
        actions.append("APPROVE_REGISTRATION")
    if status in LEGACY_REJECTABLE and C.APPLICATION_REJECT.value in held:
        actions.append("REJECT_REGISTRATION")
    return actions


#: The PR1 transfer service's status checks (pre-M4-A literals).
LEGACY_TRANSFER_SOURCES = {
    "TRANSFER_CANCELLED": ("SUBMITTED",),  # cancel_transfer: status != "SUBMITTED" refused
    "TRANSFER_REVIEW_STARTED": ("SUBMITTED",),  # start_review
    "TRANSFER_APPROVED": ("UNDER_REVIEW",),  # approve_transfer (both checks)
    "TRANSFER_REJECTED": ("SUBMITTED", "UNDER_REVIEW"),  # reject_transfer
}
LEGACY_TRANSFER_TARGETS = {
    "TRANSFER_CANCELLED": "CANCELLED",
    "TRANSFER_REVIEW_STARTED": "UNDER_REVIEW",
    "TRANSFER_APPROVED": "APPROVED",
    "TRANSFER_REJECTED": "REJECTED",
}
LEGACY_TRANSFER_STATES = ("SUBMITTED", "UNDER_REVIEW", "APPROVED", "REJECTED", "CANCELLED")


def legacy_transfer_actions(held: set[str], status: str) -> list[str]:
    actions: list[str] = []
    if status == "SUBMITTED" and C.TRANSFER_REVIEW.value in held:
        actions.append("START_REVIEW")
    if status == "UNDER_REVIEW" and C.TRANSFER_APPROVE.value in held:
        actions.append("APPROVE_TRANSFER")
    if status in ("SUBMITTED", "UNDER_REVIEW") and C.TRANSFER_APPROVE.value in held:
        actions.append("REJECT_TRANSFER")
    return actions


def _subsets(items: tuple[str, ...]) -> list[set[str]]:
    return [set(combo) for n in range(len(items) + 1) for combo in itertools.combinations(items, n)]


APPLICATION_STATES = (*REGISTRATION_APPLICATION.states, "NOT_A_STATE")
TRANSFER_STATES = (*OWNERSHIP_TRANSFER.states, "NOT_A_STATE")


# ---------------------------------------------------------------------------
# Registration application
# ---------------------------------------------------------------------------
class TestApplicationParity:
    def test_compatibility_constants_are_unchanged(self) -> None:
        assert legacy_view.EDITABLE_STATUSES == LEGACY_EDITABLE
        assert legacy_view.REVIEW_QUEUE_STATUSES == LEGACY_QUEUE
        assert legacy_view.TERMINAL_STATUSES == LEGACY_TERMINAL
        assert legacy_view.SURVEY_DECISION_STATUSES == LEGACY_SURVEY_DECISION
        assert legacy_view.REGISTRATION_REJECTABLE_STATUSES == LEGACY_REJECTABLE
        assert legacy_view.SURVEY_ASSIGNABLE_STATUSES == LEGACY_ASSIGNABLE

    def test_status_matrix_is_exactly_the_pr1_matrix(self) -> None:
        assert list(legacy_view.TRANSITIONS) == list(LEGACY_APPLICATION_MATRIX)
        for action, (sources, target, caps, reason, note) in LEGACY_APPLICATION_MATRIX.items():
            t = legacy_view.TRANSITIONS[action]
            assert t is REGISTRATION_APPLICATION.transition(action)
            assert (t.action, t.sources, t.target) == (action, sources, target)
            assert (t.capabilities, t.reason_required, t.note) == (caps, reason, note)
            assert t.status_change

    def test_the_only_extra_entry_is_the_existing_survey_assignment_gate(self) -> None:
        extra = set(REGISTRATION_APPLICATION.transitions) - set(LEGACY_APPLICATION_MATRIX)
        assert extra == {"SURVEY_ASSIGNED"}
        gate = REGISTRATION_APPLICATION.transition("SURVEY_ASSIGNED")
        assert not gate.status_change and gate.target is None
        assert gate.sources == LEGACY_ASSIGNABLE
        assert gate.capabilities == (C.SURVEY_ASSIGN,)

    def test_no_action_became_available_or_unavailable_in_any_state(self) -> None:
        legacy_sources = {a: v[0] for a, v in LEGACY_APPLICATION_MATRIX.items()}
        legacy_sources["SURVEY_ASSIGNED"] = LEGACY_ASSIGNABLE
        for action, status in itertools.product(legacy_sources, APPLICATION_STATES):
            assert REGISTRATION_APPLICATION.permits(action, status) == (
                status in legacy_sources[action]
            ), (action, status)

    def test_survey_decision_targets_are_unchanged(self) -> None:
        assert review.SURVEY_DECISIONS == LEGACY_SURVEY_DECISIONS

    def test_approval_permissions_are_unchanged(self) -> None:
        assert officer_router.APPROVAL_CAPABILITIES == (
            C.APPLICATION_APPROVE,
            C.PARCEL_REGISTER,
            C.OWNERSHIP_REGISTER,
        )

    def test_officer_allowed_actions_match_pr1_for_every_state_and_permission_set(
        self,
    ) -> None:
        relevant = (
            C.APPLICATION_REVIEW.value,
            C.SURVEY_ASSIGN.value,
            C.APPLICATION_APPROVE.value,
            C.PARCEL_REGISTER.value,
            C.OWNERSHIP_REGISTER.value,
            C.APPLICATION_REJECT.value,
        )
        checked = 0
        for subset in _subsets(relevant):
            held = subset | {C.CERTIFICATE_VERIFY.value}  # plus an unrelated permission
            principal = cast(Any, SimpleNamespace(permissions=frozenset(held)))
            for status in APPLICATION_STATES:
                expected = legacy_application_actions(held, status)
                actual = officer_router._application_actions(principal, status)
                assert actual == expected, (sorted(held), status)
                checked += 1
        assert checked == 64 * len(APPLICATION_STATES)


# ---------------------------------------------------------------------------
# Ownership transfer
# ---------------------------------------------------------------------------
class TestTransferParity:
    def test_states_terminal_and_active_states(self) -> None:
        assert OWNERSHIP_TRANSFER.states == LEGACY_TRANSFER_STATES
        assert OWNERSHIP_TRANSFER.terminal_states == ("APPROVED", "REJECTED", "CANCELLED")
        assert OWNERSHIP_TRANSFER.active_states == transfer_repo.ACTIVE_STATUSES

    def test_no_action_became_available_or_unavailable_in_any_state(self) -> None:
        for action, status in itertools.product(LEGACY_TRANSFER_SOURCES, TRANSFER_STATES):
            assert OWNERSHIP_TRANSFER.permits(action, status) == (
                status in LEGACY_TRANSFER_SOURCES[action]
            ), (action, status)
        for action, target in LEGACY_TRANSFER_TARGETS.items():
            assert OWNERSHIP_TRANSFER.target(action) == target

    def test_permissions_and_reasons_match_the_pr1_routes(self) -> None:
        t = OWNERSHIP_TRANSFER.transition
        assert t("TRANSFER_REQUESTED").capabilities == (C.TRANSFER_REQUEST,)
        assert t("TRANSFER_CANCELLED").capabilities == (C.TRANSFER_REQUEST,)
        assert t("TRANSFER_REVIEW_STARTED").capabilities == (C.TRANSFER_REVIEW,)
        # PR1 guards both the approve and the reject route with transfer:approve.
        assert t("TRANSFER_APPROVED").capabilities == (C.TRANSFER_APPROVE,)
        assert t("TRANSFER_REJECTED").capabilities == (C.TRANSFER_APPROVE,)
        assert [a for a, x in OWNERSHIP_TRANSFER.transitions.items() if x.reason_required] == [
            "TRANSFER_REJECTED"
        ]
        assert t("TRANSFER_REQUESTED").sources == ()
        assert t("TRANSFER_REQUESTED").target == "SUBMITTED"

    def test_officer_allowed_actions_match_pr1_for_every_state_and_permission_set(
        self,
    ) -> None:
        relevant = (C.TRANSFER_REVIEW.value, C.TRANSFER_APPROVE.value)
        for held in _subsets(relevant):
            principal = cast(Any, SimpleNamespace(permissions=frozenset(held)))
            for status in TRANSFER_STATES:
                transfer = cast(Any, SimpleNamespace(status=status))
                actual = transfers_router._actions(principal, transfer, None, [])
                assert actual == legacy_transfer_actions(held, status), (sorted(held), status)


# ---------------------------------------------------------------------------
# The registry and the PostgreSQL guards stay in step
# ---------------------------------------------------------------------------
def _latest_definition(function: str) -> tuple[str, str]:
    """(file name, function body) of the newest migration defining `function`."""
    found: list[tuple[str, str]] = []
    for path in sorted(MIGRATIONS.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        marker = f"CREATE OR REPLACE FUNCTION {function}()"
        start = text.find(marker)
        if start >= 0:
            end = text.index("$$;", start)
            found.append((path.name, text[start:end]))
    assert found, function
    return found[-1]


def _guard_edges(body: str) -> set[tuple[str, str]]:
    edges: set[tuple[str, str]] = set()
    for source, targets in re.findall(
        r"OLD\.status = '(\w+)' AND NEW\.status IN\s*\(([^)]*)\)", body
    ):
        edges |= {(source, target) for target in re.findall(r"'(\w+)'", targets)}
    return edges


class TestDatabaseGuardParity:
    def test_application_guard_admits_exactly_the_registry_review_edges(self) -> None:
        name, body = _latest_definition(REGISTRATION_APPLICATION.database_guard)
        assert name.startswith("0009_"), "sl_application_guard was redefined: re-check M4-A"
        assert _guard_edges(body) == set(REGISTRATION_APPLICATION.status_edges())
        final = re.search(
            r"IF OLD\.status IN \(([^)]*)\) THEN\s+RAISE EXCEPTION 'application is", body
        )
        assert final and tuple(re.findall(r"'(\w+)'", final.group(1))) == LEGACY_TERMINAL
        editable = re.search(r"IF OLD\.status IN \(([^)]*)\) THEN\s+IF OLD\.status = 'DRAFT'", body)
        assert editable
        assert tuple(re.findall(r"'(\w+)'", editable.group(1))) == (
            REGISTRATION_APPLICATION.pre_submission_states
        )

    def test_transfer_guard_admits_exactly_the_registry_edges(self) -> None:
        name, body = _latest_definition(OWNERSHIP_TRANSFER.database_guard)
        assert name.startswith("0012_"), "sl_ownership_transfers_guard was redefined"
        assert _guard_edges(body) == set(OWNERSHIP_TRANSFER.status_edges())
        final = re.search(r"IF OLD\.status IN \(([^)]*)\) THEN\s+RAISE EXCEPTION 'transfer %", body)
        assert final
        assert tuple(re.findall(r"'(\w+)'", final.group(1))) == OWNERSHIP_TRANSFER.terminal_states


# ---------------------------------------------------------------------------
# The registry itself
# ---------------------------------------------------------------------------
class TestRegistry:
    def test_registry_lists_exactly_the_two_pr1_workflows(self) -> None:
        assert set(REGISTRY) == {"registration_application", "ownership_transfer"}
        assert workflow("ownership_transfer") is OWNERSHIP_TRANSFER

    def test_registry_and_definitions_are_read_only(self) -> None:
        registry = cast(Any, REGISTRY)
        table = cast(Any, REGISTRATION_APPLICATION.transitions)
        start = cast(Any, REGISTRATION_APPLICATION.transition("REVIEW_STARTED"))
        with pytest.raises(TypeError):
            registry["x"] = OWNERSHIP_TRANSFER
        with pytest.raises(TypeError):
            table["X"] = OWNERSHIP_TRANSFER.transition("TRANSFER_APPROVED")
        with pytest.raises(dataclasses.FrozenInstanceError):
            start.target = "REGISTERED"

    def test_unknown_actions_are_refused(self) -> None:
        with pytest.raises(UnknownTransitionError):
            REGISTRATION_APPLICATION.permits("REGISTRATION_APPLIED", "SUBMITTED")
        with pytest.raises(WorkflowDefinitionError):
            REGISTRATION_APPLICATION.target("SURVEY_ASSIGNED")

    @pytest.mark.parametrize(
        ("transition", "message"),
        [
            (Transition("A", ("X",), "B", (C.APPLICATION_REVIEW,), False, ""), "source X"),
            (Transition("A", ("S",), "Z", (C.APPLICATION_REVIEW,), False, ""), "target Z"),
            (Transition("A", ("T",), "S", (C.APPLICATION_REVIEW,), False, ""), "terminal"),
            (Transition("A", ("S",), "T", (), False, ""), "no permission"),
            (
                Transition(
                    "A", ("S",), "T", (C.APPLICATION_REVIEW,), False, "", status_change=False
                ),
                "no target",
            ),
        ],
    )
    def test_inconsistent_definitions_fail_at_import(
        self, transition: Transition, message: str
    ) -> None:
        with pytest.raises(WorkflowDefinitionError, match=message):
            freeze(
                WorkflowDefinition(
                    key="bad",
                    version=1,
                    resource_type="APPLICATION",
                    states=("S", "T"),
                    terminal_states=("T",),
                    transitions=transitions_of(transition),
                    database_guard="none",
                )
            )

    def test_duplicate_actions_are_refused(self) -> None:
        t = Transition("A", ("S",), "T", (C.APPLICATION_REVIEW,), False, "")
        with pytest.raises(WorkflowDefinitionError, match="duplicate"):
            transitions_of(t, t)

    def test_definitions_are_code_only(self) -> None:
        """ADR-0023 A-1 … A-3: nothing in the registry reads settings or the database, so no
        transition and no gate (including the survey QA gate) is configurable."""
        for path in (API / "app" / "workflow").glob("*.py"):
            source = path.read_text(encoding="utf-8")
            for forbidden in ("sqlalchemy", "get_settings", "Settings", "os.environ", "getenv"):
                assert forbidden not in source, (path.name, forbidden)
