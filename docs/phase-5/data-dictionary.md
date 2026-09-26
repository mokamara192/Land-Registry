# Phase 5 additive infrastructure dictionary

2026-09-24. [Catalogue](schema-additions.json), [canonical executable SQL](../../apps/api/migrations/assets/foundation-tables.sql), [ADR-021](../adr/phase-5-decisions.md). The catalogue records the SQL digest; the Phase 3 domain catalogue/DDL/dictionary are preserved unchanged. No domain entity was renamed or replaced.

## `foundation.context_keys`

Private server-to-database authentication material; no public/runtime SELECT. Provisioned separately by the deployment operator. RLS is enabled and forced. The guard has SELECT only. Key rotation appends a new key ID and separately disables old keys after an approved overlap; it is not performed automatically at restart.

| Column | Type / constraints | Meaning |
| --- | --- | --- |
| `key_id` | text PK, length 1–64 | Technical key selector, not a Fabric or legal signing key |
| `secret` | bytea, exactly 32 bytes | HMAC-SHA-256 secret; forbidden in logs, HTTP and source control |
| `environment_code` | development/test/staging/production | Controls whether synthetic policy authority can be used |
| `active` | boolean, default true | Immediate database-side context-key enablement |
| `max_lifetime_seconds` | integer 1–300, default 60 | Maximum accepted technical context lifetime |
| `created_at` | timestamptz | Database transaction time at provisioning |

All fields are NOT NULL. Protect backups containing this table as secrets. Possession of a context key can authorize signed identities in its database; this credential is separate from, and must not be substituted for, OIDC verification.

## `foundation.collection_seals`

Immutable internal membership evidence. Composite PK `(collection_code,parent_id)`. RLS enabled/forced; guard SELECT only; runtime has no write or sealing-function privilege. UPDATE/DELETE/TRUNCATE are rejected by history triggers. Parent existence is validated against a closed mapping by the sealing function because this technical record addresses several different parent tables.

| Column | Type / constraints | Meaning |
| --- | --- | --- |
| `collection_code` | text, closed nine-value allowlist | Manifest items, role permissions, right holders, transfer lines, certificate coverage/proofs, proof dependencies, survey points/documents |
| `parent_id` | uuid | Exact immutable collection parent; mapping lives in `collection_definition` |
| `member_count` | integer >= 0 | Number of database members observed under the collection lock |
| `membership_digest` | bytea, exactly 32 bytes | SHA-256 of ordered database-row JSON; internal representation only |
| `sealed_at` | timestamptz | Transaction time of seal insertion |

All fields are NOT NULL. Empty sets are technically representable; feature guards must reject them when their domain requires members. The infrastructure seal does not validate fractions, proof completion, storage availability, signatures, cadastral accuracy or legal authority. It cannot replace private preimages/nonces or canonical proof bytes.

## Migration metadata

Alembic additionally maintains `foundation.alembic_version(version_num varchar(32) PRIMARY KEY)`. It is tooling metadata, not a third domain/infrastructure addition in this catalogue. Forced RLS permits its migration owner to maintain it and the API to read it for readiness; no runtime writes are allowed.
