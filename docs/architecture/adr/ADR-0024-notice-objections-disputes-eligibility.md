# ADR-0024 — Public notice, objections, disputes and transaction eligibility

**Status:** Proposed (PR2-M0, 2026-10-26). Decision due before PR2-M5 implementation.
**Deciders:** PR2 project team; approver.
**Relates to:** ADR-0010, ADR-0021, ADR-0022, ADR-0023, ADR-0028.

> **PROTOTYPE.** Notice durations, who may object, mediation and hearing procedure, the
> effect of a decision and appeal routes: **LEGAL VALIDATION REQUIRED**. The system records
> human decisions; it never adjudicates.

## Context

PR1 has no notices, objections, disputes or restrictions. Transfer approval already
refuses when the registration check is `MISMATCH`, `ANCHOR_NOT_FOUND` or `NOT_ANCHORED`
(`ownership_transfer_decisions` CHECK) — the only automated eligibility rule.

## Proposed decision

1. **Public notices** (`public_notices`): case, reference, start/end from configured
   duration, published notice document, generalised parcel description; public read model
   with ADR-0010 minimisation (no owner, coordinates, documents). Status per W-03.
2. **Objections** (`objections`): notice or case, objector (authenticated citizen by
   default, D-07), grounds, evidence documents, status, review decision and effect.
3. **Disputes** (`disputes`, `dispute_parties`, `dispute_subjects` for parcels and rights,
   `dispute_events` append-only, `dispute_decisions`, `referrals`): lifecycle W-04;
   assigned officer and mediator; appeal reference placeholder.
4. **Transaction eligibility service** (`app/eligibility/`): one function per check
   (catalogue §12), returns PASS / FAIL / UNAVAILABLE / NOT_APPLICABLE with a reason code;
   result persisted in `eligibility_evaluations` (inputs digest, results, overall,
   evaluated at) and referenced by the decision it gated. Registration, transfer, right
   and restriction transitions require a fresh `ELIGIBLE` evaluation inside the deciding
   transaction (re-evaluated, not trusted from the UI).
5. **UNAVAILABLE ≠ INVALID**: a ledger that cannot be read gives `BLOCKCHAIN_INTEGRITY:
   UNAVAILABLE`, which blocks completion but is shown as "cannot verify now".

## Alternatives considered

| Option | Why not |
|---|---|
| Officer checklist only | Prompt §22: "Do not rely entirely on officers manually remembering these checks" |
| Database trigger computing eligibility | Ledger state is outside the database; reason reporting and testing are harder |

## Consequences

- Public objection submission (if approved) is a new unauthenticated write surface:
  rate limits, size limits, file validation, no PII echo (threat model T-09).
- Disputes can create restrictions; release goes through W-05 maker-checker.
