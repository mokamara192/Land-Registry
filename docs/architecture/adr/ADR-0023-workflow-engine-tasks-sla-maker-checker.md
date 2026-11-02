# ADR-0023 — Central workflow engine, cases, tasks, SLA and maker-checker

**Status:** **Accepted** (project owner, PR2-M4 decision package, 2026-11-02), with the
acceptance clarifications A-1 … A-19 and P-1 … P-9 below. Proposed at PR2-M0
(2026-10-26); the proposed text is kept unchanged. PR2-M4 implementation was authorized on
2026-11-02 for increments M4-0 and M4-A only.
**Deciders:** PR2 project team; approver.
**Relates to:** ADR-0006, ADR-0014, ADR-0018, ADR-0019, ADR-0024, ADR-0027, ADR-0029.
**Detail:** `docs/prototype/PR2-WORKFLOW-CATALOGUE.md`.

> **PROTOTYPE.** SLA durations and approval requirements are configurable prototype values,
> not statutory: **LEGAL VALIDATION REQUIRED**.

## Context

PR1 transition logic is spread over `services/workflow.py` (application `TRANSITIONS`),
`services/review.py`, `services/transfers.py` and `services/certificates.py`, each mirrored
by a PostgreSQL guard trigger. There are no tasks, due dates, SLA clocks or two-person
approvals; the only maker-checker-like control is the self-decision guard
(`services/review.py:155-170`).

## Proposed decision

1. **Code-defined, versioned workflow definitions** in `app/workflow/` with the transition
   fields of the catalogue §1 (permissions, scope, documents, checks, payment, survey,
   objections, maker-checker key, notifications, audit action, task and SLA effects).
   Services call `workflow.execute(case, transition, actor, payload)`; routers never decide
   transitions. Existing PR1 matrices move into this registry without changing behaviour.
2. **Database guards stay** as defence in depth; new states are added to the guards in the
   same migration.
3. **Configuration in data, rules in code**: `workflow_settings` (versioned, effective
   dates, audited, `config.change` maker-checker) holds maker-checker switches, SLA
   durations, notice durations, required documents and fee items per service type.
4. **`cases`**: one envelope row per application, transfer, correction, dispute, objection,
   notice, legacy record, valuation; carries reference, type, jurisdiction, status mirror
   and parties. PR1 applications and transfers are backfilled. Cases give tasks, timeline,
   jurisdiction and dashboards one key.
5. **Tasks**: `workflow_tasks` (case, type, assignee, organization, priority, due date,
   status, completed date, escalation). Opened and closed by transition effects.
6. **SLA**: `sla_policies` + clock events; breach detection in the jobs worker (§8).
7. **Maker-checker**: `approval_policies` and `approval_requests` (action, target, canonical
   payload + SHA-256, maker, status, checker, decided at). Checker must hold the action's
   permission and scope and differ from the maker (SoD-1); execution happens in the
   checker's transaction against the stored payload; a changed target version refuses and
   expires the request.
8. **Jobs worker**: the existing worker image runs additional loops (SLA, notification
   delivery, restriction expiry, data-quality runs) in a `jobs-worker` Compose service built
   from the API image. Same codebase, not a microservice. The anchor worker is unchanged.

## Alternatives considered

| Option | Why not |
|---|---|
| External BPMN engine (Camunda, Temporal, Flowable) | New runtime, persistence and skills for a prototype; duplicates PostgreSQL guards; contradicts ADR-0006 |
| Fully data-defined workflows (admin draws states) | Lets configuration create illegal registry transitions; untestable; prompt asks for configurable *institutional parameters*, not arbitrary graphs |
| Keep per-service logic | Fails prompt §24 ("Do not scatter important transition logic") |

## Consequences

- Largest refactor of PR1 service code; protected by the PR1 regression suite and the
  36-step release demo, which must pass unchanged (AC2-29).
- Maker-checker defaults (D-05) decide whether PR1 single-officer scenarios still pass
  without a second officer.

## Acceptance clarifications (PR2-M4 decision package, accepted 2026-11-02)

Additive. The proposed decision above is unchanged; where a clarification is narrower, the
clarification governs. The package is the owner's acceptance of the PR2-M4 readiness
report of 2026-11-02 (`PR2-M4-COMPLETION.md` §1).

**Binding decisions restated in the owner's authorization (A-1 … A-19):**

| # | Decision |
|---|---|
| A-1 | Workflow transitions, guards and effects are defined in code |
| A-2 | Only permitted workflow **values** are configurable (policy switches that are not mandatory, SLA and notice durations, required documents per service type) |
| A-3 | No administrator-defined transition graphs |
| A-4 | The `boundary.correction` maker-checker policy is **mandatory and cannot be disabled** (resolves ADR-0022 OI-3) |
| A-5 | The QA reviewer of the source survey cannot be the maker or the checker of the same boundary correction (resolves ADR-0022 OI-7). Survey QA and maker-checker stay distinct controls (ADR-0022 C-3) |
| A-6 | The `config.change` maker-checker policy is mandatory |
| A-7 | SoD-1 (checker ≠ maker) and SoD-3 (no party acting on its own case) are enforced at the database boundary as well as in the service, when the approval-request tables are introduced |
| A-8 | Checker eligibility (the action's permission, with a scope covering the target) is re-read from PostgreSQL at decision time, never taken from the request or a cached token |
| A-9 | An approval request expires when the version of its target changes |
| A-10 | PR2-M4 correction kinds are CLERICAL and RIGHTS_HOLDER only |
| A-11 | No BOUNDARY correction is executed or applied in PR2-M4 (ADR-0022 C-2 and OI-2 stay a hard deferral) |
| A-12 | A clerical correction never modifies a certificate snapshot or an anchor payload |
| A-13 | Rights-holder corrections exclude OWNERSHIP rights |
| A-14 | Case documents reuse the existing DOCUMENTS bucket under the `case_documents/` key prefix (ADR-0026 item 5 narrowed; ADR-0012 unchanged) |
| A-15 | PR2-M4 notifications are in-app only |
| A-16 | The staff timeline is a redacted, read-only SQL read model |
| A-17 | The PR2-M4 jobs worker runs from the existing API image (item 8) |
| A-18 | PR2-M4 migrations start at `0017_pr2m4_*`; downgrade is refused |
| A-19 | PR2-M5 eligibility and public notices, and PR2-M6 fees, stay out of PR2-M4 scope |

**Further package decisions (accepted with the package, P-1 … P-9):**

| # | Decision |
|---|---|
| P-1 | PR1 matrices move behind the code-defined registry with parity tests; the PostgreSQL guards stay (increment M4-A) |
| P-2 | D-05 demo settings apply. A PR1-compatibility settings profile may be loaded only by a seed or test fixture, never through the API. The D-05 / matrix §5 conflict on `certificate.revoke` is settled as: on in the PR2 demo settings, off only in the PR1-compatibility profile |
| P-3 | Checkers need synthetic users: a second registrar per district and a second legal/finance/compliance user (`admin.checker` already exists) |
| P-4 | The request time-to-expiry is a setting; the maker may cancel only while the request is PENDING |
| P-5 | Policy keys are added for `right:register`, `right:end`, `restriction:apply` and `certificate:reissue`; `override.manual` is not implemented in PR2-M4 |
| P-6 | `correction:approve` is added (increment M4-F) for CLERICAL and RIGHTS_HOLDER corrections only, in a `correction_requests` table separate from `boundary_correction_proposals`; reissuing a certificate because of a correction is deferred |
| P-7 | Registration gains SCREENING, RETURNED_INCOMPLETE and REGISTRY_DECISION_PENDING in PR2-M4; COMMUNITY_REVIEW and PUBLIC_NOTICE wait for PR2-M5 |
| P-8 | Transfers gain APPROVAL_PENDING only for transfers created after its migration; `transfer.sensitive` applies to every transfer in the demo settings (ADR-0030) |
| P-9 | Increments in dependency order: M4-0 documentation, M4-A registry, M4-B cases and timeline, M4-C maker-checker and settings, M4-D tasks and SLA, M4-E documents v2, M4-F corrections, M4-G in-app outbox, M4-H registration and transfer maker-checker, M4-I web workspaces and closure. Each later increment needs the owner's review of the previous report |

**Mandatory policies.** `boundary.correction` and `config.change` are code-declared
mandatory. No setting, API call or seed may switch them off, and the database will refuse
a settings row that disables a mandatory key (M4-C). `boundary.correction` is a reserved
key with no executor in PR2-M4: no route, service or handler applies a boundary
correction, and creating an approval request for it is refused.

**Survey QA gate.** The QA gate (ADR-0022 C-4) is not a workflow setting and is never
configurable.

**Legal.** Who may approve, correct, release or revoke, and every duration or required
document, remain prototype values: **LEGAL VALIDATION REQUIRED**.
