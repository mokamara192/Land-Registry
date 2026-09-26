# Development network runbook

Version 1.1, 2026-09-23. [Index](README.md). Scope: one synthetic local network. This is not a production deployment guide. The delivered files have passed offline checks; observed runtime results and remaining acceptance gates are recorded separately in the [handoff](traceability-and-handoff.md).

## Prerequisites and files

Use Python 3.10+ and Docker Compose with a running **Linux amd64** engine. On Windows, Docker Desktop must already be configured for Linux containers and its workspace bind mount must be available. The host helper uses argument arrays and works from PowerShell; no Bash/WSL script or host Fabric installation is needed. Node is only required for the independent byte-fixture check. Validation used Python 3.14, Node 24.20.0, Docker CLI/server 29.8.0, Compose 5.5.1 and a Linux x86_64 engine; the observed runtime results and their limits are in the handoff.

All commands below run from the repository root. Review [versions](../../blockchain/network/dev/versions.json), [Compose](../../blockchain/network/dev/compose.yaml), [channel profile](../../blockchain/network/dev/configtx.yaml), [CA template](../../blockchain/network/dev/ca-template.json) and [helpers](../../blockchain/network/dev/dev.py) first. The `.yaml` files intentionally use the JSON subset of YAML: Python's standard library can inspect the same exact documents consumed by Compose/configtxgen without installing a YAML parser.

The tools image uses the pinned CA image and installs its small Python/CA-certificate tool runtime inside the image, then downloads the official Fabric archive. [The fetcher](../../blockchain/network/dev/scripts/fetch_tools.py) verifies the reviewed SHA-256 before extracting only the required regular files. The digest was obtained from the [official release asset metadata](https://api.github.com/repos/hyperledger/fabric/releases/tags/v2.5.16). The Docker image tags and OS packages are not immutable digest locks; record resolved digests, scan/provenance results and a reproducible build before pilot use. Never replace a failing checksum with an unreviewed value.

## Read-only and offline verification

These commands parse configuration and execute tests using temporary synthetic files. They do not pull images, generate real network keys, start a CA or contact a ledger.

```powershell
python blockchain/network/dev/dev.py check
python -m unittest discover -s blockchain/tests -v
node blockchain/tests/proof_vectors.mjs
```

Expected: Compose accepts the configuration, all 26 Python tests pass, and Node reports three passing vectors with mutation checks. Windows test sandboxes may need temporary-directory access; no application package installation is required. These checks do not validate configtxgen's engine interpretation, TLS enrollment, channel ACL enforcement or chaincode behavior.

Check engine readiness separately:

```powershell
python blockchain/network/dev/dev.py doctor
```

Expected: a reachable Linux amd64 Docker engine. A missing `dockerDesktopLinuxEngine` pipe means the engine is unavailable; it is not proof that the network configuration failed. Start/configure the local Docker engine, then rerun preflight. ARM64 and Windows-container profiles are not enabled by this version; do not silently substitute an unreviewed binary archive.

## Create or resume the synthetic network

This command builds/downloads the reviewed development images and tools, generates synthetic CA enrollment secrets and keys, creates Docker resources and joins the development channel. It does not install business chaincode or connect an application/database.

```powershell
python blockchain/network/dev/dev.py up
```

The ordered steps are:

1. Validate Compose and the actual engine. Refuse lost local state beside existing project resources, and detect changes to preserved credentials/configuration.
2. Create per-CA generated configurations under ignored `.runtime`, with unique secrets. The project name is fixed to `sl-dlrbvp-fabric-dev` to isolate it from other stacks.
3. Build the tools image if absent, verify the installed manifest/binary versions, and start four TLS CAs. A resumed run reuses the existing verified image. Register/enroll separate MSP admins, peers/orderer and Gateway clients; enroll the dedicated administrative TLS client.
4. Generate `registry-proof` application genesis using RegistryProofDev; inspect its decoded MSP roots, policies, capabilities, ACLs and modification authorities before starting nodes. Save its SHA-256 and a protected material manifest. No system channel is created.
5. Start the orderer and two peers; join the orderer with mutual TLS through the internal participation API, then join each peer using its organization's admin identity.
6. Require the orderer to be an active consenter, require nonzero peer heights, and fetch/compare genesis directly from each peer's TLS deliver service. Preserve exact header/transaction bytes; allow only the peer's addition of a `VALID` transaction filter to the original metadata. Print original/fetched file hashes, heights and actual installed/committed chaincode inventory. A fresh bootstrap reports `chaincode_installed: false` and empty inventories.

The first successful run can take time for image and binary downloads. Application nodes use named ledger volumes; CA state and identities use `.runtime` bind mounts. The tools build context excludes `.runtime`. CAs and administration ports are not published. Only orderer port 7050, Registry peer port 7051 and District peer port 9051 bind to host loopback. A separate `access` bridge attaches only to these three nodes because this Docker engine does not publish ports from an internal-only network. CAs and tools remain on the internal `fabric` network. The access bridge permits node outbound traffic; pilot egress restrictions require their own deployment policy.

To rebuild the administrative image deliberately after a reviewed dependency change, run `python blockchain/network/dev/dev.py build`. Builds explicitly select Docker's `default` builder; the helper does not change the user's global builder selection. Existing tools must pass manifest and binary-version checks before use.

No shared password or `.env` secret is required. Enrollment secrets are in protected generated CA/client configuration files. On Windows, Unix permission modes do not establish an NTFS isolation boundary: keep the workspace under the developer's restricted account and do not share `.runtime`, Docker access or backups. The one-shot tools container deliberately has local administrative access; this is not independent pilot custody.

## Inspect and stop safely

`status` inspects running containers and rechecks orderer/peer channel state without regenerating identities:

```powershell
python blockchain/network/dev/dev.py status
```

`audit` inspects the generated channel policies/capabilities and performs live access probes. It checks issued NodeOUs/submitting attributes, correct and incorrect TLS hostnames, rejection of an ordinary node certificate at the administrative endpoint, and rejection of the ordering organization's identity by application query ACLs. Its report contains synthetic public configuration evidence and is saved under `.runtime/artifacts/runtime-audit.json`; it does not test business chaincode.

```powershell
python blockchain/network/dev/dev.py audit
```

`stop` stops the project's containers and keeps all credentials, CA stores, ledgers, volumes and channel artifacts:

```powershell
python blockchain/network/dev/dev.py stop
```

Do not delete volumes, keys or certificates to solve a connection error. No reset command is provided. Review node logs locally if needed; never share raw credential files, enrollment URLs or unredacted payloads. Normal resumed `up` reuses complete enrollment material and the original genesis. Its tests reject overwrite attempts and mismatched configurations/materials; a legitimate rotation requires its own reviewed procedure.

`python blockchain/network/dev/dev.py logs` displays the last 60 lines per service with generated enrollment secrets and credential URLs redacted. Review output before sharing it; redaction is not a substitute for keeping sensitive data out of logs.

## Interrupted setup and recovery

| Observation | Safe response |
| --- | --- |
| CA/server not ready | Inspect engine/container status and certificate trust; retain generated registration records so a retry uses the same secret |
| `msp.pending` or its configuration exists | Enrollment may have issued a certificate. Preserve that directory and the original config/secret; verify CA issuance and key/certificate pairing before completing the rename. Do not re-enroll with replacement keys or delete the partial directory automatically |
| CA state exists without its configuration | Restore the corresponding configuration/secret from the protected backup; the helper refuses to invent a new registrar beside an old CA database |
| Credentials/genesis differ from the material manifest | Investigate an intentional rotation, corruption or mismatched backup; verify the original network identity and establish a reviewed replacement manifest only after reconciliation |
| Existing Docker resources but missing local state | Restore matching `.runtime`; never generate new roots against preserved ledgers |
| Generated genesis lacks its fingerprint | Inspect/verify the preserved block with configtxgen/configtxlator, compare its channel/MSPs/TLS/policies, and recover the matching recorded hash; do not overwrite it |
| Lost ledger volume or changed genesis | Treat as recovery, not ordinary bootstrap. Rejoin/catch up using the verified channel and matching credentials under the recovery plan |

The bootstrap is intentionally conservative after partial enrollment; automatic key regeneration would conceal uncertainty about issued credentials. Recovery steps are operator procedures, not an invitation to bypass preservation checks.

## Runtime acceptance still required

The handoff records passed bootstrap, decoded-genesis, TLS/access and preservation checks, plus observed image digests. CA revocation/rotation, peer catch-up under new traffic and verified backup restore still need exercises. Before business chaincode acceptance, test both-organization endorsement, changed-payload replay rejection, duplicates, sequence/dependency conflicts, invalid MVCC commits, timeout reconciliation, certificate races and governed upgrades. None is established by a running empty channel.
