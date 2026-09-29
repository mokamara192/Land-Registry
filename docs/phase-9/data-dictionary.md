# Phase 9 additive database dictionary

2026-09-28. Read [ADR-032–ADR-034](../adr/phase-9-decisions.md), the [API/security contract](mobile-api-and-security.md) and [machine-readable additions](schema-additions.json). The Phase 3 catalogue and applied revisions 0001–0011 remain historical baselines. No institutional policy or trusted evidence is seeded in the normal database.

## Additions

The exact SQL reference is [field-tables.sql](../../apps/api/migrations/assets/field-tables.sql). All six new tables force RLS and prohibit updates, deletes and truncation, including by their internal function owner through normal SQL.

| Relation | Key and retained information | Access and lifetime |
| --- | --- | --- |
| `field.mobile_profiles` | Policy-version FK; `SYNTHETIC_ONLY`; offline authorization duration 60–86,400 seconds; creation time | Immutable development profile; not a legal policy or SLA |
| `field.mobile_challenges` | UUID; user FK; exact 32-byte Ed25519 public key; unpredictable challenge; expiry/creation timestamps | Current human/MFA enrollment; expiring challenge, retained history |
| `field.mobile_keys` | Device PK/FK; unique challenge FK; exact public key; creation time | Key version 1 only; actual signature verification precedes enrollment commit |
| `field.mobile_uploads` | Upload-session PK/FK; principal/device/survey/policy FKs; assignment int64; local file UUID; media type/purpose; creation time | Unique principal/device/survey/file identity; cannot substitute bytes, assignment or content type on replay |
| `field.mobile_chunks` | Upload FK plus byte-offset PK; bounded length; private encrypted object/version metadata; creation time | Immutable exact chunks, maximum 256 KiB each; never returned in public responses |
| `field.mobile_receipts` | Sync-operation PK/FK; exact retained receipt JSON; creation time | Receipt is committed with survey/sync history; current authorization still required to read |

`field.surveys.submitted_version_id` is an additional pointer with a deferrable parent/version FK to `field.survey_versions(survey_id,id)`. It is independent of `accepted_version_id`; intake never changes professional acceptance, accepted parcel geometry, recording rights or operative rights.

## Canonical entity reuse

Device identities remain in `field.devices`; enrollment evidence uses the existing document/version/manifest/check/seal entities. Offline grants remain in `field.offline_grants`. Upload progress and final version pointers remain in `evidence.upload_sessions`. Submission creates sealed `field.survey_versions`, points/documents, a proposed geometry and verified signature metadata. Sync operations, conflicts, changes and expiring cursors use the existing `field.sync_*` entities. Each business action appends the existing private `ops.audit_entries` stream. There is no replacement survey database, public document store or on-chain personal record.

The six added tables have no expiry cleanup task. Expired challenges, grants, cursors, chunks and unreferenced external objects remain retained. Retention, device recovery, orphan reconciliation and production key custody require a separately reviewed policy and implementation.

## Forward revisions and privileges

| Revision | Effect |
| --- | --- |
| `0012_field_mobile` | Six tables, submitted pointer, narrowly owned functions, immutable collections, provider-observation binding and runtime entry point |
| `0013_field_resolution` | Qualifies survey/case query aliases after the first runtime resolution failure |
| `0014_field_submission_resolution` | Qualifies evidence-check outcome columns without editing applied SQL |
| `0015_field_resume_pages` | Assignment pages of 200, delta pages of 100, resumable expired leases under fresh authorization, signing-time grant coverage |
| `0016_field_renewal_audit` | Uses retained device enrollment evidence for the required non-null renewal audit reference |

The migration runner applies the SQL in order and refuses destructive downgrade. Corrections preserve failed-attempt evidence and already applied revision bytes. [migration-catalogue.json](migration-catalogue.json) records exact Phase 9 migration/asset hashes.

`dlrbvp_field` is a NOLOGIN function owner. It receives narrowly scoped table/column and helper privileges, including the columns needed for the established coordination locks. The API role can execute `field.mobile(text,text)` but cannot join this owner, mutate tables directly, invoke private helpers, or manufacture a provider observation. The dispatcher accepts only closed command fields; API clients cannot call its internal commands directly. Functions use a fixed `pg_catalog` search path and the existing transaction-signed principal context. RLS is internal to this trusted owner and does not grant unrestricted runtime access.

Schema additions do not close the remaining DBI, institutional, cadastral or legal gates. **LEGAL VALIDATION REQUIRED** for institutional offline duration, survey evidence admissibility and custody rules.
