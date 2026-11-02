"""PR1-M6 application review state machine: compatibility view of the workflow registry.

Since PR2-M4 increment M4-A the definition lives in the code-defined registry
(`app.workflow.applications.REGISTRATION_APPLICATION`, ADR-0023). This module keeps the
PR1 names its importers use (services, routers, tests), derived from that one definition,
so nothing about the PR1 matrix changed.

The database guard (`sl_application_guard`, migration 0009) enforces the same matrix
independently, so a bug here cannot move an application along a path the database does
not allow.

PROTOTYPE: these states describe a prototype administrative workflow. They are
not Sierra Leone statutory registration stages. LEGAL VALIDATION REQUIRED.
"""

from __future__ import annotations

from app.workflow.applications import REGISTRATION_APPLICATION as _APPLICATION
from app.workflow.registry import Transition

__all__ = [
    "CITIZEN_STATUS_LABELS",
    "EDITABLE_STATUSES",
    "REGISTRATION_REJECTABLE_STATUSES",
    "REVIEW_QUEUE_STATUSES",
    "SURVEY_ASSIGNABLE_STATUSES",
    "SURVEY_DECISION_STATUSES",
    "TERMINAL_STATUSES",
    "TRANSITIONS",
    "Transition",
    "citizen_label",
]

#: Citizen-editable states (PR1-M4). Everything else is frozen citizen data.
EDITABLE_STATUSES: tuple[str, ...] = _APPLICATION.pre_submission_states

#: States an officer can see in the review queue (every state after submission).
REVIEW_QUEUE_STATUSES: tuple[str, ...] = tuple(
    s for s in _APPLICATION.states if s not in _APPLICATION.pre_submission_states
)

#: Terminal states. Nothing about the application changes afterwards.
TERMINAL_STATUSES: tuple[str, ...] = _APPLICATION.terminal_states

#: Application states in which a submitted survey may receive a decision.
SURVEY_DECISION_STATUSES: tuple[str, ...] = _APPLICATION.sources("SURVEY_ACCEPTED")

#: Application states from which registration may be rejected.
REGISTRATION_REJECTABLE_STATUSES: tuple[str, ...] = _APPLICATION.sources("REGISTRATION_REJECTED")

#: Application states in which an officer may assign a survey to the application.
SURVEY_ASSIGNABLE_STATUSES: tuple[str, ...] = _APPLICATION.sources("SURVEY_ASSIGNED")

#: The explicit status-changing transition matrix (docs/prototype/PR1-M6-WORKFLOW.md).
TRANSITIONS: dict[str, Transition] = {
    action: t for action, t in _APPLICATION.transitions.items() if t.status_change
}

#: Simple citizen-facing wording. Internal workflow detail is not exposed.
CITIZEN_STATUS_LABELS: dict[str, str] = {
    "DRAFT": "Draft",
    "READY_FOR_SUBMISSION": "Ready to submit",
    "SUBMITTED": "Submitted",
    "UNDER_REVIEW": "Under review",
    "SURVEY_CORRECTION_REQUESTED": "Survey correction required",
    "SURVEY_ACCEPTED": "Survey accepted",
    "REGISTERED": "Registered (prototype record)",
    "REJECTED": "Rejected",
}


def citizen_label(status: str) -> str:
    return CITIZEN_STATUS_LABELS.get(status, status)
