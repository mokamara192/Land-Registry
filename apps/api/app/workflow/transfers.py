"""PR1 ownership-transfer workflow (PR1-M9, ADR-0017), as a code-defined registry entry.

Moved here in PR2-M4 increment M4-A without changing behaviour: SUBMITTED -> UNDER_REVIEW
-> APPROVED | REJECTED, SUBMITTED -> REJECTED | CANCELLED, with the PR1 permissions. The
database guard `sl_ownership_transfers_guard` (migration 0012) still enforces the same
matrix independently, and approval stays ONE database transaction that closes the
previous interest and opens the transferee's (close-and-open), supersedes the previous
certificate and queues the transfer anchor.

What stays in the service, unchanged: the requester-only cancel, the idempotent
start-review and cancel replies, version, idempotency and request-hash checks, the
party-cannot-decide rule, ledger and eligibility checks and the stale-owner check. PR1 has
no reviewer/approver separation; the two-person control is `transfer.sensitive` in a later
increment (ADR-0030, ADR-0023 P-8).

PROTOTYPE: a transfer is a prototype workflow record, not a conveyance. LEGAL VALIDATION
REQUIRED.
"""

from __future__ import annotations

from app.services.authorization import Capability
from app.workflow.registry import Transition, WorkflowDefinition, freeze, transitions_of

KEY = "ownership_transfer"

OWNERSHIP_TRANSFER = freeze(
    WorkflowDefinition(
        key=KEY,
        version=1,
        resource_type="OWNERSHIP_TRANSFER",
        states=("SUBMITTED", "UNDER_REVIEW", "APPROVED", "REJECTED", "CANCELLED"),
        terminal_states=("APPROVED", "REJECTED", "CANCELLED"),
        database_guard="sl_ownership_transfers_guard",
        transitions=transitions_of(
            Transition(
                "TRANSFER_REQUESTED",
                (),
                "SUBMITTED",
                (Capability.TRANSFER_REQUEST,),
                False,
                "The current sole owner requests the transfer; it starts SUBMITTED.",
            ),
            Transition(
                "TRANSFER_CANCELLED",
                ("SUBMITTED",),
                "CANCELLED",
                (Capability.TRANSFER_REQUEST,),
                False,
                "The requester cancels before review; ownership is untouched.",
            ),
            Transition(
                "TRANSFER_REVIEW_STARTED",
                ("SUBMITTED",),
                "UNDER_REVIEW",
                (Capability.TRANSFER_REVIEW,),
                False,
                "An officer who is not a party opens the review.",
            ),
            Transition(
                "TRANSFER_APPROVED",
                ("UNDER_REVIEW",),
                "APPROVED",
                (Capability.TRANSFER_APPROVE,),
                False,
                "ONE transaction: previous interest closed, new interest opened, previous "
                "certificate superseded, transfer anchor queued.",
            ),
            Transition(
                "TRANSFER_REJECTED",
                ("SUBMITTED", "UNDER_REVIEW"),
                "REJECTED",
                (Capability.TRANSFER_APPROVE,),
                True,
                "Ownership, certificates and the ledger are untouched.",
            ),
        ),
        ui_actions=(
            ("START_REVIEW", "TRANSFER_REVIEW_STARTED"),
            ("APPROVE_TRANSFER", "TRANSFER_APPROVED"),
            ("REJECT_TRANSFER", "TRANSFER_REJECTED"),
        ),
    )
)
