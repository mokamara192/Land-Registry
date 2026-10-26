# ADR-0025 — Provider-neutral fees, payments, receipts and prototype valuation

**Status:** Proposed (PR2-M0, 2026-10-26). Decision due before PR2-M6 implementation.
**Deciders:** PR2 project team; approver.
**Relates to:** ADR-0023, ADR-0027.

> **PROTOTYPE.** Fee amounts, fee schedules, waivers, valuation methods and any tax:
> **LEGAL VALIDATION REQUIRED**. No real money moves. No statutory valuation formula is
> invented.

## Proposed decision

1. **Fee configuration**: `fee_schedules` and `fee_items` (synthetic amounts, currency
   code, service type, effective dates), managed by `national_admin` with maker-checker.
2. **Flow**: assessment → invoice reference → payment attempt → confirmation → receipt →
   reconciliation (catalogue W-09). Tables: `fee_assessments`, `invoices`,
   `payment_attempts`, `payments`, `receipts` (immutable; reversals are new rows),
   `fee_waivers`, `reconciliation_runs`.
3. **Payment port** (`app/payments/`): one interface, adapters `MOCK_MOBILE_MONEY`,
   `BANK_REFERENCE`, `CASHIER_MANUAL`, `WAIVER`. The mock adapter runs in integration mode
   `MOCK` (ADR-0027) and every response, receipt and screen it produces is labelled MOCK.
   Webhook-style confirmations are idempotent by provider reference; duplicates raise a
   risk flag.
4. **No card data** is accepted or stored; the API rejects card-number-shaped input in
   payment fields.
5. **Valuation (P1)**: `valuation_requests`, `valuation_inputs`, `valuation_reports`
   (immutable, versioned, evidence documents, assessor). The estimated value is an
   assessor-entered figure; the system does not compute it.

## Alternatives considered

| Option | Why not |
|---|---|
| Integrate a real mobile-money or card provider | Needs approval, contracts and secrets; prompt forbids hard-coding a provider |
| Payments as free-text notes on a case | Not auditable or reconcilable |

## Consequences

- Workflow transitions can require `PAID`/`WAIVED` items (configurable per service type).
- Reports gain outstanding-fee and reconciliation views (PR2-M8).
