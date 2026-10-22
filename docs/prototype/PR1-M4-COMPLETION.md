# PR1-M4 completion report — Citizen Land Registration Application & Document Workflow

**Status: PR1-M4 COMPLETE.**

> **PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE.** M4 data, documents and
> geography are synthetic. A submitted application is not a registered parcel, ownership
> interest, certificate, survey assignment, blockchain record or legal determination.
> **LEGAL / ADMINISTRATIVE VALIDATION REQUIRED** before any real-world workflow.

## Baseline commit

The verified M4 baseline commit SHA is **`3e52c112524bb0b52cc6bd833bffe6226dc81732`**
(`feat: complete PR1 M4 citizen application workflow`). This completion record is
committed immediately after the baseline because a Git commit cannot contain its own SHA.
It does not begin PR1-M5.

## Delivered workflow

- **Identity and BOLA:** immutable `citizen_profiles.keycloak_subject` mapping to a
  synthetic `persons` record, direct `applicant_subject` ownership predicate, capability
  guards and server-side parent/document ownership checks. Client-supplied owner, bucket,
  object key, hash, status and application reference are rejected or ignored.
- **Application lifecycle:** server-generated immutable `APP-YYYY-NNNNNN` references;
  partial `DRAFT` save/resume; recomputed `READY_FOR_SUBMISSION`; immutable `SUBMITTED`.
  Every mutable action uses optimistic `expectedVersion` concurrency. Submission is
  idempotent for one `Idempotency-Key`; a different key after submission receives 409.
- **Submission snapshot and history:** submitted applicant/contact values are preserved in
  submitted snapshot fields. Append-only application events record draft, readiness,
  document and submission state changes; M4 creates an internal submission notification.
- **Private evidence:** the API owns the bounded upload path: magic-byte validation for
  PDF/JPEG/PNG, configured size cap, server SHA-256, opaque private `DOCUMENTS` key,
  storage HEAD verification and metadata persistence. Post-upload failure triggers
  compensating object deletion. Draft deletion is retryable
  `ACTIVE -> REMOVE_PENDING -> REMOVED`; submitted evidence is immutable.
- **Provisional location only:** an optional M4 Polygon uses the M3 validation
  infrastructure and is stored only on the application. It never creates or changes an
  authoritative M3 parcel geometry.
- **Mobile citizen flow:** the shared React Native screen lists/paginates own applications,
  starts and resumes drafts, sends explicit `null` for field clearing, shows readiness,
  uploads from a readable local `file://` URI, retries submission with one idempotency key,
  and reconciles a 409 by reloading a successfully submitted record. No document-picker or
  navigation dependency was added.
- **M4 migrations:** additive revisions `0003_citizen_application_flow`,
  `0004_m4_community_guard` and `0005_m4_legacy_reference_guard`; the last safely
  backfills legacy M3 submission snapshots and advances current-year reference allocation.
  M4 downgrade deliberately refuses to silently destroy document/event history.

## Verification evidence

| Area | Check | Result |
|---|---|---|
| Schema/readiness | Rebuilt image, `db-migrate`, live readiness | exit 0; expected Alembic revision `0005_m4_legacy_reference_guard` reported ready |
| API format | `ruff format --check` | exit 0; **67 files already formatted** |
| API lint | `ruff check` | exit 0; all checks passed |
| M4 database integrity | `tests/db/test_m4_application_constraints.py` | **11 passed** |
| M4 live workflow | real Keycloak/API/S3 `test_applications_api.py` | **11 passed** |
| API regression suite | `python -m pytest -q` with real integration credentials | exit 0; completed 100%; one documented existing audience-mapper skip |
| Mobile static checks | TypeScript and ESLint | both exit 0 |
| Mobile unit tests | Jest | **46 passed** in 4 suites |
| Mobile bundles | Metro release bundle Android and iOS | both exit 0; module-resolution warning only, no native/device claim |
| Health | `pnpm health` | exit 0; all required dependencies ready, schema revision 0005 and real Keycloak token verified; Fabric correctly skipped before M7 |
| Git ignore audit | `git-ignore-audit.ps1` through the repository Git shim | passed; no real `.env` tracked or staged |
| Secret audit | `secret-audit.ps1` | **30/30 passed** |

## Known limitations and intentionally deferred work

- Native Android Gradle/device validation is **PENDING**. iOS build/device/simulator
  validation is **PENDING — `IOS DEVICE VALIDATION PENDING`**. Metro bundles and shared
  tests do not prove native launch, document URI access or picker behavior.
- The M4 URI upload boundary accepts only a readable local `file://` URI. There is no
  native document picker or offline document queue until a pinned, two-platform dependency
  is approved and natively validated.
- Document requirements default to `PROOF_OF_CLAIM`; this is a prototype configuration,
  not an asserted Sierra Leone statutory checklist.
- No field surveying/offline survey implementation (M5), officer approval or authoritative
  parcel/ownership registration (M6), Fabric anchoring (M7), certificates (M8), or transfer
  behavior (M9) is implemented by M4.
- The existing prototype web session-store limitation remains unchanged: it is process-local
  and valid only for one web process.

## Findings resolved during validation

- Draft PATCH initially produced a PostgreSQL ambiguous-parameter 500 when geometry was
  omitted. The query now casts the optional GeoJSON parameter before testing it for null.
- Submitted-document DELETE initially opened a router pre-read transaction before the
  deletion service began its transaction. The redundant pre-read was removed; the service
  retains the parent/document/BOLA checks and now returns the intended immutable response.
- The live test used an installed HTTPX version whose `.delete()` helper did not accept
  `json=`. Assertions now use `client.request("DELETE", ...)`.
- Final Ruff checks found and corrected a seed SQL line-length issue, two obsolete migration
  suppressions and test import/string formatting.

PR1-M4 is complete. Stop here for approval; do not begin PR1-M5 automatically.
