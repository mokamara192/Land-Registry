# Phase 5 foundation decisions

2026-09-24. [Phase 5](../phase-5/README.md). These decisions implement the authorized backend foundation; they do not approve legal workflows, institutional membership or production deployment.

## ADR-020 — Executable migrations with a closed domain boundary

Derive ordered Alembic revisions from a frozen copy of the approved 85-table catalogue. Preserve names, parent/version foreign keys, independent recording/operative pointers, proof/private-evidence fields, indexes, immutable history and forced row security. Extensions and roles are provisioned by a separate local development administrator; application connections are neither owners nor BYPASSRLS users.

Only the foundation's authenticated identity and scoped technical administration reads receive narrow policies. API/worker roles receive no arbitrary domain writes. Structural invariants, sealed collections and independent-human checks gain database enforcement. Feature-specific legal, evidence, spatial, signing, Fabric and recovery acceptance remains a prerequisite to enabling its later mutation entry point. A blocked path is not recorded as a passing business workflow test.

Migration impact: first bootstrap creates an empty isolated synthetic database. Upgrades are transactional and repeatable; destructive downgrade of history is refused. The Phase 3 catalogue/SQL/dictionary remain historical design references. Foundation additions are separately catalogued with matching SQL and dictionary; no competing domain model or renamed entity is introduced.

## ADR-021 — Authenticated database context and immutable collection seals

Add `foundation.context_keys` and `foundation.collection_seals` as private infrastructure tables. Their matching catalogue, SQL and dictionary accompany Phase 5. A client-set session variable is insufficient proof of identity. The API verifies OIDC, then signs a short-lived context bound to the database backend, transaction, issuer/subject and key identifier using HMAC-SHA-256. A narrowly privileged SECURITY DEFINER boundary verifies it against a protected key, and resolves the currently active local user. RLS revalidates the signed context; changing a GUC, replaying it in another transaction or directly querying the key table cannot impersonate another principal.

The context key is a server-to-database technical credential, not a legal signing key, Fabric identity or JWT issuer key. It is generated locally into ignored restricted files and loaded into the private key table by the deployment operator. API/worker roles cannot read the table or assume the guard/owner role. Definer functions use fixed search paths and explicit grants. Production custody/rotation requires managed secret provisioning.

Collection seals bind a named immutable parent collection to its frozen database membership digest. Trusted future mutation procedures must validate evidence before sealing. Insert/update/delete after sealing is rejected, including attempts through privileged fixture connections. Seal digests are internal database evidence and never substitute for ADR-009 commitments or file hashes. No public endpoint can create a seal.

Migration impact: these two additive infrastructure tables do not alter historical proof bytes, legal records or Phase 3 entity mappings. No runtime role gains table ownership or a blanket authenticated-user RLS policy.

## ADR-022 — OIDC validation and synchronous foundation services

Use FastAPI/Pydantic v2, SQLAlchemy 2 and Psycopg 3 with synchronous transaction units in FastAPI's worker threads. This avoids an unvalidated Windows asynchronous database-loop dependency. Use explicit trusted issuer/JWKS configuration, fixed RS256 acceptance, audience/expiry/issued-at/access-token-type validation, bounded key caching and safe key rotation. JWT role strings do not grant registry authority. Keycloak deployment, sessions, MFA policy and measured revocation propagation remain Phase 6; sensitive legal commands remain unavailable until fresh assurance and their current-grant guards exist.

Version `/api/v1` application routes; health endpoints describe process/database readiness only. Error bodies retain the Phase 2 safe envelope and correlation ID. Logs use an explicit field allowlist and never serialize tokens, request bodies, SQL parameters or raw exception text. Browser cookie authentication and CSRF/session flows are not replaced with custom passwords.

Migration impact: no earlier application API is deployed. These are new foundation contracts, with no domain write/public verification route and no fake-success external adapter.
