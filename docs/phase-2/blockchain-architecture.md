# Blockchain architecture

Phase 2, version 1.0, 2026-09-22. [Package index](README.md). Decisions: ADR-003, ADR-008, ADR-009, ADR-012. Requirements: REQ-1.17.1–REQ-1.17.3, NF-14, BR-006/007/022/029/033 and AC-32/33.

## Purpose, governance and topology

Use Hyperledger Fabric to record approved commitments and ordered critical events across authorized organizations. The operational database remains the ordinary read source and holds full evidence. Neither ledger inclusion nor endorsement establishes legal truth, independence of the original evidence, or a human approval by each peer operator.

Propose two pilot member roles: RegistryOrg and PilotDistrictOrg. These are symbolic names, not established legal entities. Each owns its MSP, peer identities, CA/enrollment processes and administrative keys. An ordering-service ownership agreement must identify who controls each node and channel change. D-12/LV-01 must resolve real institutions, independence, endorsement governance and incident/upgrade responsibilities.

```mermaid
flowchart LR
    worker[Approved outbox intent] --> client[Organization-scoped Gateway adapter]
    client --> reg[RegistryOrg peer and Gateway]
    reg <-->|Proposal and endorsements| district[PilotDistrictOrg peer]
    reg --> ordering[Raft ordering service]
    ordering --> reg
    ordering --> district
    reg --> receipt[Validated commit receipt and event]
    receipt --> reconcile[Operational reconciliation]
    regca[RegistryOrg CA and MSP] -.-> reg
    districtca[PilotDistrictOrg CA and MSP] -.-> district
```

A local development profile may use one peer per organization and one orderer with test keys. A production-pilot candidate uses redundant peer endpoints per organization and three Raft orderers across approved independent failure domains. Final sizing/ownership is a Phase 4 output after funding and governance validation. Raft tolerates crash failures while a majority remains; it does not provide Byzantine fault tolerance. [Fabric ordering service](https://hyperledger-fabric.readthedocs.io/en/latest/orderer/ordering_service.html).

Begin with one shared registry-proof channel, provisionally `registry-proof`, only if every member is authorized to see its minimized metadata. No Private Data Collections initially: full private evidence stays off-chain. Add channels/PDCs only for a demonstrated organizational confidentiality need, with an ADR assessing residual hashes/metadata, operations and retention. Do not treat a PDC as permission to store unnecessary personal records forever.

## Endorsement, access and lifecycle

Propose endorsement by both RegistryOrg and PilotDistrictOrg for authoritative proof/lifecycle mutations. This makes availability dependent on an eligible endorsing peer in each organization; losing all peers of one organization must leave proof pending, not silently weaken policy. Read access, writers, operators and chaincode lifecycle approvals are distinct permissions. Orderer quorum availability cannot overcome an unsatisfied endorsement policy.

Use organization-scoped non-human submitting identities with narrow attributes/capabilities, checked in chaincode as well as channel ACLs. Permission to submit a proof is not permission to administer CAs, channel configuration or chaincode definitions. Human approval references/signature evidence remain private off-chain. Endorsers validate deterministic ledger rules; they do not automatically inspect or attest the legal truth of hidden evidence. Independent audit/governance must address a compromised authorized submitter or colluding institutions.

Package chaincode as one coordinated lifecycle unit initially, with internal ProofRegistry and CertificateLifecycle contract boundaries. Use TypeScript as the working chaincode-language choice to minimize pilot languages; benchmark deterministic implementation and runtime support in Phase 4 before pinning versions. Go remains an alternative if operating experience/performance justifies a recorded change.

Organizations review and approve an immutable package hash/definition, sequence and endorsement policy before activation. Exercise upgrade compatibility and recovery on staging; retain previous definitions/evidence. Schema/event-version changes require readers compatible with historical records, not a rewrite of ledger history.

## Contract responsibilities

| Contract boundary | Authorized operations | Invariants |
| --- | --- | --- |
| ProofRegistry | Record an approved event commitment; retrieve exact event and aggregate proof lineage | Full opaque event/aggregate IDs; schema/event allowlist; monotone proof stream sequence; expected predecessor commitment; same-ID/same-content idempotence and conflicting-content rejection |
| CertificateLifecycle | Record issued/suspended/reinstated/revoked/superseded certificate-reference commitments and retrieve their proof lineage | Allowed technical lifecycle; predecessor/issuance dependency; no revoked/superseded reactivation; approved service capability |

`CertificateEvidencePrepared` is a ProofRegistry event for finalized evidence, not a CertificateLifecycle issuance. The guarded operational issuance then emits `CertificateIssued`; its validated lifecycle receipt is required before public release. Publication itself adds no second issuance event. Subsequent adverse lifecycle events remain ordered after issuance on-chain while blocking validity immediately in operational reads. This avoids requiring a publication event to confirm before that same event can be created. See [the complete issuance contract](contracts-and-data-ownership.md#event-envelope-and-vocabulary).

Do not run spatial SQL, dereference external URLs, consult clocks/randomness or make external legal-policy calls inside chaincode. Full geometry, names, identification numbers, signature bytes, file URLs, private notes and financial amounts are excluded. General rights/tenure adjudication remains in reviewed domain workflows, with ledger technical transitions retaining their evidence commitment.

## Commitment format and privacy

Use `proof-schema-v1` as a proposed wire version with: opaque event ID, opaque aggregate reference/type, proof stream sequence, semantic event name/version, commitment algorithm, commitment value, predecessor commitment and minimal policy/record-version references approved for disclosure. Submission/commit identifiers are ledger artifacts, not business identifiers. Device time and proposal time do not define legal effective time.

Off-chain retain the exact immutable proof preimage: record/event version, evidence-manifest digest, relevant final document SHA-256 digest, decision/authority evidence reference and private recorded/effective-time context. Normalize the envelope according to a declared schema and canonical JSON profile; represent exact decimals as schema-defined strings and reject ambiguous/non-finite values. RFC 8785 provides a canonical JSON scheme; it does not itself define domain geometry, decimal semantics or legal evidence. [RFC 8785](https://www.rfc-editor.org/rfc/rfc8785).

For the proposed v1 profile, compute SHA-256 over `UTF8("SL-DLRBVP:proof-schema-v1") || 0x00 || nonce32 || canonicalEnvelopeBytes`, where `||` is byte concatenation, `nonce32` is exactly 32 cryptographically random bytes, and the canonical envelope is schema-validated RFC 8785 UTF-8 JSON. Persist the exact input bytes and lowercase hexadecimal digest. The domain prefix, separator and fixed nonce length make the encoding unambiguous; cross-language fixtures must confirm it before implementation acceptance. Generate the nonce once per logical proof, not once per delivery attempt.

The nonce and private preimage are never published to the channel. Store raw file fingerprints off-chain; the ledger commitment binds them through the envelope. Verification recomputes the commitment from authorized evidence rather than assuming a salted commitment equals the raw file hash. Retain algorithm, canonicalization version and nonce for reproducible historical verification. Hashes still require privacy review; this construction is not a claim of legal anonymization.

Survey geometry is referenced by the digest of its frozen versioned evidence representation, not canonicalized anew from an arbitrary SQL rendering on every retry. Preserve exactly the bytes and manifest accepted at decision time. Phase 3 must model the immutable preimage and raw document hash separately from the ledger commitment.

## Gateway and reconciliation protocol

Use the Node.js/TypeScript Fabric Gateway client behind an internal authenticated adapter. Fabric distinguishes endorsement/submission from commit validation; a returned transaction ID or a chaincode event without validation evidence is insufficient for confirmation. [Fabric transaction flow](https://hyperledger-fabric.readthedocs.io/en/latest/txflow.html).

1. The domain transaction persists the approved event, preimage/commitment reference and outbox intent. A worker claims a lease and preserves per-proof-stream ordering and predecessor dependencies.
2. The adapter validates the allowed schema and submitting organization, persists attempt identity before network submission, and returns a durable attempt reference. The worker never supplies a replacement payload to “fix” a failed immutable event.
3. On commit, record channel, chaincode/schema version, transaction ID, block/validation evidence, event ID and matching commitment. Reconcile current peer results and stream state before marking CONFIRMED.
4. On timeout, preserve SUBMITTED/RECONCILIATION_REQUIRED. Query the known attempt and event reference before resubmitting. An identical already-recorded event is reconciled as the same logical proof; a different commitment is an incident.
5. Invalid/MVCC or predecessor conflicts trigger re-evaluation of proof ordering and the immutable intent, not silent acceptance or an overwrite. Permanent rejection remains visible and blocks dependent publication.

At-least-once transport can produce multiple attempt transactions, including invalid or no-op retries. The guarantee is one accepted logical event effect, not that only one transaction ever appears in a block. Store attempts separately from logical events. Do not promise globally exactly-once delivery.

## Confirmation freshness and failure semantics

Operational current rights/certificate status is read from the primary at verification time. A confirmed immutable proof can be reused only while its required trust/reconciliation policy is satisfied; current lifecycle checks cannot be cached away. If independent ledger reconciliation is stale beyond approved policy, return unavailable/pending confidence, preserving known adverse status. No numeric freshness interval is approved yet; live publication requires one under D-11/D-12.

Peer loss, ordering quorum loss, expired identities, signature/key incident and database restore each have a distinct reconciliation path. Anchoring never causes a retroactive silent rewrite of a human decision. Legal effect before/after confirmation remains **LEGAL VALIDATION REQUIRED** under LV-06. No network, CA, channel, key or chaincode is deployed in Phase 2.
