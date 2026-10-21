# ADR-0006 — Modular monolith API instead of microservices

**Status:** Accepted · **Date:** 2026-10-08 · **Milestone:** PR1-M0

## Context

The platform spans applications, surveys, GIS, ownership, certificates, ledger anchoring,
audit and administration. Unnecessary microservices are explicitly prohibited, and
Kubernetes is out of scope for PR1.

## Decision

A single FastAPI service organised as a modular monolith:

```
routers (HTTP)  →  services (business logic)  →  repositories (data access)
```

Internal modules: `applications`, `surveys`, `gis`, `ownership`, `certificates`,
`blockchain`, `audit`, `storage`, `notifications`, `admin`, `reports`.

Boundaries enforced by convention and review:
- Routers contain no business logic and never call repositories directly.
- Services own transactions and emit audit events.
- Repositories own query construction and mandatory district scoping; they make no
  authorisation decisions.
- Cross-module access goes through the other module's service interface, not its
  repositories.

Background work (ledger anchoring, PDF rendering, post-sync processing) runs as in-process
async jobs with retry, not as separate deployable services.

## Consequences

- One deployable unit, one migration history, one test suite, simple local startup.
- Clear seams if a module later needs extraction; the service interface is the seam.
- Module boundaries depend on discipline rather than process isolation, so layering
  violations are an explicit code-review item.
- In-process background jobs are lost on restart; mitigated by persisting job state
  (`blockchain_transactions.status = PENDING`) and re-driving pending work at startup.

## Alternatives considered

- **Microservices per domain:** prohibited, and unjustified at prototype scale.
- **Separate GIS or blockchain service:** rejected; adds deployment and failure surface
  for no prototype benefit. Both remain internal modules behind interfaces.
- **External task queue (Celery/RQ + broker):** deferred; one more infrastructure
  container for work that in-process retry handles at this scale. Revisit if anchoring
  throughput becomes a concern.
