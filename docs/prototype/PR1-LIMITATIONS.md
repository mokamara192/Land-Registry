# PR1 limitations register

Release candidate **PR1-RC1**. This register lists what Prototype Release 1 does **not**
do or has **not** proven. It is the companion of `PR1-M10-RELEASE-CHECKLIST.md` and
`PR1-M10-COMPLETION.md`, and is binding on how PR1 may be described.

> **PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE SYSTEM.** PR1 is a demonstration on
> synthetic data. Technical completion is not legal approval, institutional
> endorsement or production authorisation.

**Approved classification (2026-10-25):** SL-DLRBVP Prototype Release 1 — COMPLETE / DEMO
READY — **LOCAL SYNTHETIC-DATA DEMO READY — NOT PRODUCTION READY.**

## 0. Hard deployment boundary (placeholder secrets)

PR1-RC1 was validated with 7 of 9 `.env` secrets still equal to the public
`.env.example` placeholders (`POSTGRES_PASSWORD`, `KEYCLOAK_ADMIN_PASSWORD`,
`KEYCLOAK_DEMO_USER_PASSWORD`, `KEYCLOAK_WEB_CLIENT_SECRET`,
`KEYCLOAK_TEST_CLIENT_SECRET`, `WEB_SESSION_SECRET`, `S3_SECRET_KEY`).
`FABRIC_COUCHDB_PASSWORD` (rotated in M10) and `FABRIC_ADAPTER_TOKEN` are not placeholders.
Keeping them for the M10 baseline was an approved decision: `.env` is Git-ignored and
untracked, the environment is private and local, and the data is synthetic.

Before this stack is shared with another person, made reachable from another machine,
connected to a wider LAN/WAN, hosted publicly, or promoted toward pilot or production,
**every remaining placeholder or default secret must be replaced with a strong unique
secret, and the affected services (PostgreSQL, Keycloak, web, object store) must be
re-provisioned and re-validated.** While those placeholders remain active, PR1-RC1 must
not be described as network-deployment-ready.

## 0a. Limitations that must stay visible

- `ANDROID NATIVE FIELD VALIDATION PENDING`; the Android release build (APK/AAB) is not
  validated.
- `IOS DEVICE VALIDATION PENDING`.
- **SCREEN-READER VALIDATION NOT PERFORMED**; manual keyboard-only review not performed;
  no formal WCAG compliance claim.
- Full clean install on an independent second stack not verified.
- Object-storage backup/restore not fully proven.
- Fabric production disaster recovery and high availability not proven; production
  Fabric/PKI/HSM topology is out of PR1.
- Rate limiting is single-instance and in-process.
- Mobile screenshot suppression: NOT IMPLEMENTED.
- Legal and institutional questions: **LEGAL VALIDATION REQUIRED**.
- Placeholder credentials must be rotated before sharing or network exposure (§0).
- Unresolved environmental finding: one PostgreSQL crash and automatic recovery occurred
  during M10 testing. No data loss was detected; the rerun, the integrity check, the
  backup/restore and the final release verification all passed. **The root cause is
  unknown** (PR1-M10-COMPLETION F7).

---

## 1. PR1 Demo Ready is not Production Ready

| | PR1 Demo Ready (what PR1-RC1 claims) | Production Ready (not claimed) |
|---|---|---|
| Data | Synthetic users, parcels, documents and certificates only | Real citizens, parcels and evidence under data-protection law |
| Legal effect | None. Every certificate says so | A legally defined registration process and title |
| Authority | "SL-DLRBVP Prototype Registry Authority" (fictional) | A mandated institution |
| Blockchain | Development Fabric network, two synthetic orgs, one Raft orderer, cryptogen identities | Production PKI/HSM, multi-orderer HA, governed consortium |
| Deployment | One Docker Compose host, plain HTTP on localhost | Hardened, TLS-terminated, monitored, multi-instance |
| Validation | Automated tests, scripted demonstrations, one developer machine | Penetration test, load test, accessibility audit, legal review, pilot |

Future production hardening, none of which PR1 performs: legal and institutional
validation; integration with real land-administration institutions; HSM-backed production
PKI and Fabric CA; HA Fabric (multiple orderers and peers per org) and disaster recovery;
shared session and rate-limit stores (e.g. Redis) or gateway rate limiting; observability
(metrics, tracing, alerting) and SIEM; automated, monitored backups with restore drills;
production TLS everywhere and HSTS; an independent penetration test; a formal WCAG audit
with assistive-technology users; performance and load testing; national CRS and cadastral
validation (ADR-0009); production data governance (retention, DPIA, access review).

## 2. Legal and institutional — LEGAL VALIDATION REQUIRED

- Land-registration authority and the legal process for first registration.
- Legal effect, format, signature and stamp requirements of a certificate.
- Conveyancing and transfer rules, including transferee consent, which PR1 does not model.
- Survey authority, surveyor licensing and survey accuracy standards.
- What counts as ownership evidence; the `PROOF_OF_CLAIM` document rule is a placeholder.
- Institutional responsibilities (which body approves, records, revokes, audits).
- Interest vocabulary (`FREEHOLD_SOLE`, …) and share rules are placeholders.
- Cadastral CRS policy: PR1 measures in EPSG:32628 (UTM 28N) for the Western Area only;
  nationwide multi-zone handling is deferred (ADR-0009, Open).

## 3. Functional scope limits (approved narrowings)

- S-11 (ADR-0017): only one sole current owner transferring the whole share to one
  transferee. No partial shares, multiple sellers or buyers, subdivision, inheritance,
  mortgages, leases, easements, trusts or corporate workflows.
- S-10 (ADR-0016): certificates for anchored registrations only; one live certificate per
  parcel.
- Single applicant per registration application.
- No public parcel-reference search; public verification is by opaque certificate
  reference or certificate number only.
- No production notification infrastructure (in-app notification rows only).
- District scoping: officers are not restricted to their district; `district_admin` is a
  read-and-administer role, not a district-scoped approver.

## 4. Platform validation

| Platform | Status |
|---|---|
| Android | `ANDROID NATIVE FIELD VALIDATION PENDING`. No Android SDK, emulator or device exists on the PR1-M10 machine. Metro release bundles build; no APK/AAB was produced and nothing ran on a device (GNSS, SQLCipher, keychain, reboot/monotonic clock, offline sync on hardware) |
| iOS | `IOS DEVICE VALIDATION PENDING`. No macOS/Xcode. A Metro iOS bundle builds; that is not native validation |
| Web | Server-rendered portal verified by HTTP-level end-to-end scripts; not exercised in a real browser engine in M10 |

## 5. Accessibility

- Automated static checks only (`infrastructure/scripts/web_release_checks.py a11y`):
  structure, labels, alt text, landmarks, headings, focus styles, error announcements.
- Manual keyboard-only walkthrough: **NOT PERFORMED** (no interactive browser in the
  validation environment).
- **SCREEN-READER VALIDATION NOT PERFORMED.**
- No WCAG conformance is claimed. Full validation needs manual testing with assistive
  technologies and an expert review.
- Mobile app accessibility is not validated (no device).

## 6. Security

- Plain HTTP on localhost. No TLS, so no HSTS (the API sends HSTS only on HTTPS requests;
  the portal sends none). Session cookies are `Secure` in the production-mode image.
- Web CSP needs `script-src 'unsafe-inline'` (Next.js inline bootstrap). A nonce-based CSP
  is production hardening.
- Rate limiting is in-process and single-instance (`SlidingWindowLimiter`), keyed on the
  connecting address; behind the web BFF all portal-originated public checks share the
  portal's address. Production needs a shared store or gateway-level limiting.
- The web session store is process memory: single web instance only; a restart signs
  everyone out (`docs/security/SESSION-STORE.md`).
- Screenshot suppression on mobile: **NOT IMPLEMENTED**. Not required for the PR1
  synthetic-data demo; recorded as a production security gap.
- The API runtime image contains the test suite and test tooling (tests run inside it
  by design); no credentials are baked in. Production would split build and runtime images.
- Development Fabric identities come from cryptogen and live in a Docker volume; the
  adapter's client key is not HSM-protected.
- The `sl-dlrbvp-test-harness` Keycloak client (password grant) exists for automated
  tests; it must be deleted outside the prototype.
- On the PR1-M10 validation machine, 7 of the 9 secrets in `.env` still equal the
  shipped `.env.example` placeholders: `POSTGRES_PASSWORD`, `KEYCLOAK_ADMIN_PASSWORD`,
  `KEYCLOAK_DEMO_USER_PASSWORD`, `KEYCLOAK_WEB_CLIENT_SECRET`,
  `KEYCLOAK_TEST_CLIENT_SECRET`, `WEB_SESSION_SECRET` and `S3_SECRET_KEY` (only
  `FABRIC_ADAPTER_TOKEN` and the M10-rotated `FABRIC_COUCHDB_PASSWORD` differ; checked by
  key name, values never printed). These placeholder values are public in the repository.
  They are acceptable only for a local, synthetic-data demo on a machine that others
  cannot reach, and **must be replaced before the environment is shared, exposed on a
  network or promoted** (SECURITY.md, secret rotation).
- No independent penetration test.

## 7. Blockchain

- Hash-only anchoring; PostgreSQL is the system of record and Fabric is evidence.
- Single development network on one host: one orderer (no Raft HA), one peer per org.
- PR1 does **not** prove production Fabric disaster recovery, multi-orderer high
  availability or HSM-backed identity recovery. M10 proves persistence across container
  restarts and recovery from outages only.
- Restoring an older database keeps anchors verifiable (the ledger is append-only and
  kept); records anchored after that backup remain on the ledger with no database row.
  Resetting the ledger (`fabric_network.py reset --destroy-ledger`) makes every existing
  database anchor verify `ANCHOR_NOT_FOUND`.

## 8. Backup and recovery

- PostgreSQL: `pg_dump -Fc` backup and restore into a separate database are proven in
  M10 (`infrastructure/scripts/db_backup.py`). No automated schedule, retention or
  off-host copy.
- Object storage (SeaweedFS): persistence across restarts and reference integrity are
  verified; a full object-storage backup/restore was **not** performed in M10 (limitation).
  Certificate PDFs and evidence are never deleted by the application.
- Fabric ledger volumes are not backed up by any PR1 tool.
- Keycloak realm state lives in its own database on the same PostgreSQL server and is not
  part of the registry dump.

## 9. Operations and performance

- One Compose host; no Kubernetes (by decision), no HA for any service.
- Performance figures in M10 are a prototype-scale smoke on one developer machine, for
  spotting hangs and gross regressions. They are not capacity claims.
- No observability stack beyond structured logs and health/readiness endpoints.
- One unexplained PostgreSQL backend exit (code 2) was observed during M10 testing while a
  test ran migrations on a scratch database; the server recovered automatically, no data
  was lost and the suite passed on rerun. The root cause was not determined
  (`PR1-M10-COMPLETION.md` finding F7).
- On the PR1-M10 machine Git is not installed on the host: a session wrapper
  (`%TEMP%\kiro\bin\git.cmd`) runs Git inside a container. This is an environment fact of
  that machine, not a project requirement; standard Git is expected elsewhere.

## 10. External integrations

None. No real identity registry, payment, SMS/e-mail, cadastral survey system, court or
land-administration system is connected. All are out of PR1.
