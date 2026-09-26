# Constraints, authorization and transaction contracts

Version 1.0, 2026-09-23. [Index](README.md). This file distinguishes what the [DDL](schema-design.sql) expresses from obligations that still require trusted service/trigger implementation and execution tests. The blueprint alone is not a functioning registry.

## Enforcement inventory

| ID | Invariant | DDL protection | Required guarded behavior / future evidence |
| --- | --- | --- | --- |
| DBI-01 | Stable identity and no number reuse | UUID PKs; unique official numbers/references | Validate allocator policy and imports; preserve authorized aliases/lineage; LV-04, AC-12 |
| DBI-02 | Current pointer belongs to its own parent | Composite parent/version FKs; selected deferred cycles | Create root/version atomically and enforce state-specific non-null pointers; AC-12/14/18 |
| DBI-03 | History cannot be edited ordinarily | Immutable/versioned-reference UPDATE/DELETE/TRUNCATE guards; no cascading deletion | Seal child collections against later INSERT, exclude owner/superuser from runtime, audit privileged maintenance; AC-24/31 |
| DBI-04 | Current scope controls every data path | RLS enabled and forced without allow policies; PUBLIC privileges revoked | Implement authenticated context, column/row policies and domain authorization before granting access; test pooled connection reset and exports; AC-03/20/27 |
| DBI-05 | Independent legal approver is a real authorized human | Account FK, preparer != approver, required authority/evidence | Compare verified canonical Person identities, reject service principals and duplicate accounts for the same human, check mandate/current grants; AC-03/05 |
| DBI-06 | Case and party subtype integrity | Typed FK paths and kind checks | Deferred checks ensure case subtype matches kind and Person/Organization subtype is complete/exclusive; community geography is not a legal party; AC-06/13 |
| DBI-07 | Fractional totals apply only to the right-set | Positive finite rational numerator/denominator pairs; unique holder/capacity per snapshot | Seal full holder set, require >=1 holder for active rights, exact rational sum only for approved FRACTIONAL policy; SOLE/UNDIVIDED/COLLECTIVE governed separately; AC-13 |
| DBI-08 | Recording and legal effect are different | Separate record_head/operative pointers and immutable effect events | Validate pending-effect branch, block conflicting pending completion, promote under current guards; backdated effect needs authority and new recorded evidence; AC-14/17 |
| DBI-09 | Transfer/hold/publication races serialize | Stable parcel roots and expected-version columns | Every writer locks the same parcel FOR UPDATE; new hold insertion also locks parent; complete all affected rights/history/audit/jobs together; AC-16/17/36 |
| DBI-10 | New accepted polygons cannot race undetected | Geometry validity/SRID/type checks and GiST candidate paths | Exclusive global cadastral advisory lock, fresh READ COMMITTED statement, all current candidates and proposed batch pairs; AC-11/12 |
| DBI-11 | Only approved accurate geometry becomes accepted | Required survey/decision/transformation/CRS references and positive measurements | Approved projected CRS, units, control/accuracy, original-vs-derived equivalence and legal topology policy; no magic tolerance; LV-03, AC-11 |
| DBI-12 | Accepted evidence points to complete immutable bytes | Unique provider/bucket/key/version, length/hash checks and exact version FKs | Scan/finalize exact bytes, verify manifest membership/content and current availability, quarantine on uncertainty; AC-30/31 |
| DBI-13 | Signatures bind the exact evidence and eligible signer | Immutable signature input/hash/key/policy references | Verify cryptography, key enrollment/revocation/algorithm, original manifest and real qualified signer; AC-10/18 |
| DBI-14 | Certificate publication has ordered proof prerequisites | Separate preparation/issued/published fields; typed rights coverage and lifecycle parent FKs | Enforce ADR-008 stages, >=1 compatible covered right, frozen bytes, current authority/rights and all matching proofs at publication; AC-18/19 |
| DBI-15 | Terminal certificate state cannot reactivate | Event kind/result consistency; one first issuance; ordered parent stream identifiers | Require immediate predecessor and legal transition graph; deny REVOKED/SUPERSEDED successors, authorize new reinstatement only from SUSPENDED; AC-19 |
| DBI-16 | One accepted logical proof, many attempts | Unique stream sequence/event, scoped transaction ID and matching confirmation FK/digest/code | Recompute private commitment, authenticate receipt, confirm channel/definition/organization, reconcile ambiguous attempts and measure freshness; AC-32/33 |
| DBI-17 | Proof dependency graph is acyclic and ordered | Same-stream predecessor FK; no self-dependency | Immediate previous sequence, no cross-stream cycles, dependency completion before submission; do not insert dependencies after submission; AC-33/36 |
| DBI-18 | Idempotency binds principal, operation and semantic payload | Unique principal/operation keys; stored action/target/digest/result | Reauthorize replay, compare every semantic field; reject retargeted or changed payload, retain official results with history; AC-05/08/17 |
| DBI-19 | Sync acknowledgement is durable and scoped | Survey/base/accepted composite FKs, complete receipt for ACCEPTED and scoped cursor fields | Exact signed manifest, current assignment/device, upload availability, preserved conflicts and old-client support; transport ACK is not professional acceptance; AC-07–AC-10/29 |
| DBI-20 | Cursor cannot skip late-committing changes | Per-survey sequence PK and root counter | Increment under survey root lock, append delta in same commit; re-snapshot on policy/scope change; AC-08/29 |
| DBI-21 | Jobs tolerate expired leases and duplicate workers | Stable event/consumer identity, lease generation and attempt keys | Guard result updates by generation, reconcile external outcomes, never replace approved payload during retry; AC-23/33/36 |
| DBI-22 | Consistent recovery preserves current adverse states | Object/key/proof manifests, audit checkpoints and recovery records | Restore/fence/reconcile all stores; hashes cannot recreate lost private evidence; AC-35/36 |

A PostgreSQL CHECK is a row condition, not a safe way to query a changing holder set or another table's legal state. Nullability must be explicit because a null CHECK result is not a rejection. These facts guide the division above. [PostgreSQL constraints](https://www.postgresql.org/docs/current/ddl-constraints.html).

## Common write protocol

1. Validate typed input and bind a principal/client operation ID, action, target and semantic digest. Obtain current external IAM/signature/search assurance before opening the database transaction; retain exact observations.
2. Use READ COMMITTED. For final accepted-geometry mutation, first acquire the exclusive transaction-scoped global cadastral advisory mutex. The lock key is a reviewed namespaced infrastructure constant, never a client-supplied jurisdiction.
3. Lock all affected stable principal/grant coordination rows in order, then all affected parcel roots by UUID, then case/issuance/survey coordination roots in deterministic order. A task reassignment or grant/hold insertion uses the same parent protocol even when a child does not yet exist. If an earlier lock is discovered late, roll back and restart.
4. Obtain a new statement snapshot after the cadastral lock. Re-read current permissions, canonical actor identities, mandate/policy activation, expected versions, evidence, temporal rights/holds and complete spatial candidates. Check assurance freshness again after lock waits.
5. Append immutable versions/events and sealed children; update affected current pointers; mark affected issued certificates non-current; append audit, command result, domain events and jobs in the same transaction. State changes cannot become visible without their durable follow-up intent.
6. Commit; workers perform external storage/signing/Fabric/provider operations outside locks. Subsequent publication or legal-effect promotion repeats the relevant guards in its own transaction.

Pending legal-effect transitions retain source/target evidence and prevent conflicting completion. The policy must define whether existing rights remain operative while a new recording is pending. This is **LEGAL VALIDATION REQUIRED** under LV-06; the schema deliberately supports both pointers without selecting a legal answer.

A deadlock/serialization retry must preserve the original approval and operation identity and repeat guards; it must not fabricate a new approval. Atomicity concerns operational records only. Reversing a legally recorded result is a new authorized decision, not a network rollback.

## Collection sealing and history

The provided generic trigger rejects updates/deletes/truncation of immutable rows. It does not prove that all child rows were inserted at the original acceptance or prevent adding another child later. Phase 5 must enforce sealed manifests, role revisions, right holder sets, transfer lines, certificate coverage and proof dependencies through narrowly granted mutation entry points and/or deferred constraint triggers.

A seal operation validates the complete set and snapshot digest before the parent becomes accepted/referenced. Later changes create a new parent version and renewed approval/signature. No runtime role receives arbitrary INSERT rights that bypass that boundary. Database constraint tests must attempt appending a holder to an issued rights snapshot and a file to a signed manifest.

History guards also do not prevent privileged owners from altering DDL. Use separate deployment ownership, reviewed maintenance, audit checkpoints and incident response. Retention/disposition is a controlled privacy/legal process: preserve necessary lineage/tombstones while disposing of permitted private objects/keys under evidence and holds. Do not promise perpetual PII retention or silently purge proof preimages.

## Authorization and row security

RLS is defense in depth, with no “all authenticated users” policy. The design starts with no permissive policies; normal access is denied. Table owners normally bypass RLS unless forced; superusers and BYPASSRLS roles remain outside that protection. [PostgreSQL row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html).

Before runtime use, define API, worker, web-session, audit-reader and maintenance privileges separately. A browser/client cannot set a trusted role/jurisdiction header or database setting. The application authenticates, obtains a server-validated current principal and binds transaction-local context using a trusted boundary. Reset pooled connections and test both row/field access and direct-object access. Public verification gets an explicit approved projection, not SELECT on private tables.

Avoid recursive policies that query the same RLS-protected grant tables; review privileged authorization helpers with a fixed search_path, minimal owner privileges and explicit caller validation. Such helpers and runtime policies are intentionally not stubbed into the schema design.

## Temporal and numeric rules

All legal/survey/device times remain attributed independently of server recording time. created_at defaults to transaction_timestamp(), which is the transaction start time, not an exact commit timestamp; stream sequence determines event order within its aggregate. Obtain a fresh server clock observation for expiry/assurance checks after lock waits rather than relying on an old transaction-start value. [PostgreSQL time functions](https://www.postgresql.org/docs/current/functions-datetime.html).

Effective-time corrections append a decision/event with the original record still reconstructable. An open-ended interval is not permission to ignore a later suspension/reversal. “As known on date X” and “legally effective on date Y” are separate queries over versioned evidence and effect events. Policy activations allocate their sequence under the stable policy row lock; ties in wall-clock time do not decide activation order. Versioned administrative references bind an exact reviewed geography interpretation; a revised reference requires an explicit scope/crosswalk review before it is used by existing grants or cases.

A fraction such as 1/3 is stored as exact numerator/denominator; finite decimal division and rounding must not decide whether totals equal one. Normalize ratios and sum using exact integer/rational arithmetic with bounded input lengths. No cross-row CHECK or universal parcel-wide percentage sum is claimed.

PostGIS validity is necessary for accepted polygons, not sufficient for survey/legal acceptance. Shared edges and layered rights require explicit policy. Exclusion constraints over bounding boxes would reject some valid candidates and still fail to express legal overlap policy; they are not used as a substitute for DBI-10/11.
