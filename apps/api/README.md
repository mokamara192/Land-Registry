# Backend foundation

FastAPI modular monolith through Phase 8. Start with the [registration runbook](../../docs/phase-8/development-runbook.md), [registration contracts](../../docs/phase-8/registration-api-and-security.md), [parcel/GIS contracts](../../docs/phase-7/parcel-api-and-security.md), [identity/API contracts](../../docs/phase-6/identity-api-and-security.md) and [foundation database boundary](../../docs/phase-5/backend-architecture.md).

- `app/core`: explicit settings, safe errors and allowlisted request logging.
- `app/modules/identity`: OIDC access tokens/live session verification, scoped access administration and leased session-revocation worker.
- `app/modules/parcels`: guarded provisional preparation, immutable history, indicative geometry analysis and private bounded map/search APIs.
- `app/modules/registration`: immutable applications, assigned review, survey/evidence gates, notices/objections, independent approval and atomic synthetic registration with separate legal/proof/certificate status.
- `app/infrastructure`: pooled PostgreSQL transactions and authenticated database context.
- `migrations`: ordered Alembic revisions, frozen Phase 3 model and additive foundation SQL.
- `tests`: cryptographic unit tests, HTTP contracts and real PostgreSQL adversarial tests.
- `scripts/lock_dependencies.py`: explicit maintenance task that freezes an already reviewed installation report; normal installation uses `requirements.lock`.

Database roles/extensions are provisioned separately by the isolated development helper. Application startup never creates tables or runs migrations. Runtime connections have no direct registry writes. Guarded identity, parcel and registration functions retain the development/test key gate. Migrations 0009–0011 add registration coordination, immutable snapshots and explicit role revision 3 while preserving applied 0001–0008. The current head is `0011_registration_proof_read`. Survey/evidence ingestion, real legal policy, Fabric confirmation, certificate issuance, notifications and clients remain separate gates/phases. Use the identity `.runtime/api.env` with live introspection. See the Phase 8 runbook for the full suite, actual Keycloak workflow and safe preservation checks.

## Phase 9 field intake

The reviewed field module adds scoped device enrollment, signed offline grants, private resumable evidence, exact Ed25519 submissions, receipts and bounded synchronization deltas. Use the [Phase 9 runbook](../../docs/phase-9/development-runbook.md) for the additional hash-pinned Python dependencies, current migration head, live-introspection/evidence environment and real-provider validation. Receipt acceptance is transport intake only; professional survey and legal decisions remain separate.
