# ADR-0015 — Internal Fabric Gateway adapter, chaincode-as-a-service and pinned Fabric stack

**Status:** Accepted — Option A approved at PR1-M7 closure (2026-10-24)
**Date:** 2026-10-24 · **Milestone:** PR1-M7 · **Refines:** ADR-0003 (client side only)

## Context

ADR-0003 and `PR1-M0-PLANNING.md` §8 say the FastAPI `BlockchainService` talks to Fabric
through the **Fabric Gateway** client. The official Gateway client API exists only for
**Go, Node and Java**
([Fabric docs](https://hyperledger-fabric.readthedocs.io/en/release-2.5/gateway.html)).
There is no maintained official Python client: `fabric-sdk-py` mainly supports Fabric 1.4
([repository](https://github.com/hyperledger/fabric-sdk-py)). Third-party Python ports are
unvetted, which is a supply-chain risk for a component that signs ledger transactions.

The backend is locked to Python + FastAPI (ADR-0006), and AGENTS.md forbids unnecessary
microservices.

## Decision

1. **A thin internal Node/TypeScript adapter** (`blockchain/gateway`, container
   `fabric-gateway`) uses the official `@hyperledger/fabric-gateway` client. It exposes a
   minimal HTTP surface to the API and worker only:

   | Endpoint | Purpose |
   |---|---|
   | `GET /v1/health` | Gateway connectivity (evaluates `GetContractInfo`) |
   | `POST /v1/evaluate` | Read-only chaincode query |
   | `POST /v1/submit` | Endorse → submit → wait for commit status; returns tx ID, validation code, block number |
   | `GET /v1/transactions/{txId}` | Ledger lookup of a tx ID via `qscc` (validation code, block number) |

   It has **no business logic**: function names are an allow-list, arguments are opaque
   strings, and errors are classified into a fixed vocabulary with sanitised detail. It is
   reachable only on the internal Docker network (no published port) and requires a
   shared bearer token (`FABRIC_ADAPTER_TOKEN`, compared in constant time). It alone holds
   the development application identity (`User1@nla`), mounted read-only.

2. **All anchoring logic stays in Python** behind one `BlockchainGateway` interface
   (`app/blockchain/gateway.py`): canonical payload and hashing, the anchor state machine,
   idempotency, bounded retries, reconciliation, verification, persistence and audit.

3. **Chaincode-as-a-service.** The `landregistry` chaincode runs as its own container
   (`fabric-chaincode`) and peers connect to it through the built-in `ccaas_builder`. Peer-
   managed Docker builds would need the Docker socket inside the peer, which is unreliable
   on Docker Desktop for Windows and widens the attack surface.

4. **Identities from `cryptogen`**, as ADR-0003 specified (no Fabric CA container in PR1).
   Material is generated into a named Docker volume, never into the repository.

5. **Standalone npm projects.** `blockchain/chaincode/landregistry` and `blockchain/gateway`
   each have their own pinned `package.json` and committed `package-lock.json` and are built
   only inside their images with `npm ci`. They are removed from the pnpm workspace so
   their dependency trees (gRPC, protobuf, logging) cannot alter the hoisted
   `node_modules` that the React Native Metro build depends on.

6. **Pinned versions** (verified on Docker Hub / npm on 2026-10-24):

   | Component | Version | Image index digest |
   |---|---|---|
   | Fabric peer | `hyperledger/fabric-peer:2.5.16` | `sha256:09ee75042de9983bfde31ca88a5bf033386351f10a990e4c48264ee50172dee0` |
   | Fabric orderer | `hyperledger/fabric-orderer:2.5.16` | `sha256:e322c57331d37e0a35ffae3cb3d3265a0e852211c0f801f2514cc15b964ffc93` |
   | Fabric tools (cryptogen, configtxgen, peer, osnadmin) | `hyperledger/fabric-tools:2.5.16` | `sha256:1d163b2513453637c2eb8ffe00bfb367f6edb2fb824604818f30646f552c9f42` |
   | CouchDB state database | `couchdb:3.4.2` | `sha256:2817ad50b5c5cf7461f5963670466197426605a790a19a6208068c509a2d8a59` |
   | Node runtime (chaincode and adapter images) | `node:22.23.4-bookworm-slim` | `sha256:de170b39439eb0e5a3444ad7d60b015614a381e10fecae2e30ec9e735122f38d` |
   | Chaincode API | `fabric-contract-api` / `fabric-shim` `2.5.8` | npm |
   | Gateway client | `@hyperledger/fabric-gateway` `1.13.0` | npm (requires Node ≥ 22.12) |

   Fabric 2.5 is the long-term-support line and matches ADR-0003. Fabric 3.1.x exists
   and is not adopted in PR1.

7. **Approved boundaries (binding).** On approval the following were fixed as conditions
   of this decision; a change to any of them needs a new ADR:

   - The FastAPI/Python application owns all domain and business logic.
   - The Python `BlockchainGateway` stays the application-facing abstraction.
   - The Node adapter performs only Fabric-specific work: connectivity, signing,
     submit, evaluate/query, and translation of transaction results and errors.
   - It must not become a second business backend.
   - It must not own PostgreSQL business state (it has no database access at all).
   - It must not perform application authorisation; that is the API's job. Its bearer
     token authenticates the calling service, nothing more.
   - It must not generate canonical registration payloads independently; it forwards
     the argument the Python service built.
   - It must not expose a public or citizen-facing interface; no host port, internal
     Docker network only.
   - Fabric credentials remain infrastructure-only (Docker volume, read-only mount,
     never in Git or the application).
   - Its Node dependencies stay version-pinned and lockfile-controlled
     (`package-lock.json`, `npm ci`, pinned base image digest).

## Consequences

- One additional internal container. It is stateless and replaceable: if an official
  Python Gateway client appears, only `FabricAdapterGateway` changes.
- Two security boundaries to keep: the adapter token and the read-only identity mount.
  The browser, the mobile app and citizens never reach the adapter or any Fabric identity.
- The chaincode and adapter lockfiles are separate from `pnpm-lock.yaml` and must be
  updated deliberately.
- Development-only simplifications remain those of ADR-0003: single Raft orderer, test
  crypto material, both peers on one host, chaincode connection without TLS inside the
  private Docker network.

## Alternatives considered

- **Implement the Gateway gRPC protocol directly in Python** (generated stubs, hand-written
  proposal signing). Rejected: re-implements security-critical transaction construction
  that the official clients maintain, with no reference to validate it against.
- **Unofficial Python Gateway packages.** Rejected: unvetted supply chain for a signer.
- **Shell out to the `peer` CLI from the API container.** Rejected: puts admin tooling and
  identities in the API, and makes outcomes (especially unknown outcomes) hard to classify.
- **Fabric CA.** Deferred: ADR-0003 chose `cryptogen` for the development network; a CA
  adds enrolment flows that PR1 does not need.
