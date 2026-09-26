# Container architecture

Phase 2, version 1.0, 2026-09-22. [Package index](README.md). Decisions: ADR-001–ADR-005, ADR-008–ADR-012. A container here means a runtime responsibility, not necessarily a Docker container or independently developed microservice.

```mermaid
flowchart TB
    browser[Browser] -->|HTTPS cookie session| web[Next.js web and browser session layer]
    mobile[React Native mobile] -->|HTTPS bearer token| edge[Ingress and rate limits]
    web -->|Delegated bearer token| edge
    edge --> api[FastAPI API process]
    browser <-->|OIDC redirects| iam[Keycloak]
    mobile <-->|OIDC system browser| iam
    web <-->|OIDC confidential client| iam
    api -->|Token and assurance checks| iam
    api --> db[(PostgreSQL and PostGIS)]
    worker[Python worker process] <-->|Durable jobs and domain state| db
    api --> objects[(Private S3-compatible storage)]
    worker --> objects
    worker --> scan[Isolated scanner and document renderer]
    worker --> signer[Controlled certificate signing boundary]
    worker -->|Authenticated approved proof requests| adapter[Node TypeScript Fabric adapter]
    adapter <-->|Gateway gRPC over TLS| fabric[Fabric peers and ordering service]
    worker --> notify[Enabled delivery adapters]
    api --> telemetry[OpenTelemetry collector]
    worker --> telemetry
    adapter --> telemetry
    telemetry --> observe[Metrics, logs and operational dashboards]
```

## Runtime responsibilities

| Runtime | Responsibility | Data/access ownership | Scaling and failure boundary |
| --- | --- | --- | --- |
| Next.js web | Responsive officer/citizen/public UI, server-side browser session handling and API composition | Opaque secure cookie and server-side encrypted token/session association; no direct domain-table access | Stateless page/API tier except shared server session store; never caches private pages in shared/CDN caches |
| React Native mobile | Role-specific UI, assigned offline work, GPS/camera/QR, encrypted cache and queue | Scoped local evidence, device keys and OIDC credentials under OS protection | Runs without network for authorized cached work; sync uses API only |
| Ingress | TLS, request bounds, routing, abuse controls and secure headers | No legal rules or private registry persistence | Reject overload safely; private administrative routes are not internet exposed |
| FastAPI API | Validation, current policy/authorization, domain use cases and transactional orchestration | Operational data via module-owned repositories and a unit of work | Scale with stateless replicas; correctness comes from database coordination, not process memory |
| Python workers | Durable outbox/jobs: uploads, certificate preparation, proof submission, reports and notifications | Same domain/use-case code as API with narrower execution grants | Independently provision concurrency/resource limits; at-least-once execution, not exactly-once delivery |
| PostgreSQL/PostGIS | Operational records, spatial/history data, registry grants, audit, job intents and cursors | Authoritative current operational state; separate logical ownership for IAM/session data where colocated | Commit-critical reads use primary; backup and standby do not imply zero data loss |
| Private S3-compatible store | Immutable versioned documents, photographs, certificates and approved map packs | Binary objects, object version IDs, quarantine/accepted separation and provider encryption | Object outage prevents finalize/release; compatible product must pass D-17 capability/support review |
| Keycloak | Authentication, MFA, session lifecycle and identity federation if later authorized | Identity credentials and IAM policy; not land-right authority | Failed current-assurance checks block sensitive mutations; supported cached public verification is independent |
| Fabric adapter | Narrow submit/query/receipt API using a supported Gateway client | Organization service identity and transaction attempt metadata; no citizen evidence store | Isolated SDK dependency and key boundary; no domain approval logic or public ingress |
| Scanner/renderer/signer | Process untrusted files, render bounded approved templates and sign approved versions | Restricted temporary files; signer has separate key custody | Scan/render sandbox has no unrestricted network or signing-key access |
| Observability | Collect redacted logs/metrics/traces and route alerts | Restricted telemetry; separate protected audit evidence | Telemetry failure is alerted; must not cause sensitive data to spill into fallback logs |

## Architectural choices

API and workers are deployables from one modular-monolith codebase and share one coordinated migration stream. The Node adapter is a technical boundary for Fabric client compatibility, not a second ownership service. Go, Node and Java Gateway client options are documented by Fabric; Node/TypeScript fits the existing TypeScript skills and client ecosystem. [Fabric Gateway](https://hyperledger-fabric.readthedocs.io/en/latest/gateway.html).

Use a PostgreSQL-backed outbox/job scheduler initially. Each worker claims a short lease, performs external work outside the database transaction, then records the result with version/lease checks. Leases can expire, so all jobs must tolerate duplicate execution and uncertain external success. No Kafka, general workflow server, service mesh or mandatory Redis is introduced for the pilot. Add a broker only after measured need, keeping the database outbox as the durable source.

The browser session layer holds tokens server-side and forwards delegated access; it does not become a trusted source of role headers. Store shared sessions in an isolated persistence namespace with encryption and separate permissions. Mobile uses a public OIDC client and system-browser authorization-code/PKCE. API validates both paths identically at the domain boundary.

Select OpenTelemetry instrumentation with a collector, Prometheus metrics, Grafana dashboards and a centralized log backend such as Loki, subject to deployment/support validation. Audit evidence has independent retention and integrity controls rather than relying on general debug logs. OpenTelemetry separates trace, metric and log signals, which informs the collection boundaries. [OpenTelemetry signals](https://opentelemetry.io/docs/concepts/signals/).

## Interface and deployment constraints

HTTPS protects client and service calls; internal service identities and restrictive network policies protect adapter/signing/storage access. Peers/orderers use their required Fabric TLS and membership controls. Clients never receive Fabric enrollment keys. The web runtime never uses a privileged backend service token to impersonate arbitrary users.

Persist no sole copy of critical jobs, approvals or upload mappings in an API pod. Keep static resources cacheable, private data uncached across users and public verification outcomes freshly composed from current registry state. Map data licensing and institutional hosts remain unresolved prerequisites, not default internet services.

Detailed message contracts are in [contracts and ownership](contracts-and-data-ownership.md); environment placement is in [deployment](deployment-architecture.md). No runtime is provisioned in this phase.
