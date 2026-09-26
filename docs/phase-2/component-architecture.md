# Component architecture

Phase 2, version 1.0, 2026-09-22. [Package index](README.md). Decisions: ADR-001–ADR-004, ADR-006, ADR-008, ADR-009. This design refines Phase 1 WF-01–WF-12 and preserves its legal, certificate and proof distinctions.

## Dependency direction

```mermaid
flowchart TD
    transport[REST routes and worker entry points] --> validation[Typed input and identity context]
    validation --> usecases[Application use cases and unit of work]
    usecases --> policy[Authorization and versioned workflow guards]
    usecases --> domain[Domain state and invariants]
    usecases --> ports[Repository and external-service ports]
    ports --> storage[PostgreSQL PostGIS and object adapters]
    ports --> integrations[Identity, signer and Fabric adapters]
    usecases --> audit[Audit and durable event intent]
    audit --> storage
```

Framework request types, storage SDKs and ledger clients stay outside domain policy. Use dependency injection at the application boundary. A repository encapsulates its domain's query/write behavior; avoid a universal CRUD abstraction that can bypass workflow or temporal constraints. Application orchestration calls module interfaces, not another module's tables directly.

## Module ownership

| Component | Owns and exposes | Mutation boundary |
| --- | --- | --- |
| CMP-01 Identity and access | External account mapping, local authority/grants, assignments, assurance/revocation context, consented session links | Independently reviewed grant changes and scoped access decisions; never legal ownership by account role |
| CMP-02 Applications and policy | Application versions, tasks, notices/objections, review/approval evidence and workflow-policy versions | Case transition commands with expected version and evidence digest |
| CMP-03 Parcels and GIS | Stable parcel identity, accepted boundary versions, CRS/transformation provenance, validated spatial relationships | Final official geometry mutations share the cadastral coordination protocol |
| CMP-04 Surveys and sync | Assignments, observation/evidence manifests, signatures, local/server version mapping, receipt/conflict records | Intake finalizes a complete version; acceptance is a separate qualified decision |
| CMP-05 Parties, rights and transfers | Persons/organizations/collective representation, rights sets, holder interests and temporal succession | Registration/transfer/correction command orchestrates affected interests atomically |
| CMP-06 Restrictions and disputes | Restriction/encumbrance/caveat assessment, active intervals, private dispute intake/referral/decisions | Hold activation/release shares parcel locking with transfers; resolution alone does not release a hold |
| CMP-07 Documents | Upload sessions, object versions, quarantine/scanning, raw fingerprints, evidence manifests and retention/legal holds | Availability only after validated immutable object linkage; replacements append versions |
| CMP-08 Certificates and verification | Issuance versions, signing/anchor eligibility, lifecycle and approved public projection | Publication/revocation/supersession use the same affected-parcel/version guards as rights changes |
| CMP-09 Proofs and reconciliation | Approved commitment envelope, outbox anchor intent, transaction attempts, confirmed receipts and cursor/watermark | Record validated outcomes; retry cannot edit original evidence or claim unproven confirmation |
| CMP-10 Audit | Attributable critical decision/access trail and protected export/checkpoint evidence | Append with operational commit; dedicated read/export policies; no ordinary edit/delete interface |
| CMP-11 Notifications and reports | Minimal recipient views, preferences, delivery attempts, scoped aggregates/export jobs | Derive from committed events; reauthorize output at execution/retrieval |
| CMP-12 Administration and operations | Reviewed reference/configuration activation, health/alerts, operational job controls | No direct mutation of another module's legally significant state; use its authorized command |

Concepts such as Sale, Lease, Mortgage and Payment remain in the owning rights/restriction/integration boundaries; their future lifecycle does not require a service now. Split User/account from Person/Organization and representation. Preserve all master entity names through Phase 3 mapping; table names/cardinalities are not assigned here.

## Commit protocol and concurrency

Choose short PostgreSQL READ COMMITTED transactions with explicit coordination for the pilot. Serialize final accepted-boundary mutations using one exclusive transaction-scoped registry-wide advisory mutex. This deliberately trades cadastral write throughput for a clear no-phantom-conflict boundary. Draft capture, reads and field work do not take it.

All mutations affecting a parcel's rights, restrictions, accepted boundary or issued certificate status acquire its common parcel coordination row with SELECT FOR UPDATE. This is an exclusive writer-coordination lock, not PostgreSQL FOR SHARE. Restriction insertion must acquire the parent parcel lock even when no restriction row yet exists. Merely locking found child rows cannot protect against a concurrently inserted hold or polygon.

Define one lock order for every command: cadastral mutex if needed; all affected principal/grant-version coordination rows in stable order; parcel aggregate rows in UUID order; case/issuance rows in stable order. Use stable parent coordination rows with SELECT FOR UPDATE so new grants or assignments cannot bypass an existing-row check. Commands must not discover a need for an earlier lock after taking later locks; restart instead. Revocation paths use the same principal coordination protocol, and multiple-parcel operations lock all affected parcels.

After obtaining locks, read current authority, evidence versions, temporal rights/holds and applicable policy; perform final GIS checks against the current candidate set where relevant; then mutate affected records, append historical/audit evidence and persist outbox intents in one commit. Run the conflict query as a separate statement after acquiring the geometry mutex so READ COMMITTED sees the preceding writer's committed geometry. Changing the isolation level requires reviewing this snapshot assumption. Preserve original decision evidence separately from worker identity. Stale input or contradictory consent invalidates the command; never retry it automatically as a new approval.

The chosen lock ordering and shared-write protocol are application design obligations, supported by database permissions and Phase 3 constraints. PostgreSQL row/advisory locks provide coordination primitives; they do not automatically make all application code follow the protocol. [PostgreSQL explicit locking](https://www.postgresql.org/docs/current/explicit-locking.html).

Do not hold locks across object uploads, signing, IAM calls or Fabric network waits. Obtain external assurance/evidence beforehand, enforce its allowed freshness inside the short transaction and recheck local grant versions. Registry-initiated revocation linearizes at the local deny/grant-version commit; out-of-band IAM changes have a separately tested observation bound. See [security](security-architecture.md).

## Transfer and certificate sequence

```mermaid
sequenceDiagram
    participant A as Authorized approver
    participant API as Transfer use case
    participant DB as Operational database
    participant W as Worker
    participant F as Fabric adapter
    A->>API: Complete approved transfer with expected versions
    API->>DB: Lock and reread rights, holds, grants and approvals
    alt Guards pass
        API->>DB: Close affected interests and create successors
        API->>DB: Supersede affected certificates, append history, audit and intents
        DB-->>API: Atomic commit
        API-->>A: Completed operational event and explicit pending proofs
        W->>DB: Claim committed intent
        W->>F: Submit approved commitment
        F-->>W: Validated receipt or uncertain outcome
        W->>DB: Record result or reconciliation task
    else Stale version or restriction
        API-->>A: Conflict or eligibility hold; no partial rights change
    end
```

Official legal effect still depends on LV-06. Until it is validated, no live case may assume either database commit or ledger commit alone determines legal effectiveness. If law requires pre-effect proof, preserve a pending legal-effect state and revalidate all affected guards before the effective transition; that policy-specific branch must be finalized before production.

Certificate preparation is a separate job keyed by issuance ID and rights version. Finalized signed bytes may exist before publication. Confirm their preparation proof before a guarded transaction records the issued lifecycle and `CertificateIssued` intent with publication withheld. Confirm that lifecycle event before a second guarded transaction permits publication; the publication marker creates no second issuance event. Each transaction re-locks the same parcel/issuance aggregate and rechecks current rights, authority, lifecycle, signature/object integrity and its prerequisite commitments. A transfer winning the lock invalidates preparation or supersedes the issued record; a later worker cannot revive it. The complete ordering is in [the event contract](contracts-and-data-ownership.md#event-envelope-and-vocabulary).

## Evidence and asynchronous consistency

Upload sessions stage immutable bytes in a private quarantine namespace. After scanning and digest verification, finalize object-version linkage in PostgreSQL; only finalized AVAILABLE versions satisfy a case manifest. Unreferenced or interrupted objects have a recoverable cleanup disposition, respecting holds and upload leases. Storage and database do not share an atomic transaction.

Outbox consumers use durable attempt/lease/result records. A process crash after external success requires reconciliation before another effect. Preserve per-aggregate event ordering; a later certificate proof waits for its required predecessors. Consumers record processed event IDs or equivalent unique outcomes. Bound retries and alert permanent rejection; exhausted jobs remain recoverable rather than silently disappearing.

Normal search/report projections may be derived and eventually refreshed, but authorization, transfer eligibility and public current certificate status read authoritative current state. Projections never become an alternate legal truth or authorization cache. Requirements and scenarios: REQ-1.02–REQ-1.09, REQ-1.12, REQ-1.16/17; AC-05, AC-12–AC-19, AC-24/25, AC-30–AC-33, CP-03/10/13/14/18.
