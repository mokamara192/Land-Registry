"""PR1 registration-application workflow (PR1-M6), as a code-defined registry entry.

Moved here in PR2-M4 increment M4-A without changing behaviour: the action names, source
and target states, permissions and reason rules are those of the PR1 matrix documented in
docs/prototype/PR1-M6-WORKFLOW.md (previously `app.services.workflow.TRANSITIONS`). The
database guard `sl_application_guard` (migration 0009) still enforces the same matrix
independently, and the deferred trigger `registration_applications_history_required`
still requires an `application_events` row for every status change.

What stays in the services, unchanged: the version, idempotency and request-hash checks,
separation of duties, the survey QA gate (ADR-0022 C-4; never configurable), document and
geometry preconditions, and the single atomic approval-and-registration transaction.

PROTOTYPE: not Sierra Leone statutory registration stages. LEGAL VALIDATION REQUIRED.
"""

from __future__ import annotations

from app.services.authorization import Capability
from app.workflow.registry import Transition, WorkflowDefinition, freeze, transitions_of

KEY = "registration_application"

#: Application states in which a submitted survey may receive a decision.
_SURVEY_DECISION_SOURCES = ("UNDER_REVIEW", "SURVEY_CORRECTION_REQUESTED")

REGISTRATION_APPLICATION = freeze(
    WorkflowDefinition(
        key=KEY,
        version=1,
        resource_type="APPLICATION",
        states=(
            "DRAFT",
            "READY_FOR_SUBMISSION",
            "SUBMITTED",
            "UNDER_REVIEW",
            "SURVEY_CORRECTION_REQUESTED",
            "SURVEY_ACCEPTED",
            "REGISTERED",
            "REJECTED",
        ),
        terminal_states=("REGISTERED", "REJECTED"),
        pre_submission_states=("DRAFT", "READY_FOR_SUBMISSION"),
        database_guard="sl_application_guard",
        transitions=transitions_of(
            Transition(
                "REVIEW_STARTED",
                ("SUBMITTED",),
                "UNDER_REVIEW",
                (Capability.APPLICATION_REVIEW,),
                False,
                "Officer opens the case for review.",
            ),
            Transition(
                "SURVEY_CORRECTION_REQUESTED",
                _SURVEY_DECISION_SOURCES,
                "SURVEY_CORRECTION_REQUESTED",
                (Capability.SURVEY_REVIEW,),
                True,
                "Submitted survey is kept immutable; a new survey revision is assigned.",
            ),
            Transition(
                "SURVEY_ACCEPTED",
                _SURVEY_DECISION_SOURCES,
                "SURVEY_ACCEPTED",
                (Capability.SURVEY_REVIEW,),
                False,
                "Survey evidence accepted for the registration decision; not a registration.",
            ),
            Transition(
                "SURVEY_REJECTED",
                _SURVEY_DECISION_SOURCES,
                "UNDER_REVIEW",
                (Capability.SURVEY_REVIEW,),
                True,
                "Survey evidence rejected and retained; the case stays under review.",
            ),
            Transition(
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
            Transition(
                "REGISTRATION_REJECTED",
                ("SUBMITTED", "UNDER_REVIEW", "SURVEY_CORRECTION_REQUESTED", "SURVEY_ACCEPTED"),
                "REJECTED",
                (Capability.APPLICATION_REJECT,),
                True,
                "No parcel or ownership is created; documents and surveys are retained.",
            ),
            Transition(
                "SURVEY_ASSIGNED",
                ("SUBMITTED", "UNDER_REVIEW", "SURVEY_CORRECTION_REQUESTED"),
                None,
                (Capability.SURVEY_ASSIGN,),
                False,
                "An officer assigns a survey to the application; its status does not change.",
                status_change=False,
            ),
        ),
        ui_actions=(
            ("START_REVIEW", "REVIEW_STARTED"),
            ("ASSIGN_SURVEY", "SURVEY_ASSIGNED"),
            ("APPROVE_REGISTRATION", "REGISTRATION_APPROVED"),
            ("REJECT_REGISTRATION", "REGISTRATION_REJECTED"),
        ),
    )
)
