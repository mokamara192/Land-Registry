# Backend foundation

FastAPI modular monolith through Phase 6. Start with the [current identity runbook](../../docs/phase-6/development-runbook.md), [identity/API contracts](../../docs/phase-6/identity-api-and-security.md) and [foundation database boundary](../../docs/phase-5/backend-architecture.md).

- `app/core`: explicit settings, safe errors and allowlisted request logging.
- `app/modules/identity`: OIDC access tokens/live session verification, scoped access administration and leased session-revocation worker.
- `app/infrastructure`: pooled PostgreSQL transactions and authenticated database context.
- `migrations`: ordered Alembic revisions, frozen Phase 3 model and additive foundation SQL.
- `tests`: cryptographic unit tests, HTTP contracts and real PostgreSQL adversarial tests.
- `scripts/lock_dependencies.py`: explicit maintenance task that freezes an already reviewed installation report; normal installation uses `requirements.lock`.

Database roles/extensions are provisioned separately by the isolated development helper. Application startup never creates tables or runs migrations. Runtime connections have no direct registry writes; narrow reviewed identity functions permit synthetic provisioning/grant changes only. There are no implemented parcel, survey, transfer, certificate, public-verification, evidence-provider or Fabric-adapter services yet. Use the identity `.runtime/api.env`; the preserved Phase 5 environment lacks the required live introspection credential configuration.
