# ADR-0030 — Transfer v2: recipient response, eligibility, payment and maker-checker

**Status:** **Partially accepted** (project owner, PR2-M4 decision package, 2026-11-02): the
maker-checker part only, as clarified below. Recipient response (PR2-M7), eligibility
(PR2-M5) and payment (PR2-M6) remain **Proposed**. Proposed at PR2-M0 (2026-10-26); the
proposed text is kept unchanged.
**Deciders:** PR2 project team; approver.
**Relates to:** ADR-0017 (amends its state machine additively), ADR-0023, ADR-0024,
ADR-0025, ADR-0028.

> **PROTOTYPE.** A transfer is a prototype workflow record, not a conveyance. Transferee
> consent formalities, taxes, stamp duty and approvals: **LEGAL VALIDATION REQUIRED**.

## Context

PR1 (ADR-0017, S-11 narrowing) supports one sole current owner transferring the whole
FREEHOLD_SOLE 1/1 interest to one transferee: `SUBMITTED → UNDER_REVIEW → APPROVED |
REJECTED`, `SUBMITTED → CANCELLED`; atomic close-and-open; hash-only transfer anchor;
supersession and replacement certificate after `MATCH`. 16 transfers exist and verify.

## Proposed decision

1. Keep every ADR-0017 boundary and the S-11 narrowing. Partial shares, inheritance,
   multiple parties, mortgages and leases remain **OUT OF PR2 / LEGAL VALIDATION
   REQUIRED** unless separately approved.
2. Add states `AWAITING_RECIPIENT`, `RECIPIENT_ACCEPTED`, `RECIPIENT_DECLINED` and
   `APPROVAL_PENDING` (catalogue W-06). The recipient responds with `transfer:respond`;
   decline is terminal; expiry is a configurable SLA.
3. Approval requires a fresh `ELIGIBLE` evaluation (ADR-0024), required fees PAID/WAIVED
   (ADR-0025) and, when policy `transfer.sensitive` applies, a checker (ADR-0023).
4. PR1 transfers keep their states; the new states apply to transfers created after the
   migration. The transfer anchor schema stays `transfer-anchor/v1` unless the anchored
   facts change (they do not in this proposal).

## Consequences

- Citizen web/mobile gain an incoming-transfer action (PR2-M7).
- The database transfer guard is widened in the same migration.

## Acceptance clarifications (PR2-M4 decision package, 2026-11-02)

- Accepted for PR2-M4: the `APPROVAL_PENDING` state and the `transfer.sensitive`
  maker-checker policy (ADR-0023 P-8). `APPROVAL_PENDING` applies only to transfers
  created after its migration; PR1 transfers keep their states and the PR1 atomic
  close-and-open approval transaction. In the demo settings `transfer.sensitive` applies
  to every transfer. Implemented in increment M4-H.
- Not in PR2-M4: the eligibility evaluation (PR2-M5) and fee checks (PR2-M6) of item 3,
  and the recipient-response states of item 2 (PR2-M7) (ADR-0023 A-19).
- **Verified PR1 fact (2026-11-02):** PR1 has no reviewer ≠ approver rule for transfers.
  `services/transfers.py` refuses only a party to the transfer (`party_cannot_decide`:
  the requester or the recipient), in the service. The database guard
  `sl_ownership_transfers_guard` (migration `0012`, not redefined later) keeps the review
  facts immutable but never compares `review_started_by_subject` with the decider, and
  `ownership_transfer_decisions` carries no such check. The same officer holding
  `transfer:review` and the `transfer:approve` grant can start the review and approve.
  The two-person control arrives with `transfer.sensitive` (M4-H).
- The transfer anchor schema stays `transfer-anchor/v1`.
