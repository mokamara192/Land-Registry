# SL-DLRBVP — System boundaries and interfaces

Phase 1, version 1.0, 2026-09-22. Parent: [SRS](software-requirements-specification.md). This is a requirements boundary, not a component/deployment design or an implemented API catalogue.

## Responsibility boundary

The platform receives evidence, validates technical consistency, coordinates reviewed procedures and records authorized decisions, rights versions and proofs. Legally competent institutions determine entitlement, acceptable evidence, survey standards, notice/consent obligations, dispute outcomes and certificate effect. Neither blockchain, an identity provider, an administrator account nor an automated spatial check replaces those powers.

MVP internal responsibilities: web/mobile interfaces; authorized API/workflows; operational/spatial records; private document lifecycle; identity integration; audit; durable jobs; permissioned proofs; basic holds/referrals; certificate verification; notifications and operational reporting. Detailed institutional lending, legal proceedings, national expansion and mass legacy conversion are deferred.

The project sponsor must appoint the legal controller/custodian, system owner, operating entities, processors and disclosure authorities. This package does not adopt the prior draft's unverified named-ministry assignment. See LV-01/LV-07 and D-02/D-07/D-10.

## Information classification

| Class | Examples | Boundary / minimum controls |
| --- | --- | --- |
| Approved public | Allowlisted verification outcome and explicitly permitted identifiers/status/map layer | Dedicated projection, query limits, freshness and no joins exposing private fields |
| Registry confidential | Applications, rights-holder links, case/consent evidence, exact restricted boundaries | Authenticated purpose, district/assignment/party controls, encryption and audit |
| Highly sensitive evidence | Identity documents/numbers, signatures, private addresses, family/dispute/financial details | Narrow need-to-know, minimized copies, protected keys, controlled retention and exports |
| Operational restricted | Audit events, logs, alerts, configurations, job/ledger receipts | Scoped operator/auditor access; no raw private payloads, credentials or public diagnostic leakage |
| Secret/key material | Session secrets, service credentials, signing and recovery keys | Separate custody/rotation/revocation; never ordinary logs, public responses, version control or ledger payloads |
| Approved ledger commitment | Versioned opaque reference, necessary event metadata and privacy-reviewed commitment | Permissioned governance, schema/allowlist validation, metadata/linkability assessment |

Document/evidence payloads and personal identity data remain off-chain. Public is an approved disclosure class, not the default for every registered record. Retention follows LV-07 rather than a blanket promise that all personal content must exist forever.

## Candidate public-field allowlist

The following is a **proposed** contract for policy validation, not permission to publish. Until LV-07 and the associated field policy are approved, use synthetic data and keep live disclosure disabled.

| Candidate field | Proposed handling |
| --- | --- |
| Verification result | Approved lifecycle/integrity/availability interpretation from WF-07 |
| Certificate reference and parcel reference | Exact requested reference plus approved related identifier only; consider linkage risk |
| Checked-at / proof freshness | Enough information to explain whether result is current; no internal diagnostics |
| Issuing authority reference and issue/status date | Only the verified publicly approved authority/date representation |
| Safe next action | Generic correction/contact/compare-issued-document instructions |
| Owner/representative names, national IDs, contacts, addresses, family details | Excluded from anonymous response |
| Private documents, signatures, download credentials and storage paths | Excluded; separate authenticated entitlement required |
| Raw ledger transactions, actor identifiers, internal notes, dispute narratives | Excluded |
| Boundaries, precise location, restriction/dispute presence and reasons | Disabled until individually approved with purpose/precision safeguards; even a boolean can disclose sensitive information |

No unrestricted owner-name public search. A QR reference is a locator, not bearer authorization to confidential data. Direct ledger metadata and raw document upload verification require separate privacy/security analysis; Phase 1 does not create an anonymous file-ingestion service.

## Interface requirements

`IF-` identifiers below name logical contracts, not fixed endpoints. Phase 2 must specify schemas, pagination/error semantics, idempotency, authentication, versioning and observability for each relevant contract.

| ID | Boundary | Required information/behavior | Failure requirement |
| --- | --- | --- | --- |
| IF-01 | Web/mobile ↔ API | Versioned REST/OpenAPI, authorized views, safe validation errors, correlation, expected-version/idempotency context on material commands | Retain unsent drafts; distinguish forbidden/stale/pending/unavailable; no client-side permission bypass |
| IF-02 | Clients/API ↔ Keycloak | OIDC/PKCE, audience/client separation, assurance, grants/session revocation policy | No new unverifiable login or sensitive write; public allowlisted verification can remain available if its own proof/freshness policy is satisfied |
| IF-03 | API ↔ PostgreSQL/PostGIS | Versioned operational/spatial records, provenance, constraints and atomic rights/history/audit/outbox requirements | No acknowledged official mutation without durable commit; restore/reconcile before claiming consistency |
| IF-04 | API/authorized uploads ↔ private object storage/scanner | Scoped upload/download, quarantine, object-version/manifest integrity and recoverable finalization | Unscanned/incomplete/corrupted evidence unavailable; preserve retry/recovery state without false submission completion |
| IF-05 | Worker/adapter ↔ Fabric | Approved versioned commitments, stable logical event identity, validation/commit receipt and query for ambiguous results | Pending/reconciliation states remain truthful; no false confirmed proof or edited retries |
| IF-06 | Field device ↔ sync intake | Scoped assignments, base versions, resumable evidence, signed manifest, idempotent acknowledgement and conflict details | Preserve local evidence; reauthorize before acceptance; never silent last-write-wins |
| IF-07 | Mapping ↔ licensed map/reference data | Declared CRS, provenance/precision, attribution, approved offline rights and viewport/resource limits | Missing basemap does not prevent durable coordinate capture; missing authoritative survey/control evidence blocks acceptance |
| IF-08 | Certificate service ↔ controlled signer | Approved template/record version, final bytes and signing evidence under custody policy | No partial/stale artifact published as issued; signing-key incidents trigger assessed suspension/revocation procedure |
| IF-09 | Notification adapter ↔ enabled provider | Approved destination, minimal event view, preferences, attempt/delivery receipt | Queue/retry with visible status; no rollback of registry transaction or assumption of delivery |
| IF-10 | Staff or future adapter ↔ identity/payment/tax/court/encumbrance sources | Source, authority, evidence reference, observed time, freshness/validity and reviewer | Only a legally approved manual fallback may satisfy a mandatory check; unavailable is not clear |
| IF-11 | Operations ↔ monitoring/backup/key custody | Scoped metrics/logs, integrity/recovery manifests, health and incident evidence | Public probes expose minimal status; restore validates a consistent set and remaining uncertainty |

Ordinary UI operations read operational views, not a fresh blockchain query every time. A cached proof does not excuse stale certificate revocation/rights data. Proof freshness and adverse-status precedence must be explicit in Phase 2.

## Trust boundaries and ownership of decisions

```mermaid
flowchart LR
    subgraph untrusted[Client and field boundary]
        public[Public browser]
        clients[Authenticated web and mobile]
        cache[Protected local field evidence]
    end
    subgraph controlled[Controlled registry boundary]
        api[Authorization and workflow enforcement]
        records[Operational records and private evidence]
        jobs[Authorized background work]
    end
    iam[Identity provider] -->|Identity and assurance| api
    public -->|Allowlisted query| api
    clients -->|Scoped commands and views| api
    cache -->|Reauthorized synchronization| api
    api --> records
    records --> jobs
    jobs -->|Approved commitments only| fabric[Permissioned ledger boundary]
    authorities[Legally competent human authorities] -->|Validated policy and decisions| api
    external[External evidence sources] -.->|Governed evidence or approved manual process| api
```

Deployment may group or separate these responsibilities; crossing a network or process boundary never removes authorization or confidentiality obligations. Internet clients cannot directly access operational storage, internal probes, signing custody or Fabric administration.

## Boundary decisions deferred to architecture

Phase 2 must decide supported Fabric Gateway integration, native mobile/secure storage build compatibility, hosted storage support, ingress/TLS topology, transaction/outbox implementation, object finalization, key custody, token revocation/freshness, proof canonicalization and reliable jobs. These decisions must satisfy the behaviors here without changing legal rules by technical convenience.

No external system, vendor account, government domain, provider contract or production dataset is assumed available. Synthetic/manual-development fixtures must be clearly labeled and must never be counted as genuine clearance evidence.
