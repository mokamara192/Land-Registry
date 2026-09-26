# Phase 6 additive data dictionary

2026-09-26. Preserve the Phase 3 catalogue and Phase 5 frozen migrations. [Additive catalogue](schema-additions.json) records SQL/migration hashes. Canonical additions: [identity tables](../../apps/api/migrations/assets/identity-tables.sql), [review boundary](../../apps/api/migrations/assets/identity-review-boundary.sql); functions are in `identity-access.sql` and `identity-review-functions.sql` in the same migration asset directory. Revisions 0005 and 0006 are forward-only; no downgrade drops history.

## iam.access_change_requests

Immutable private proposals. `id` UUID primary key is the operation ID. `requester_id` references `iam.users`; `action` is the closed five-action identity command set; `target_id` is a UUID that may refer to a prospective user, so it intentionally has no user FK. `payload` is a bounded JSON object containing the closed action-specific values, including expected authorization version. `policy_version_id` references `workflow.policy_versions`; `manifest_id` references `evidence.manifests`; `correlation_id` is an opaque UUID; `created_at` is a required server timestamp. Every column is NOT NULL. Indexes support target/creation and requester/creation access. Approval expiry is derived as creation + 15 minutes; expiration does not delete a proposal.

## iam.access_change_decisions

Immutable applied outcomes. `request_id` is the primary key/FK to one proposal; `approver_id` references `iam.users`; `audit_entry_id` references `ops.audit_entries`; `result` is a JSON object containing the stable applied receipt; `created_at` is a required server timestamp. All columns are NOT NULL. One applied result per proposal is enforced by the primary key. Rejected commands roll back; operational denial logging contains safe route/status metadata, not a manufactured successful decision.

Both tables have forced RLS and update/delete/truncate history guards. Neither API nor worker has direct SELECT/INSERT/UPDATE/DELETE privileges. The NOLOGIN identity function owner has internal access; fixed entry points restrict API reads/mutations. Creating a role permission template is deployment work, not a runtime grant API. The existing nine role templates are sealed and carry no authority until an approved grant version references them.

## iam.users.session_cutoff_at

Nullable `timestamptz`, added by 0006; NULL preserves preexisting identity behavior until a reviewed disable/enable. These state changes set it to server time under the principal lock. `foundation.current_principal` additionally requires the signed context's authentication time to be strictly later than a non-null cutoff. This prevents old sessions from returning after reactivation. The field is not writable by API callers. Historical identity changes and their prior outcomes remain in immutable requests/decisions/audit.

## Reused records and migration impact

`iam.users`, `iam.roles`, `iam.permissions`, `iam.role_permissions`, `iam.grants`, `iam.grant_versions`, canonical Persons, policy activations, sealed evidence, `ops.audit_entries`, `ops.domain_events` and `ops.jobs` remain the approved source entities. No parallel ownership, legal rights, certificate or identity model is introduced. Revision 0005 defines templates and grants narrow function privileges; 0006 adds protected review reads, correct replay scope, state checks and the session cutoff. Existing foreign keys, separate rights pointers, ledger proof bytes and historical records are unchanged.

The 85 Phase 3 tables, two Phase 5 foundation tables, two Phase 6 identity tables and Alembic version table total 90 application/tooling tables with forced RLS. PostGIS extension tables are outside that count. All later schema/privilege changes require new reviewed revisions and matching catalogue/dictionary updates.
