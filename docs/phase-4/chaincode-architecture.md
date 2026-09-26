# Proof contracts and reconciliation

Version 1.0, 2026-09-23. [Index](README.md). This is the implementation contract for the later authorized integration work, not deployed TypeScript chaincode. ADR-003, ADR-008 and ADR-009 remain authoritative.

## Package and transaction boundaries

Use one coordinated TypeScript package, `registry-proof-contracts`, with ProofRegistry and CertificateLifecycle contracts sharing a small deterministic state layer. Run it as an external service per endorsing organization, with authenticated peer-to-chaincode transport and independently reviewed package/image contents. The peers expose the supplied external builder configuration without mounting the Docker socket. No external service, package installation or chaincode definition is created by this phase's bootstrap. [Fabric external chaincode](https://hyperledger-fabric.readthedocs.io/en/release-2.5/cc_service.html).

| Contract operation, proposed names | Input / access | State and result |
| --- | --- | --- |
| ProofRegistry.RecordProof | Exact allowlisted proof; client NodeOU in RegistryMSP or PilotDistrictMSP and `dlrbvp.submit=true` | Validate event vocabulary, stream order, predecessor, dependencies and replay; append immutable event and advance stream head atomically |
| ProofRegistry.GetProof | Full opaque event ID; authorized channel reader | Return the stored immutable public proof and original accepted transaction reference |
| ProofRegistry.GetStreamHead | Full opaque stream ID; authorized channel reader | Return last accepted sequence, commitment and event reference |
| CertificateLifecycle.RecordEvent | Certificate lifecycle proof plus its frozen dependency references; same submitting-client checks | Invoke the shared proof checks and apply only a permitted technical lifecycle transition in the same read/write set |
| CertificateLifecycle.GetLifecycle | Full opaque certificate reference; authorized channel reader | Return the last ledger lifecycle and event reference; never claim current legal validity or public release eligibility |

The service submitter must not be an organization administrator. A current registry grant, jurisdiction, independent human approval, evidence validity, restrictions, official rights and legal effect are checked in the operational workflow. Two endorsers executing identical code do not independently inspect hidden legal evidence. Legal adjudication, CRS/geometry processing, document storage and public disclosure policy stay off-chain.

## Ledger schema and immutable state

The [JSON Schema](../../blockchain/contracts/proof-schema-v1.public.schema.json) defines the proposed `proof-schema-v1` public projection. It permits only schema version, full opaque event/stream/aggregate references, aggregate type, sequence, canonical event name/version, SHA-256 commitment, predecessor, bounded dependency pairs, and opaque policy/record-version references. Additional fields are rejected, including in dependency objects. The authoritative backend-to-ledger mapping remains private. No sequential official certificate number or personal identity is substituted for an opaque reference.

Represent sequence as a positive, canonical base-10 **string** bounded by signed int64: `1` through `9223372036854775807`, with no leading zero. This refines the wire encoding of Phase 3 bigint fields and avoids JavaScript number rounding; it changes no SQL column. The schema's lexical length/pattern is only the first validation layer: the implementation must compare the parsed BigInt against the upper bound. Event version is separately fixed to 1 for this public schema. Block numbers and chaincode definition sequences likewise cross the adapter boundary without unsafe number conversion.

Reject unknown schema/event/algorithm versions, duplicate JSON keys before parsing, invalid UTF-8, malformed identifiers/digests, duplicate dependencies and unapproved event/aggregate pairings. Dependencies are sorted by full event ID for stable encoding, limited initially to 32 as a provisional technical bound, and each carries the expected commitment. A need for a larger frozen evidence set is resolved through off-chain manifests and reviewed schema evolution, not silent truncation. The 32-entry bound requires workload validation and is not a legal or service target.

| Ledger key namespace | Immutable values / guard |
| --- | --- |
| event + full event ID | Full accepted allowlisted value, deterministic wire fingerprint, original accepted transaction ID; never overwrite |
| stream + full stream ID | Bound aggregate type/reference, last sequence, commitment and event ID; concurrent writes use Fabric MVCC |
| stream-event + stream ID + canonical sequence | Unique event reference; rejects reuse of a sequence for another event |
| certificate + opaque certificate reference | Technical lifecycle head and last accepted event reference; immutable event records remain available |

No raw private preimage, nonce, file fingerprint, signature, user name, geometry, URL or case narrative is stored in any key/value or emitted event. A reject path must not echo its received payload into logs or errors. Unknown or missing fields cannot be treated as harmless metadata.

For first append, sequence must be `1` and predecessor null. Subsequent appends require the same bound aggregate identity, the immediate next sequence and exact prior commitment. Each dependency must already exist with matching content; no self-dependency or forward reference is allowed. This produces a DAG across streams. Reads used for these checks must be in the endorsed read set, not obtained from an external service.

Check an existing event ID before applying current-head checks: an exact replay returns its original effect, including after later events advanced the stream. Compare the full immutable public value, not merely the commitment. A reused ID with changed content, a reused sequence, wrong predecessor or changed dependency is a conflict. Two competing valid simulations may still yield an invalid MVCC commit; endorsement is not confirmation. No wall-clock access, random generation, external network call, nondeterministic serialization or private legal-policy lookup is permitted in the contract.

## Canonical vocabulary

| Stream family / proof class | Canonical events |
| --- | --- |
| Application | ApplicationSubmitted, ApplicationApproved |
| Survey | SurveyCompleted — complete submission, not accepted survey approval |
| Parcel | ParcelRegistered |
| LandRight | OwnershipRegistered, OwnershipTransferred |
| Certificate evidence, through ProofRegistry | CertificateEvidencePrepared |
| Certificate lifecycle, through CertificateLifecycle | CertificateIssued, CertificateSuspended, CertificateReinstated, CertificateRevoked, CertificateSuperseded |
| Encumbrance, where selected scope is authorized | EncumbranceRegistered, EncumbranceReleased |
| Dispute, where selected scope is authorized | DisputeOpened, DisputeResolved |

Document anchoring is associated with the authorized originating semantic event and its private evidence manifest. **DocumentHashAnchored** is the post-confirmation operational notification; it is never enqueued for recursive anchoring. Preserve `CertificateSuperseeded` → `CertificateSuperseded` and `EncumbranceDischarged` → `EncumbranceReleased` as explicit legacy-ingestion mappings only. New ledger submissions accept canonical names. Keep original signed bytes, source name and mapping version off-chain; never rewrite historical signatures or commitments. A supported family in a schema does not promote S/C requirements into the MVP.

## Private commitment and test fixtures

Freeze schema-validated RFC 8785 UTF-8 envelope bytes and a unique CSPRNG-generated 32-byte nonce once per logical event. The private envelope binds exact record/event versions, evidence-manifest digest, relevant final signed document SHA-256, authority/decision evidence and required private time context. Preserve decimals as declared strings and the exact accepted evidence representation. Ordinary Python JSON sorting is not a full implementation of RFC 8785. [JSON Canonicalization Scheme](https://www.rfc-editor.org/rfc/rfc8785).

```text
commitment = lowercase_hex(SHA256(
    UTF8("SL-DLRBVP:proof-schema-v1") || 0x00 || nonce32 || canonicalEnvelopeBytes
))
```

The nonce, preimage and raw document SHA-256 remain off-chain. The ledger commitment is not the raw file hash. The [three synthetic fixtures](../../blockchain/fixtures/proof-commitments.json) exercise ASCII, non-ASCII UTF-8, a decimal string and a changed private semantic version. They contain deliberately small synthetic envelopes to test frozen-byte hashing, not complete approved legal records. Python and Node independently check the expected hashes and detect a changed nonce, domain or byte. Their deterministic fixture nonces must never be reused as production secrets. Full canonicalizer conformance and domain-envelope validation remain integration gates.

## Acyclic certificate issuance and adverse status

```mermaid
flowchart LR
    R[Confirmed rights proof] --> E[Confirmed CertificateEvidencePrepared]
    E --> I[Guarded operational issuance; publication withheld]
    R --> I
    I --> L[Confirmed CertificateIssued]
    L --> P[Guarded public release marker]
    X[Current rights, authority, restrictions and policy] --> I
    X --> P
    S[Current lifecycle and proof freshness] --> P
```

The [dependency fixture](../../blockchain/fixtures/certificate-dependencies.json) checks that issuance does not depend on its own later publication, that release has no second CertificateIssued event, and that both operational guards remain explicit. Its listed crash/race expectations are requirements for later transaction tests; the graph test does not prove those outcomes.

CertificateIssued must depend on the matching certificate evidence preparation and required rights proofs. The contract verifies existing reference/type/commitment relationships visible on-chain; the guarded service verifies the complete private certificate-to-rights binding and current authority. CertificateEvidencePrepared is neither issuance nor a public certificate. The issued transition and its outbox intent are committed together in PostgreSQL; public release waits for the matching VALID lifecycle confirmation and another current-state check.

| Existing technical ledger lifecycle | Permitted event / next lifecycle |
| --- | --- |
| No issued lifecycle | CertificateIssued → ISSUED, with required evidence/rights dependencies |
| ISSUED | CertificateSuspended → SUSPENDED; CertificateRevoked → REVOKED; CertificateSuperseded → SUPERSEDED |
| SUSPENDED | CertificateReinstated → ISSUED; CertificateRevoked → REVOKED; CertificateSuperseded → SUPERSEDED |
| REVOKED or SUPERSEDED | No transition back to issued; only exact historical event replay has no additional effect |

A transfer before guarded issuance invalidates preparation. A transfer after issuance supersedes the affected issued record even if never published. Suspension/revocation/supersession take effect in operational verification immediately while their ordered proofs remain pending. A delayed issuance receipt never revives an adverse or terminal operational state. Reinstatement requires fresh authority and confirmed proof before fully verified validity can return. Legal recording/effect policy remains **LEGAL VALIDATION REQUIRED**.

## Adapter, attempts and receipts

The future Node/TypeScript adapter implements IF-05. Persist an attempt identifier and transaction association before submission, retaining the original immutable logical intent. Submission or a transaction ID is not success: check transaction validation and compare the channel, definition/schema, event ID, stream/sequence and exact commitment. Preserve block reference and validation evidence. A peer event without verified transaction validity is insufficient. [Fabric transaction flow](https://hyperledger-fabric.readthedocs.io/en/release-2.5/txflow.html).

On timeout, query the known transaction and accepted logical event before retrying. An already accepted exact event reconciles to its original effect; a later no-op retry receipt cannot stand in for an unrelated original proof. Store all physical attempts and invalid outcomes separately in `proof.attempts`; only a validated matching logical effect qualifies for `proof.confirmations`. There may be several ledger transactions for one event. The guarantee is one accepted logical effect, not exactly one block transaction.

After database restoration, recheck channel/genesis identity, policy/trust and ledger checkpoints; enumerate unmatched attempts and confirmations before marking confidence current. Preserve quarantined contradictory evidence for human investigation. Public verification reads current operational rights/lifecycle and an eligible proof confidence projection; it does not expose this receipt structure or private evidence. The approved freshness bound is still open under D-11/D-12.
