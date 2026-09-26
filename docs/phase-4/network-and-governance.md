# Network topology and governance

Version 1.0, 2026-09-23. [Phase 4 index](README.md). Engineering choices below apply to synthetic development; the candidate pilot depends on D-07/D-08/D-12 and institutional approval.

## Organizations and topology

| Symbolic role | MSP | Responsibility / custody |
| --- | --- | --- |
| RegistryOrg | RegistryMSP | Registry-side peer, Gateway client, organization admin and enrollment authority |
| PilotDistrictOrg | PilotDistrictMSP | District-side peer, Gateway client, organization admin and enrollment authority |
| OrdererOrg | OrdererMSP | Ordering infrastructure, signing identities and operational administration; no third legal approval role |
| Administrative TLS issuer | No channel MSP | Issues only orderer administration client TLS credentials; distinct trust root |

Actual organizations, named custodians, jurisdiction and authority have not been supplied. D-12 remains open. A developer controlling every CA can impersonate every local organization; this configuration cannot demonstrate institutional independence.

```mermaid
flowchart LR
    Tools[Local administrative tools] --> CA1[Registry CA]
    Tools --> CA2[District CA]
    Tools --> CA3[Ordering CA]
    Tools --> CA4[Administrative TLS CA]
    Tools -->|mutual TLS participation API| O[One development Raft orderer]
    G[Future internal Gateway adapter] --> R[Registry peer / LevelDB]
    G --> D[District peer / LevelDB]
    R -->|TLS block delivery| O
    D -->|TLS block delivery| O
    R ---|registry-proof channel| D
```

| Concern | Delivered development profile | Candidate pilot, not provisioned |
| --- | --- | --- |
| Peers | One per application organization | At least two per organization, with separate disks/hosts and suitable independent administration |
| Ordering | One Raft consenter, quorum one | Three consenters across three failure domains, quorum two; one node can fail while a majority remains |
| Organizations | Separate synthetic MSPs under one operator | Validated application participants; ordering operator and change signers appointed separately |
| CAs | One enrollment/TLS CA per MSP plus administrative TLS CA; software keys, individual SQLite files | Offline roots and controlled online intermediates; separated enrollment/TLS/admin issuance and custody, HSM assessment, supported CA database and tested backups |
| Exposure | Peer/orderer loopback ports through a separate access bridge; CAs solely on the internal network; admin API unpublished and protected by dedicated mutual TLS | Private routed network, authenticated operations access, firewall rules and monitored ingress |
| Resources | Planning estimate: 4 CPU cores, 8 GB Docker memory and 20 GB available disk for synthetic experiments | Size from D-06 workload, block growth, chaincode measurements and retained backup copies; no cost or SLA is approved |
| Failure | Host, disk or orderer loss stops all anchoring | One ordering-node failure tolerated; complete loss of either endorsing organization still stops writes |

Three processes on one host do not create three failure domains. Raft addresses crash failures, not malicious-majority ordering. Keep a majority available during replacement and reconfiguration; never change multiple consenters opportunistically to overcome an outage. [Fabric Raft operations](https://hyperledger-fabric.readthedocs.io/en/release-2.5/raft_configuration.html).

Pilot cost ownership must include hosts/storage, redundant connectivity and power, CA/HSM administration, patching, monitoring, backup retention/restore rehearsals, security response, training and independent personnel. No cloud procurement, national footprint, institutional agreement or funded recovery target is assumed.

## Versions and peer structure

| Component | Reviewed choice | Evidence / acceptance limit |
| --- | --- | --- |
| Fabric peers/orderer/tools | 2.5.16, Linux amd64 | Pinned release and binary SHA-256 in [versions.json](../../blockchain/network/dev/versions.json); actual execution evidence and remaining gates in the [handoff](traceability-and-handoff.md) |
| Fabric CA | 1.5.22 | Synthetic enrollment and CA TLS checks pass; rotation/revocation acceptance remains pending |
| State database | GoLevelDB | Exact-key proof/stream/certificate lookups; no CouchDB image or rich-query requirement |
| Channel / orderer capabilities | V2_0 / V2_0 | Explicit profile capabilities |
| Application capability | V2_5 | All peers must support it; this does not enable private evidence storage |
| Gateway SDK candidate | @hyperledger/fabric-gateway 1.12.1 | Published release requires Node >=22.12.0; not installed |
| Chaincode SDK candidate | fabric-contract-api / fabric-shim 2.5.8 | Published Node chaincode release uses Node 22; not installed |
| Future common runtime baseline | Supported Node 22 patch satisfying Gateway minimum | Pin exact patch, image digest, TypeScript/compiler and dependency lockfile at build acceptance; local fixture execution used Node 24.20.0 |

Fabric 2.5 is the documented LTS line; the selected patch avoids adopting a new major merely because it is newer. The tools image obtains published, hash-checked binaries instead of the deprecated fabric-tools image. [Fabric LTS guidance](https://hyperledger-fabric.readthedocs.io/en/release-2.5/whatsnew.html), [Fabric 2.5.16 release](https://github.com/hyperledger/fabric/releases/tag/v2.5.16), [CA 1.5.22 release](https://github.com/hyperledger/fabric-ca/releases/tag/v1.5.22).

Gateway and chaincode package versions are separate from the Fabric node version. Do not install versions inferred from the upstream main branch: it can describe unreleased code. The selected published candidates still need a joint build/runtime test before integration. [Gateway 1.12.1 manifest](https://github.com/hyperledger/fabric-gateway/blob/v1.12.1/node/package.json), [Node chaincode 2.5.8 release](https://github.com/hyperledger/fabric-chaincode-node/releases/tag/v2.5.8), [Node release support](https://nodejs.org/en/about/previous-releases).

Peers receive blocks directly from the orderer. Each peer runs the built-in Gateway endpoint; the future adapter selects an organization-local peer and uses that organization's submitting identity. It must discover/endorse through both organizations. The development host endpoints are `localhost:7051` and `localhost:9051`, with peer TLS certificate host overrides `peer0.registry` and `peer0.district` where required; internal endpoints use those DNS names on port 7051. There is no separately deployed Gateway service in this phase.

Persistent peer and orderer ledgers use distinct named volumes. Each node mounts only its identity and needed public trust, read-only. Operations listeners bind inside each container to loopback; they are not a deployed monitoring solution. Pilot monitoring needs authenticated collection and approved alert owners. Recovery belongs to each organization; recreating a container must reuse its matching credentials and ledger.

The development ordering profile uses a 2-second batch timeout, 10 messages per batch, a 1 MiB absolute maximum and a 512 KiB preferred batch size. These are bounded lab settings for small proof messages, not a latency/capacity guarantee. Measure message sizes and endorse/commit behavior before approving pilot values.

## Channel, readership and private-data strategy

Use one application channel, `registry-proof`, created through the participation API without a system channel or consortium. The profile carries each ordering organization's endpoint and explicit application ACLs. [Fabric channel participation](https://hyperledger-fabric.readthedocs.io/en/release-2.5/create_channel/create_channel_participation.html).

Application Readers accepts members of the two application MSPs; Writers accepts their admins or clients. Chaincode will additionally require the submitting client role and `dlrbvp.submit=true`. Channel-level readers include the ordering organization. Operators of participating peers/orderers can access the channel's blocks, transaction metadata, identities and timing; a business query restriction cannot erase that visibility. Public users receive only the reviewed application projection, never channel membership or direct peer access.

The [public proof schema](../../blockchain/contracts/proof-schema-v1.public.schema.json) is a closed proposed allowlist. Full opaque references, event names, dependency links, ordering, certificate lifecycle and commitments still reveal relationships. Privacy approval under D-09/D-10/LV-07 is required before any real-data anchoring. Do not put human names into Fabric certificate subjects or use a citizen's identity as the transaction signer.

No private-data collection is configured. No private document, personal data, survey geometry, signature, raw document hash, nonce or private preimage goes into proposal arguments, transient maps, chaincode events or logs. Private collections would distribute private values to selected peers and retain public hashes; they do not substitute for approved off-chain evidence custody. A new collection/channel requires an ADR covering readership, hashes/metadata, retention, backup and migration. **LEGAL VALIDATION REQUIRED** for disclosure and retention.

## Endorsement and configuration governance

| Scope | Delivered policy / approval |
| --- | --- |
| Application transaction endorsement | AND(RegistryMSP.peer, PilotDistrictMSP.peer) |
| Lifecycle endorsement | The same explicit AND; both organizations must approve matching definitions and supply endorsements |
| Application group administration | ALL Admins across application organizations |
| Channel root administration | RegistryMSP.admin AND PilotDistrictMSP.admin AND OrdererMSP.admin |
| Ordering group administration | The same three-admin signature rule for ordering configuration changes |
| Individual organization's MSP/policies/endpoints | Its own Admins policy under Fabric's generated mod_policy hierarchy; custody changes require organizational review |
| Orderer local participation API | Dedicated administrative TLS root; transport authorization is distinct from signing a channel configuration update |

The root policy is not a blanket override of every child mod_policy. Each organization can administer its own group; decoded genesis/config-update inspection must confirm the exact paths and required signatures. The development bootstrap only creates and joins the channel. It does not sign subsequent configuration changes, approve chaincode or perform upgrades automatically.

For the future `registry-proof-contracts` definition, specify the same AND endorsement explicitly. Both organizations review source, reproducible package contents, package hashes, schema/event compatibility and migration evidence. Increment the definition sequence for upgrades; preserve historical state readers. A replacement implementation must pass deterministic and adverse-case tests before collecting lifecycle approvals. [Fabric lifecycle process](https://hyperledger-fabric.readthedocs.io/en/release-2.5/deploy_chaincode.html).

Loss of an endorser or ordering quorum leaves durable intents pending. Do not downgrade AND to OR, bypass publication guards, or submit proofs through an unapproved organization. Restoring service and reconciling exact attempts is the recovery path.
