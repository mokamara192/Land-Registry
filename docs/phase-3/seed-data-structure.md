# Seed-data structure and synthetic fixtures

Version 1.0, 2026-09-23. [Index](README.md). The companion [example manifest](seed-manifest.example.json) is configuration/data structure only. No seed loader ran and no rows, people, keys or official identifiers were created.

## Seed classes

| Class | Intended data | Activation restriction |
| --- | --- | --- |
| technical-catalogue | Stable permission/action codes, versioned role templates, event names, workflow technical states | Roles are not grants; no default official approvers or passwords |
| synthetic-reference | TEST-prefixed administrative hierarchy, tenure/use labels, test-only policy manifests | Disposable development/test only; policy status SYNTHETIC_ONLY |
| synthetic-evidence | Deterministic dummy documents, manifest/signature test material and synthetic geometry | Clearly marked no legal effect; future harness generates throwaway keys outside source |
| workflow-fixture | Attributed parties/accounts/cases, scoped grants, approved/rejected/conflict examples using synthetic actors | Never imported as real legal or governance evidence |
| approved-reference | Real official geography, numbering rules, tenure policy and CRS/control packages | Named competent approval, source/version/effective scope/checksum and legal validation recorded before import |
| operational-secret | IAM credentials, signing/Fabric keys, tokens and production connection material | Excluded from seed repository; approved secret provisioning only |

Use stable deterministic UUIDs derived from a dedicated fixture namespace and explicit fixture keys, with collision checks. They are internal test identifiers, not a proposed official parcel numbering scheme. Real operational IDs are independently generated full UUIDs. Test display references begin TEST- and must not pass production official-allocation validation.

Store manifests with package name/version, environment allowlist, synthetic flag, dependencies, applicable policy status, per-resource loader contract, content hashes and expected outcomes. Schema revision and contract compatibility must match. Reject changed data under an already loaded seed package/version; record a new version rather than mutating evidence.

## Planned loader layout

```text
seed-package/
  manifest.json
  technical/permissions.json
  technical/roles.json
  technical/event-types.json
  synthetic/reference.json
  synthetic/parties-and-accounts.json
  synthetic/cases-and-rights.json
  synthetic/spatial-fixtures.geojson
  synthetic/evidence-manifest.json
  synthetic/adverse-scenarios.json
```

This tree describes the future seed package; it is not an application scaffold. The example manifest lists logical fixture groups, not nonexistent files claimed as delivered. A loader must validate complete dependencies and current authorized environment before any insertion. Never make an upsert silently replace a historical document, accepted geometry, decision or grant version.

Load in dependency order with an isolated synthetic bootstrap identity, immutable object fixtures, manifests/policies, roots and then exact child versions. Resolve reviewed deferred pointer cycles in a single transaction. Finalize checks and collection seals before enabling fixture workflows. Test data can use privileged bootstrap only inside the disposable harness; runtime authorization tests use realistic restricted identities.

## Coverage fixtures

| Fixture | Required evidence / expected result |
| --- | --- |
| Sole/fractional/undivided/collective rights | Correct holder cardinalities; exact 1/3 + 2/3 accepted only in applicable fractional model; no invented equal collective shares |
| Partial transfer | Target full snapshot preserves unaffected holders; only covered affected certificates become non-current |
| Independent actor | Different accounts mapped to the same Person fail independent approval; service accounts cannot approve |
| Scoped access | Same action across own/assigned/other-district resources, reports, files and list counts; no unauthorized leakage |
| Evidence history | Same object checksum/manifest reproduces; changed byte/file membership/signature fails; historical row mutation fails |
| Spatial relations | Equality, both containments, partial overlap, edge/point touch, invalid/hole/multipart and cross-CRS candidates classified as expected |
| Cadastral concurrency | Two overlapping absent inserts cannot both become accepted; split/merge proposed batch pairs also checked |
| Restriction concurrency | Transfer competes with a new hold even when no restriction row exists; unknown required external check fails closed |
| Legal effect | Recorded pending target does not become operative on receipt alone; authorized promotion creates effect event and current pointer |
| Certificate ordering | Prepared evidence → guarded issued record with release withheld → confirmed issuance → guarded publication |
| Adverse lifecycle | Revoked/superseded terminal state survives retry and restore; suspension blocks immediately; reinstatement needs new proof |
| Offline survival | Expiry/reassignment/revocation preserves unsynced copies; server intake reauthorizes and returns durable scoped receipts |
| Cursor ordering | Delayed transaction cannot be skipped by another committed delta; policy/scope changes invalidate/re-snapshot cursor |
| Replay/jobs/proofs | Same operation returns one outcome; changed principal/action/target/payload rejected; invalid/no-op retry is not a second logical effect |
| Recovery | Missing object/preimage/nonce/key or ledger-ahead condition blocks affected verified publication and records an incident |

The GeoJSON fixture format describes common display/interchange coordinates only. Original coordinate, CRS/control and uncertainty fixtures must be recorded separately. Synthetic data can test transformation code without validating Sierra Leone survey accuracy; approved control points are still required under LV-03.

No public map/disclosure policy, real pilot district, legal notice deadline, default fee, offline access duration, percentage model or official certificate template is seeded by assumption.
