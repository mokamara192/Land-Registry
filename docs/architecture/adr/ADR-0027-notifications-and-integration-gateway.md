# ADR-0027 — Notification engine and external integration gateway (REAL / SANDBOX / MOCK / DISABLED)

**Status:** **Partially accepted** (project owner, PR2-M4 decision package, 2026-11-02):
the notification outbox for **in-app** notifications only (see the clarifications below).
Templates, e-mail and SMS channels and the integration gateway remain **Proposed** (PR2-M7,
PR2-M9). Proposed at PR2-M0 (2026-10-26); the proposed text is kept unchanged.
**Deciders:** PR2 project team; approver.
**Relates to:** ADR-0006, ADR-0015 (Fabric adapter pattern), ADR-0023, ADR-0025, ADR-0028.

## Context

PR1 has `application_notifications` (internal table, four types, no delivery channel and no
API) and no external integrations except Fabric (through the internal gateway adapter),
S3 and Keycloak. PR1-LIMITATIONS §10 lists no identity, payment, SMS/e-mail, court or
revenue integration.

## Proposed decision

### Notifications

1. Workflow transitions write `notification_events` in the same transaction (outbox).
2. The jobs worker renders `notification_templates` (versioned, admin-managed) and creates
   `notification_deliveries` per channel: `IN_APP` (real), `EMAIL` and `SMS`
   (email-ready/SMS-ready: adapter mode MOCK or DISABLED in PR2; no provider hard-coded).
3. Message bodies carry references and status only — never owner names, shares,
   coordinates or document content (SMS and e-mail leave the trust boundary).
4. PR1 `application_notifications` rows are migrated into the in-app read model; the table
   is kept.

### Integration gateway

1. `app/integrations/` defines one port per domain (identity verification, court, payment,
   planning, revenue, environment, mining, agriculture, SMS, e-mail).
2. `integration_adapters` configuration: adapter, mode `REAL` / `SANDBOX` / `MOCK` /
   `DISABLED`, endpoint reference, secret **name** (value from environment only). Mode
   changes need `integration:manage` and maker-checker.
3. Every call is logged in `integration_calls` (adapter, mode, correlation id, outcome,
   latency; no payload PII). Every response object carries its mode; UI and API show MOCK
   and SANDBOX prominently. **A MOCK result is never presented as live.**
4. In PR2 every adapter except IN_APP notifications ships as MOCK or DISABLED. A REAL mode
   requires a separate approval and is not planned.

## Alternatives considered

| Option | Why not |
|---|---|
| Message broker (Kafka, RabbitMQ) for events | New infrastructure; PostgreSQL outbox already proven in PR1 anchoring |
| Call providers synchronously in transactions | Couples registry commits to external availability; PR1 anchoring deliberately avoided this |

## Consequences

- The payment port (ADR-0025) is built in PR2-M6 and registered in the gateway in PR2-M9.
- Integration health appears on the national dashboard (`integration:view`).

## Acceptance clarifications (PR2-M4 decision package, 2026-11-02)

- Accepted for PR2-M4: notifications item 1 (transitions write `notification_events` in
  the same transaction) and item 4 (PR1 `application_notifications` rows feed the in-app
  read model; the table and its writers are kept), delivered **in-app only**
  (ADR-0023 A-15). No e-mail or SMS adapter, template engine or delivery channel is
  built in PR2-M4; no message leaves the system.
- The jobs worker that processes the outbox runs from the existing API image
  (ADR-0023 A-17).
- Implemented in increment M4-G; nothing is built before it.
- Notifications item 2 (templates and channels) and the whole integration gateway stay
  **Proposed**.
