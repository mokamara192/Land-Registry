# ADR-0030 — Transfer v2: recipient response, eligibility, payment and maker-checker

**Status:** Proposed (PR2-M0, 2026-10-26). Maker-checker part due before PR2-M4; recipient
response before PR2-M7.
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
