# ADR-0023 — Central workflow engine, cases, tasks, SLA and maker-checker

**Status:** Proposed (PR2-M0, 2026-10-26). Decision due before PR2-M4 implementation.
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
