# Identity, CA operations and recovery

Version 1.0, 2026-09-23. [Index](README.md). This defines development mechanisms and required pilot controls; it does not appoint custodians or approve legal signatures.

## Enrollment and custody

The [CA template](../../blockchain/network/dev/ca-template.json) enables TLS and explicit ECDSA/SHA-256 software key configuration. At first authorized `up`, the host helper writes one generated CA configuration per synthetic issuer, each with a fresh 32-byte random bootstrap secret. Secrets are written directly to ignored files, never embedded in Compose environment variables or command arguments. TLS server trust is established from the locally mounted `ca-cert.pem` issuer of the generated `tls-cert.pem` server certificate, with certificate-chain and hostname verification enabled. [CA configuration reference](https://hyperledger-fabric-ca.readthedocs.io/en/latest/serverconfig.html).

The [container helper](../../blockchain/network/dev/scripts/container.py) enrolls registrars, registers node/admin/client identities and requests enrollment and TLS certificates. NodeOU configurations distinguish client, peer, admin and orderer roles. Organization MSP directories contain public trust and NodeOU configuration only. Application admins, Gateway clients, node signing keys, TLS keys and registrars have separate directories; peer/orderer mounts never include registrar or organization-admin keys. [CA client configuration](https://hyperledger-fabric-ca.readthedocs.io/en/latest/clientconfig.html).

| Identity class | Development use | Pilot custody requirement |
| --- | --- | --- |
| CA bootstrap registrar | Generates this organization's synthetic identities; no use as an application account | Named restricted enrollment operator, offline root governance, audited issuance |
| Organization admin | Channel/lifecycle administration, with NodeOU admin role | Separate from service submitters and human legal approvers; controlled signing process |
| Peer / orderer enrollment identity | Node signing and MSP membership | Protected node-specific key; hardware-backed custody assessed under D-12 |
| Node TLS identity | Server authentication; Raft transport as configured | Separate renewal tracking and hostnames; private key access restricted to its node |
| Gateway client | Client identity carrying `dlrbvp.submit=true`; no backend is connected yet | Narrow service account, organization-scoped credentials, current application authorization |
| Orderer admin TLS client | Access to participation API, from the fourth CA | Dedicated admin issuer/access boundary; never ordinary peer or Gateway credentials |

Development combines enrollment and node TLS issuance within each MSP CA; administrative TLS is separated. CA SQLite and software keys are development conveniences. The pilot must approve root/intermediate hierarchy, issuer separation, host controls, HSM feasibility, backup escrow and independent custody. File permissions alone do not protect secrets from a Docker daemon administrator or the local tools container.

Generated signing/TLS certificates request a one-year development lifetime, and CA certificates a ten-year development lifetime. These are explicit local test settings, not accepted institutional certificate validity or a production rotation schedule. Human evidence signatures remain in the off-chain signing design; a Fabric enrollment certificate does not prove legal mandate. **LEGAL VALIDATION REQUIRED** under D-11/LV-06.

## Revocation and rotation

1. Revoke application authority locally and stop affected submitters first. Preserve operational adverse status even while Fabric is unavailable.
2. Identify affected certificate serial/AKI, issuer, role, channels, endpoints, service identities and attempts. Preserve an incident record without copying private keys into tickets or logs.
3. Use the responsible CA's revocation/CRL facilities. CA revocation alone does not update every channel MSP. Review and submit the CRL through the affected organization's channel MSP configuration, and distribute required local MSP updates; verify rejected use of the compromised enrollment identity after the committed update.
4. For TLS compromise, remove access and replace certificates/trust under a reviewed procedure. Do not assume enrollment CRLs automatically reject every TLS connection. Administrative CA separation narrows transport access; rotate that issuer or trust set when its boundary is compromised.
5. Enroll fresh keys using the issuer's controlled process. Verify SANs, chain, NodeOU, usage, expiry and expected attributes before rollout. Preserve old public certificates and verification history according to approved retention; restrict any retained private material.
6. Rotate peers one at a time. For Raft TLS certificates, update the relevant channel consenter certificate configuration and node material in the documented order while retaining quorum. Rotation/revocation tests and independent sign-off are pilot gates. [Fabric Raft certificate operations](https://hyperledger-fabric.readthedocs.io/en/release-2.5/raft_configuration.html).

The local helper deliberately refuses changed persisted material. It is a bootstrap tool, not a CA-rotation or config-update manager. An upgrade/rotation procedure must reconcile the original material manifest with the authorized new artifacts; deleting a preservation marker to make a failed check disappear is not acceptance evidence.

## Recovery and observation

| Failure | Required behavior / evidence |
| --- | --- |
| Peer unavailable | Retain pending intents; restore peer with matching MSP/TLS material and ledger; compare channel, height and block hashes before relying on it |
| Entire endorsing organization unavailable | Writes remain pending; no policy weakening; resume only after organizational service and trust recover |
| Orderer / quorum unavailable | Stop confirmation claims; recover matching ordering identity, WAL/snapshot/block storage and consenters; never create a new genesis against old ledgers |
| CA unavailable | Existing unexpired members may continue; enrollment, revocation and renewal operations are impaired and require explicit incident handling |
| Gateway timeout | Keep attempt/transaction identifiers; look up validation status and immutable event before deciding whether to retry |
| Invalid / MVCC transaction | Do not mark confirmed; examine stream/dependency and immutable intent, then retry only the same authorized event where valid |
| Disk full / interrupted bootstrap | Preserve every artifact; diagnose capacity and partial stage; no cleanup that removes keys or volumes |
| Restored operational database | Reconcile all logical event/attempt/confirmation records with ledger and exact private evidence; a ledger ahead of the restore is not a reason to rewrite history |
| Lost private evidence or nonce | Do not claim reproducible proof verification; investigate recovery from protected versions/backups and report the confidence limit |

For the local profile, stop processes before taking consistent copies of `.runtime` and all three ledger volumes. Store the original channel genesis, configuration/material fingerprints, CA databases and keys, enrollment/TLS credentials and block stores together in a restricted, encrypted development backup. A raw copy of a running SQLite/LevelDB store is not an established backup method. The helper offers no destructive reset or volume-removal command.

For the pilot, produce separately controlled backup manifests containing channel/configuration sequence, genesis identity, block heights/hashes, peer/orderer checkpoints, CA trust, software/package versions, operational database checkpoint and immutable object/signature/nonce references. Rehearse restoring the set into an isolated environment and reconciling divergent attempts before public release resumes. D-08 owns funded RPO/RTO; no duration is approved here.

Observe peer height/lag, ordering quorum, endorsement failures, invalid commits, age of pending intents, CA/identity expiry, disk growth and recovery status. Avoid proposal payloads, credentials, private preimages and personal data in telemetry. Thresholds and escalation owners require D-06/D-08/D-12. Development loopback operations listeners and disabled metrics do not constitute implemented pilot monitoring.
