"""PR1-M6 application review state machine: one definition, used everywhere.

The database guard (`sl_application_guard`, migration 0009) enforces the same
matrix independently, so a bug here cannot move an application along a path
the database does not allow. This module is the readable source of truth for
services, the officer UI and the documentation.

PROTOTYPE: these states describe a prototype administrative workflow. They are
not Sierra Leone statutory registration stages. LEGAL VALIDATION REQUIRED.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.services.authorization import Capability

#: Citizen-editable states (PR1-M4). Everything else is frozen citizen data.
EDITABLE_STATUSES: tuple[str, ...] = ("DRAFT", "READY_FOR_SUBMISSION")

#: States an officer can see in the review queue.
REVIEW_QUEUE_STATUSES: tuple[str, ...] = (
    "SUBMITTED",
    "UNDER_REVIEW",
    "SURVEY_CORRECTION_REQUESTED",
    "SURVEY_ACCEPTED",
    "REGISTERED",
    "REJECTED",
)

#: Terminal states. Nothing about the application changes afterwards.
TERMINAL_STATUSES: tuple[str, ...] = ("REGISTERED", "REJECTED")

#: Application states in which a submitted survey may receive a decision.
SURVEY_DECISION_STATUSES: tuple[str, ...] = ("UNDER_REVIEW", "SURVEY_CORRECTION_REQUESTED")

#: Application states from which registration may be rejected.
REGISTRATION_REJECTABLE_STATUSES: tuple[str, ...] = (
    "SUBMITTED",
    "UNDER_REVIEW",
    "SURVEY_CORRECTION_REQUESTED",
    "SURVEY_ACCEPTED",
)

#: Application states in which an officer may assign a survey to the application.
SURVEY_ASSIGNABLE_STATUSES: tuple[str, ...] = (
    "SUBMITTED",
    "UNDER_REVIEW",
    "SURVEY_CORRECTION_REQUESTED",
)


@dataclass(frozen=True, slots=True)
class Transition:
    action: str
    sources: tuple[str, ...]
    target: str | None  # None: the target depends on the decision (see notes)
    capabilities: tuple[Capability, ...]  # ALL are required
    reason_required: bool
    note: str


#: The explicit transition matrix (documented in docs/prototype/PR1-M6-WORKFLOW.md).
TRANSITIONS: dict[str, Transition] = {
    "REVIEW_STARTED": Transition(
        "REVIEW_STARTED",
        ("SUBMITTED",),
        "UNDER_REVIEW",
        (Capability.APPLICATION_REVIEW,),
        False,
        "Officer opens the case for review.",
    ),
    "SURVEY_CORRECTION_REQUESTED": Transition(
        "SURVEY_CORRECTION_REQUESTED",
        SURVEY_DECISION_STATUSES,
        "SURVEY_CORRECTION_REQUESTED",
        (Capability.SURVEY_REVIEW,),
        True,
        "Submitted survey is kept immutable; a new survey revision is assigned.",
    ),
    "SURVEY_ACCEPTED": Transition(
        "SURVEY_ACCEPTED",
        SURVEY_DECISION_STATUSES,
        "SURVEY_ACCEPTED",
        (Capability.SURVEY_REVIEW,),
        False,
        "Survey evidence accepted for the registration decision; not a registration.",
    ),
    "SURVEY_REJECTED": Transition(
        "SURVEY_REJECTED",
        SURVEY_DECISION_STATUSES,
        "UNDER_REVIEW",
        (Capability.SURVEY_REVIEW,),
        True,
        "Survey evidence rejected and retained; the case stays under review.",
    ),
    "REGISTRATION_APPROVED": Transition(
        "REGISTRATION_APPROVED",
        ("SURVEY_ACCEPTED",),
        "REGISTERED",
        (
            Capability.APPLICATION_APPROVE,
            Capability.PARCEL_REGISTER,
            Capability.OWNERSHIP_REGISTER,
        ),
        False,
        "Atomic: decision, registered parcel, initial ownership and history together.",
    ),
    "REGISTRATION_REJECTED": Transition(
        "REGISTRATION_REJECTED",
        REGISTRATION_REJECTABLE_STATUSES,
        "REJECTED",
        (Capability.APPLICATION_REJECT,),
        True,
        "No parcel or ownership is created; documents and surveys are retained.",
    ),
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
