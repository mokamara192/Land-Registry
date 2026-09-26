# Deployment architecture

Phase 2, version 1.0, 2026-09-22. [Package index](README.md). Decisions: ADR-005, ADR-011, ADR-012. The topology below is a design candidate, not deployed infrastructure or an approved availability commitment.

## Environments and placement

| Environment | Intended placement and data | Required separation |
| --- | --- | --- |
| Local | Docker Compose dependencies and application runtimes when implementation begins; synthetic data; development Fabric profile | Local secrets and ephemeral test identities; never copied production keys |
| Development | Shared integration namespace/host with synthetic fixtures | Separate IAM realm/clients, database credentials, buckets and Fabric channel/network material |
| Testing | Reproducible isolated runs, adverse fixtures, native-device tests and restore exercises | Resettable test resources only; no destructive action against shared production data |
| Staging | Production-shaped deployment/configuration and recovery rehearsal | Independent keys, signing certificates and labeled documents with no legal effect |
| Production pilot | Approved hosting jurisdiction and operators; controlled authorized case types | Distinct accounts/network/storage/keys, audited operator access and change process |

Recommend a supported managed Kubernetes platform for application workloads if hosting jurisdiction, funding and operational ownership permit it; otherwise a supported institution-operated platform must demonstrate equivalent controls. Do not silently deploy a single-host Compose stack as the production HA design. D-07/D-08/D-18 remain open and may require a documented topology revision before launch.

```mermaid
flowchart TB
    users[Browsers and Android devices] --> edge[Public TLS ingress]
    users --> idedge[Restricted identity entry point]
    subgraph appnet[Application network]
        edge --> web[Web replicas]
        edge --> api[API replicas]
        web --> api
        worker[Workers with bounded concurrency] --> gateway[Internal Fabric adapter]
        worker --> scan[Isolated processing jobs]
    end
    idedge --> iam[Keycloak runtime]
    subgraph datanet[Private data and key network]
        db[(PostgreSQL PostGIS primary and standby)]
        objects[(Supported private object service)]
        custody[Key and signing custody]
        backups[(Separate encrypted recovery storage)]
    end
    api --> db
    worker --> db
    api --> objects
    worker --> objects
    worker --> custody
    db --> backups
    objects --> backups
    custody -->|Approved recovery material| backups
    gateway --> orgs[Organization-operated Fabric peer and orderer networks]
    operators[Authorized operators] --> admin[Private administration access with MFA]
    admin --> appnet
    admin --> datanet
    monitoring[Restricted monitoring and audit collection] --> appnet
```

Identity persistence is separate logical ownership even if the pilot initially shares a managed PostgreSQL service. Place authoritative registry storage, Fabric nodes and signing custody in their approved administrative boundaries. A shared cloud account for every organization cannot be described as independent governance.

## Pilot redundancy and capacity candidate

Plan two replicas of web/API/identity where supported, bounded workers and a PostgreSQL primary/standby across independent failure domains, with tested fencing/failover. Use a supported replicated object service and independent recovery storage. Fabric needs its own quorum/endorsement availability design; see its architecture. These counts are an engineering starting point, not measured capacity or a contractual minimum.

Size through Phase 1 T-01–T-03: 10,000 parcels, 50 concurrent users and stated geometry complexity. Capture database I/O, spatial query time, worker backlog, queue age, certificate processing, attachment volume and network cost. Start with bounded connection pools and job concurrency. Protect interactive work from render/scan/report loads. Record the actual bill of materials and cost before approval; no exact CPU/RAM/storage size is justified without measurements.

The proposed 99.5% availability, one-hour RPO and eight-hour RTO remain T-07/T-08 proposals. Replication is not backup; failover can lose work under asynchronous replication, and split-brain protection is mandatory. The recovery point is the consistent intersection of database, object, proof and required key material.

## Configuration, delivery and secrets

Use reviewed environment configuration, secret references and immutable container image digests. Produce lockfiles, dependency/license inventory and image provenance when implementation begins. GitHub Actions will lint/test/build/scan artifacts; promotion must reuse tested artifacts and record release/migration evidence. No pipeline or credentials are created here.

Separate build, deploy, database-migration, routine operation and key-custody privileges. Keep secrets outside source, image layers and logs; mount/inject them through the selected managed secret facility. Use private administrative endpoints, authenticated internal calls, constrained egress and explicit ingress allowlists. Encrypt provider storage and application-sensitive fields under a reviewed custody model; rotation must not invalidate historical verification keys.

For database changes use expand/contract compatibility and backup/restore rehearsal; prefer roll-forward correction where a rollback would lose authoritative events. Schema and chaincode upgrade compatibility must be coordinated with API/mobile contract support windows. No production migration command is prescribed before Phase 3 design.

## Observability and incident operation

Collect correlated redacted API/worker/adapter traces, operational logs and metrics. Alert on failed login patterns, permission anomalies, upload quarantine/scan failures, oldest pending event, invalid commits, sync conflicts, certificate integrity failure, database/storage exhaustion, backup lag and restore-test failure. Do not use parcel IDs or citizen identities as high-cardinality metric labels.

Distinguish liveness from readiness and degraded capabilities. A Fabric outage does not make the API process dead; its verification/issuance capabilities report pending or unavailable. A healthy HTTP endpoint does not prove a legally valid record. Record named on-call responsibility, alert routing and runbooks before the pilot.

## Backup and disaster recovery sequence

1. Back up PostgreSQL with encrypted base backups and continuous WAL retention suitable for the funded RPO; test restoration and failover. Keep an immutable manifest linking required object versions, evidence hashes, schema versions and ledger watermarks.
2. Replicate/version private evidence objects and protect recovery copies from routine operator deletion. Back up configuration, IAM state, trust roots and recoverable signing/service-key material under approved separate custody; some keys may require re-enrollment rather than export.
3. On failure, fence old writers and disable legal completion/public verified publication until a consistent recovery point is established. Restore data and required objects/keys in isolation and verify manifests and integrity.
4. Recover Fabric from authorized surviving peers/backups with membership and channel continuity. Never “repair” divergence by wiping the ledger or reissuing duplicate registry events.
5. Reconcile ledger receipts against restored outbox/intents. A ledger proof newer than recoverable off-chain evidence is an incident: recover the original evidence or keep affected operations unavailable; hashes cannot reconstruct missing personal records.
6. Revoke exposed credentials, verify current rights/certificate status, measure lost acknowledged server work and RTO, execute acceptance journeys, and reopen only assessed capabilities through the incident authority.

Exercise AC-35 before pilot and after material changes. A successful database restore alone does not satisfy NF-08. Geographic redundancy and cross-border copies require approved jurisdiction and lawful transfer policy, not an assumed country rule.
