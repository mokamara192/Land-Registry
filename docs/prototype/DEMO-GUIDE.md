# DEMO-GUIDE — SL-DLRBVP PR1

**Status:** finalised at PR1-M10 for release candidate **PR1-RC1**. Start with §2
(preparation), §3 (demo data) and **Demo M — the master demonstration** (§4, first
entry). Demos 0–0g are the per-milestone deep dives; the M0-era outlines (Demos 1–6) are
kept at the end for traceability and are superseded by Demo M and Demos 0c–0g. Demos
0c/0d consume seeded cases; to repeat them, use the reset in §6.

> PROTOTYPE DEMONSTRATION. Every user, parcel, document and certificate is synthetic.
> Nothing shown registers land or creates a legally binding title.
> **LEGAL VALIDATION REQUIRED** on all workflow and certificate details.

---

## 1. Opening statement for every demo

Read this before starting, so nobody leaves with the wrong impression:

> This is a technical prototype of the Sierra Leone Digital Land Registry and Blockchain
> Verification Platform. It demonstrates how the production system would work, using the
> production architecture and technology stack. All data is synthetic. It does not
> legally register land, it does not issue legally binding titles, and the blockchain
> record is an integrity check, not a legal determination of ownership. The deferred-scope
> list in PR1-SCOPE.md shows what a production system still requires.

---

## 2. Preparation

1. Stack installed per `docs/development/SETUP.md` §5d (clean install) with
   `FABRIC_ENABLED=true`: `docker compose --profile core --profile fabric up -d` after
   `fabric_network.py bootstrap` (or `start` on an existing ledger).
2. `python infrastructure/scripts/release_verify.py --results <dir outside the repo>`
   must end `RELEASE VERIFICATION PASSED` (health, Fabric, integrity, ledger scan, web
   checks, Keycloak, audits). Do not demonstrate on a stack that fails it.
3. Prepare fresh demo records (§3): run the M10 release proof once. It takes a few
   minutes and writes the references to use into `<results>/m10-evidence/`.
4. Two browser profiles: one for officers/administrators, one signed out for the public
   verification page.
5. Mobile: there is **no native build** in PR1-RC1 (`ANDROID NATIVE FIELD VALIDATION
PENDING`, `IOS DEVICE VALIDATION PENDING`). Present the citizen and surveyor steps
   through the same API calls the shared app makes (the release proof does exactly that),
   and say so. Never present them as validated on a device.
6. Read the opening statement (§1) aloud.

### Accounts (all synthetic)

| Username          | Role           | Used for                                              |
| ----------------- | -------------- | ----------------------------------------------------- |
| `aminata.citizen` | citizen        | applicant and first owner                             |
| `ibrahim.citizen` | citizen        | transferee                                            |
| `musa.surveyor`   | surveyor       | field survey                                          |
| `fatmata.officer` | land_officer   | review, registration, certificates, transfer approval |
| `saidu.district`  | district_admin | read-only administration (cannot decide)              |
| `admin.national`  | national_admin | ledger dashboard, certificate revocation, access administration |
| `noroles.test`    | none           | proves authentication alone grants nothing            |
| `officer.wau`     | land_officer   | PR2-M1: WAU cases only; cannot approve (no grant)     |
| `officer.war`     | land_officer   | PR2-M1: WAR cases only, with registrar grants         |
| `district.war`    | district_admin | PR2-M1: WAR district; manages WAR surveyor/officer memberships |
| `lfc.audit`       | legal_finance_compliance | PR2-M1: WAU audit trail and registry summary; PR2-M2: reads the register, records and releases restrictions |
| `registrar.wau`   | land_officer   | PR2-M1/M2: WAU registrar grants, incl. `right:register`, `right:end`, `restriction:apply` |
| `lfc.finance`     | legal_finance_compliance | PR2-M1: finance grants only (workflows not built yet) |
| `admin.checker`   | national_admin | PR2-M1: second administrator (administers `admin.national`) |

PR2-M1 jurisdiction demo (synthetic): sign in as `officer.wau` and open a WAR case link
directly — the portal shows the API's refusal (`outside_jurisdiction`) and the review
queue lists WAU cases only. As `admin.national`, open **Users and memberships**, pick
`lfc.finance`, grant `report:read` with a reason, then sign in as `lfc.finance`: the
**Registry summary** opens at once; revoke it and it closes on the next page load. Every
step appears in **Compliance → Audit trail**.

Staff entry point: open http://localhost:3000 (public landing page) and choose
**Staff sign in**. That goes straight to the SL-DLRBVP sign-in form: Keycloak's login
page with the `sl-dlrbvp` theme, carrying the prototype banner and the placeholder
authority label. Opening a protected page while signed out lands on the same form.
`/sign-in` remains as the place where sign-in errors are reported. After sign-in the portal opens the broadest workspace the account's current permissions open (`/portal`
forwards: national administrators → `/admin`; land officers and district administrators → `/officer`;
legal/finance/compliance → `/compliance`;
citizens, surveyors and `noroles.test` → `/not-authorised`, because they use the mobile
app). The header then shows the signed-in name, role, **My workspace** and **Sign out**.

Every staff page uses the same workspace frame: a side navigation that follows the role,
a page header with breadcrumbs and status, and content panels. Detail pages keep the
decision forms in a panel on the right.

- The navigation is built from the account's current permissions (PR2-M1), the same
  list the page guards and the API use.
- Land officers see **Overview**, **Review queue** and **Ownership transfers**; district
  administrators see **Overview**, **Review queue**, **Users and memberships** and
  **Compliance**.
- National administrators see **Overview**, **Ledger anchoring**, **Ownership
  transfers**, **Users and memberships**, **Organizations** and **Compliance**.
- Legal/finance/compliance users see **Compliance** (overview, and the audit trail and
  registry summary only when granted).
- The overview counts are totals returned by the API.
- A district administrator's overview states that approval decisions belong to a land
  officer. This follows the server's capabilities; the API enforces it.

They share `KEYCLOAK_DEMO_USER_PASSWORD` from your local `.env`. That value is never in
Git. For a live demo in front of others, set a **temporary** demo password in `.env`,
re-run `docker compose --profile core run --rm --no-deps keycloak-init`, share it out of
band, and change it again afterwards.

---

## 3. Demo data

Districts are **Western Area Urban** and **Western Area Rural**, with clearly labelled
synthetic boundaries. Say this out loud: the boundaries are not authoritative
administrative geometry.

**Seeded on every fresh database** (`db-seed`, idempotent): 2 districts, synthetic
communities, parcels `SL-WAU-900001..900005` and `SL-WAR-900006/900007` (touching,
isolated, duplicate/overlap/touching survey drafts), ownership fixtures, one citizen
draft `APP-2026-990001`, and six officer review cases `APP-2026-996001..996006`
including the registered parcel `SL-WAU-996005` and the overlap case F.

**Created on demand by the M10 release proof** (records anchored on the real ledger, so
they cannot be seeded deterministically; the references are printed and written to
`m10-evidence/m10-demo-dataset.json` and `m10-vertical-evidence.json`):

| Demo state                                                    | Record                                                                                         |
| ------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| Citizen ready for a new registration                          | `aminata.citizen` (any time)                                                                   |
| Application requiring a survey                                | `applicationRequiringSurvey`                                                                   |
| Surveyor task, not yet captured                               | `openSurveyorTask`                                                                             |
| Conflict / overlap case (acceptance refused)                  | `m10-conflict-case.json`                                                                       |
| Registered, anchored parcel with a VALID certificate          | `validCertificate`                                                                             |
| Revoked certificate                                           | `revokedCertificate`                                                                           |
| Transferred parcel, superseded certificate, VALID replacement | `registeredAnchoredParcelWithTransfer`, `supersededCertificate`, `replacementValidCertificate` |
| Genuine and tampered PDF fixtures                             | `m10-demo-genuine.pdf`, `m10-demo-tampered.pdf` (results directory, never in Git)              |

Command (one-off API container, current source, results outside the repository):

```powershell
docker compose --profile core run --rm --no-deps -e KEYCLOAK_TEST_CLIENT_SECRET `
  -e KEYCLOAK_DEMO_USER_PASSWORD -e FABRIC_ADAPTER_TOKEN -e FABRIC_ENABLED=true `
  -e M10_EVIDENCE_DIR=/test-results -v "<results>:/test-results" api sh -c `
  "python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 & sleep 8; python -m pytest tests/integration/test_m10_release_vertical.py -q -s"
```

(Set the three credential variables in the shell first, from `.env`; they are passed by
name only.)

---

## 4. Demo scenarios

### Demo M — PR1-RC1 master demonstration (PR1-M10)

The complete PR1 lifecycle in 36 steps (plus step 13a, the PR2-M3 technical QA gate, from
migration `0015`), proven end to end by
`tests/integration/test_m10_release_vertical.py` against real Keycloak, PostGIS, object
storage and Fabric (results in `PR1-M10-COMPLETION.md`). Present it live with the screens
below; where no native app exists, show the API response the app would display.

| #     | Step                                                   | Where                                        | Expected                                                  |
| ----- | ------------------------------------------------------ | -------------------------------------------- | --------------------------------------------------------- |
| 1     | Citizen logs in                                        | mobile app (API) as `aminata.citizen`        | `/api/v1/me` lists role `citizen`                         |
| 2–4   | Start application, upload synthetic evidence, submit   | mobile app (API)                             | `APP-YYYY-NNNNNN`, document SHA-256, status `SUBMITTED`   |
| 5     | Officer starts review                                  | `/officer/queue` → application               | `UNDER_REVIEW`                                            |
| 6     | Officer assigns surveyor                               | application page, _Assign survey_            | survey `ASSIGNED`                                         |
| 7     | Surveyor downloads the task                            | mobile app (API `GET /surveys/assigned`)     | task listed                                               |
| 8–10  | Offline capture: GPS points, photo, notes              | mobile app (device: PENDING)                 | points time-stamped before upload; photo stored privately |
| 11–12 | Reconnect and sync; a lost acknowledgement is replayed | outbox (API)                                 | `replayed: true`, no duplicate points or photo            |
| 13    | PostGIS validates                                      | survey submit                                | `geometryValid`, `CLEAR`, area/perimeter in EPSG:32628    |
| 13a   | PR2-M3: technical QA by another surveyor (SoD-2)       | `/survey-qa/surveys/<id>` as `surveyor.wau`  | `QA_APPROVED`; the capturer's own QA attempt is 403       |
| 14    | Officer reviews and accepts the survey                 | `/officer/surveys/<id>`                      | accepted (offered only after QA approval)                 |
| 15–17 | Officer approves; parcel and initial ownership created | application page                             | parcel `REGISTERED`, one current 1/1 interest             |
| 18–19 | Registration anchored; verifies                        | parcel page, _Verify against the ledger_     | 64-hex tx id; `MATCH`                                     |
| 20–22 | Certificate PDF generated, hash anchored, `ISSUED`     | parcel page → certificate page               | `SLP-…`, ISSUE commitment `ANCHORED`                      |
| 23    | QR / public verification                               | signed-out browser `/verify/<ref>`           | **VALID**, owner masked                                   |
| 24–25 | Genuine PDF vs tampered copy                           | _Check the PDF file_                         | **MATCH** / **MISMATCH**                                  |
| 26    | Current owner requests transfer                        | mobile app (API) with Ibrahim's `RCP-…` code | `SUBMITTED`                                               |
| 27–29 | Officer approves; ownership closes and opens           | `/officer/transfers/<id>`                    | previous interest CLOSED · TRANSFER, new one CURRENT      |
| 30–31 | Transfer anchored; verifies                            | transfer workspace                           | tx id; `MATCH`                                            |
| 32    | Previous certificate                                   | public page of the old QR                    | **SUPERSEDED** (not INVALID)                              |
| 33–35 | Replacement generated, anchored, valid                 | transfer workspace → new certificate         | new `SLP-…` **VALID**; old one points to it               |
| 36    | Ownership history                                      | parcel page                                  | two ownership periods, opened/closed/opened               |

### Failure demonstrations (§42–48 of the M10 brief)

| Failure                     | How                                                                                                                    | Expected                                                                                                                    |
| --------------------------- | ---------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| Fabric outage               | `python blockchain/scripts/fabric_scenarios.py outage` (and `m9` for transfers)                                        | registration/transfer still succeed in PostgreSQL; anchors `FAILED_RETRYABLE`, no invented tx id; after restart they anchor |
| Unknown transaction outcome | `fabric_scenarios.py restart` / `m8` / `m9` (crash after a real commit)                                                | the next worker finds the transaction on the ledger; no second write                                                        |
| Public `UNAVAILABLE`        | `fabric_scenarios.py m10`                                                                                              | a genuine certificate reads **UNAVAILABLE** while the ledger is down (never INVALID), **VALID** after                       |
| GIS conflict                | conflict case from §3 (or seeded case F)                                                                               | acceptance refused `parcel_conflict` (OVERLAP); approval cannot be forced                                                   |
| Unauthorised actions        | citizen approving, surveyor approving a transfer, Ibrahim opening Aminata's application, signed-out access to evidence | 403 / 403 / 403-404 / 401                                                                                                   |
| Tampered certificate        | `m10-demo-tampered.pdf` on the verification page                                                                       | **MISMATCH**; the genuine file **MATCH**                                                                                    |
| Superseded certificate      | old QR after the transfer                                                                                              | **SUPERSEDED** with the successor number; the replacement **VALID**                                                         |

Run in order. Each lists what to show and what it proves.

### Demo 0 — Citizen application (PR1-M4)

1. Sign in as synthetic citizen `aminata.citizen` in the shared mobile app.
2. Start a new application; show its server-generated `APP-YYYY-NNNNNN` reference and
   `DRAFT` state.
3. Save a partial description, reopen it, then complete the required prototype details.
4. Enter a readable local `file://` URI for a synthetic PDF and upload it. Explain that the
   server checks magic bytes, bounded size and SHA-256; the UI never exposes an object key.
5. Review the `READY_FOR_SUBMISSION` state and submit once. Retry with the same pending
   key to demonstrate idempotent recovery and the preserved `SUBMITTED` tracking record.
6. State explicitly: no parcel, ownership, certificate, survey task or blockchain record
   has been created.

**Proves:** the M4 citizen-only draft/document/submission boundary and its prototype
limitation. It does not demonstrate later M5–M9 behavior.

### Demo 0b — Surveyor offline field workflow (PR1-M5)

1. Sign in as synthetic surveyor `musa.surveyor` in the shared mobile app while online and
   download the assigned survey task. Point out that the task carries only survey and
   location context, never unrelated citizen data.
2. Go offline. Capture at least three GNSS points and a note; show each point's accuracy
   band labelled **PROTOTYPE FIELD-QUALITY THRESHOLD — SURVEYING AUTHORITY VALIDATION
   REQUIRED**, and the neutral local boundary sketch with its advisory checks.
3. Attach a synthetic photo by durable local file URI (live camera capture is deferred).
4. Show the outbox holding `SYNC_POINTS → UPLOAD_PHOTO → SUBMIT_SURVEY` with pending state.
5. Reconnect and drain the outbox. Show the server PostGIS validation result and the
   `SUBMITTED_FOR_REVIEW` state; retry a job to show idempotent replay creates no duplicate.
6. State explicitly: the survey is not approved, no parcel or ownership is registered and
   no certificate or blockchain record exists.

**Proves:** the M5 assigned-surveyor capture/sync/submit boundary in shared code and on the
server. Running this on a device is **ANDROID NATIVE FIELD VALIDATION PENDING** and
**IOS DEVICE VALIDATION PENDING**: no native build has been produced in the prototype
environment, so this demo cannot yet be performed on hardware.

### Demo 0c — Officer review and prototype registration (PR1-M6)

Needs a migrated (`0009`) and seeded database and the rebuilt `web` image.

1. Sign in to http://localhost:3000/officer as `fatmata.officer`. Point out the server
   authorisation check, then open **Review queue** and filter by reference `APP-2026-9960`.
   Explain that drafts never appear here.
2. Open `APP-2026-996001` (`UNDER_REVIEW`) and its survey. Show the PostGIS validation
   (authoritative), the measurement in EPSG:32628, the boundary map with its text legend
   (illustrative only) and the captured points. From PR2-M3 (migration `0015`) **Accept**
   is offered only after technical QA: first run the QA as `surveyor.wau` in the portal
   (`/survey-qa`, **Start QA**, then **Approve QA**; Demo PR2-M3 below), reload the page,
   then accept the survey.
3. Back on the application, show that **Approve and register** is now offered (the
   server's `allowedActions`). Choose an interest type, noting **LEGAL VALIDATION
   REQUIRED**, and approve.
4. Open the registered parcel. Show the **PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE**
   notice, `NOT_ANCHORED`, the single 1/1 `INITIAL_REGISTRATION` interest and the
   ownership history. State explicitly: no blockchain transaction, certificate or QR code
   exists yet (M7/M8).
5. Show the workflow history and audit trail on the application: every transition with
   actor and capability.

**Proves:** the M6 decision chain is server-authorised end to end, and registration is
one atomic record set. It does not prove M7–M9 behaviour.

### Demo 0d — Correction, rejection and the registration-time conflict check (PR1-M6)

1. Open `APP-2026-996004`: revision 1 is `CORRECTION_REQUESTED` and immutable; revision 2
   is `ASSIGNED` to the same surveyor with the correction reason as instructions.
2. Open `APP-2026-996003`: the rejected survey evidence is retained and the case is back
   `UNDER_REVIEW`.
3. Open `APP-2026-996006` (`SURVEY_ACCEPTED`) and try to approve it. Its accepted boundary
   overlaps the registered seed parcel `SL-WAU-996005`, so the registration-time PostGIS
   check refuses it with `parcel_conflict` and nothing is written.
4. Reject `APP-2026-996002` with a reason (required). Show that no parcel or ownership was
   created, and that the citizen sees only the status label and the reason.
5. Optional: sign in as `saidu.district` (`district_admin`) and show that cases are
   readable but no decision form is offered.

Seeded documents are metadata only, so downloading one shows "evidence not available".
Run `infrastructure/scripts/web-officer-e2e.ps1` for the automated equivalent on fresh
cases (it does not consume the seeded demo cases, except for attempting F, which is
refused and unchanged).

### Demo 0e — Ledger integrity records on a real Fabric network (PR1-M7)

Needs migration `0010`, the seeded database, and the `fabric` profile. Say first: _the
ledger holds hashes only; the registration lives in the registry database; nothing here
is a legal title._

1. `python blockchain/scripts/fabric_network.py bootstrap` — show the channel join, the
   chaincode commit approved by **both** synthetic organisations, and `SELF-TEST PASSED`
   (a District Land Authority identity is refused write access).
2. `python blockchain/scripts/fabric_network.py status` — two peers, one orderer,
   `landchannel` height, `landregistry 1.0.0` committed.
3. Set `FABRIC_ENABLED=true`, run `docker compose --profile core --profile fabric up -d
api anchor-worker`. Open http://localhost:3000/status: `Hyperledger Fabric` is _up_
   and marked optional.
4. `docker logs sl-dlrbvp-anchor-worker` — the worker discovered the already registered
   parcels (including seeded `SL-WAU-996005`) and anchored each one.
5. As `fatmata.officer`, open the parcel page of `SL-WAU-996005`: ledger status
   **ANCHORED**, the record reference `reg:v1:…`, the 64-hex Fabric transaction ID, block
   number and the record fingerprint (`payloadSha256`).
6. Point out what is _not_ there: no name, no contact detail, no geometry on the ledger.
7. Click **Verify against the ledger** → _Verified: the record, its snapshot and the
   ledger entry agree_ (`MATCH`). The verification is in the audit trail.
8. Register a new case end to end (Demo 0c). On its parcel page the status is `PENDING`
   or already `ANCHORED` a few seconds later — registration did not wait for the ledger.
9. Click **Create integrity record now** on a parcel that is not yet anchored → anchored
   inline with a real transaction ID.
10. Request it again (API `POST …/ledger/anchor`): `replayed: true`, same transaction ID —
    idempotent; the chaincode would also answer `ALREADY_ANCHORED`.
11. Outage: `docker compose --profile fabric stop fabric-orderer fabric-peer-nla
fabric-peer-dla`.
12. Register another case: approval still succeeds; the parcel is `REGISTERED`.
13. Its parcel page shows **FAILED_RETRYABLE** with _Last problem: the prototype ledger
    could not be reached_ and the next retry time. Readiness stays `ready`.
14. Verify an anchored parcel during the outage → `LEDGER_UNAVAILABLE`, nothing changed.
15. `docker compose --profile fabric start fabric-orderer fabric-peer-nla fabric-peer-dla`.
16. Within the backoff window the worker reconciles and anchors the queued parcel; the
    page shows `ANCHORED`.
17. Sign in as `admin.national` → http://localhost:3000/admin/blockchain: ledger
    reachable, counts per state, recent attempts with error classes.
18. API `GET /api/v1/blockchain/parcels/{id}/anchor` (national admin): the exact
    ledger argument and the attempt log (`RECONCILE NOT_ON_LEDGER`, `SUBMIT FAILED`, …,
    `SUBMIT COMMITTED`).
19. As the citizen, the application shows only _Integrity record created_ — no
    transaction ID, no hash. A citizen calling `/parcels/{id}/ledger` gets 403.
20. Tamper evidence: `pytest tests/integration/test_m7_fabric_ledger.py -k tampered`
    edits a **disposable scratch copy** and verification reports `MISMATCH`
    (live record ≠ snapshot) against the real ledger. Never edit the demo database.
21. Close: no certificate or QR code exists yet (PR1-M8 will require `ANCHORED` first);
    `fabric_network.py reset --destroy-ledger` would destroy the development ledger and
    is never part of a normal start.

**Proves:** S-08 for registrations (AC-16 ledger part, AC-26 anchoring). Real Fabric
transactions only; failure handling and reconciliation are visible. It does not prove
certificate or transfer anchoring (M8/M9). **LEGAL VALIDATION REQUIRED** on evidentiary
use.

### Demo 0f — Prototype certificate, QR, public verification and revocation (PR1-M8)

Status: **PR1-M8 — COMPLETE.** Needs migration
`0011`, the upgraded Fabric network (`landregistry` 1.1.0, adapter 0.2.0; SETUP.md §5b),
`FABRIC_ENABLED=true` and the anchor worker running. Set `PUBLIC_VERIFICATION_BASE_URL` to
an address the phone can reach **before** issuing: the QR is frozen into the PDF. Use a
parcel registered from an application submitted by `aminata.citizen` (Demos 0–0c, or a
case created by `web-officer-e2e.ps1`); the seeded `SL-WAU-996005` belongs to a seed-only
citizen, so it works for steps 1–9 and 13–27 but not for the citizen view. Say first:
_this is a prototype certificate from synthetic data; it is not a legally binding land
title, and the ledger holds only its fingerprint._

1. At http://localhost:3000 choose **Staff sign in** and sign in as `fatmata.officer` (land officer).
2. Review queue → the registered application → its parcel (`/officer/parcels/<id>`).
   Ledger status **ANCHORED** with its 64-hex transaction ID (M7).
3. Click **Verify against the ledger** → `MATCH`. A certificate requires this.
4. Show the **Prototype certificate** card: _Eligible for a new certificate: Yes_,
   registration ledger status `ANCHORED`, registration verification `MATCH`. Explain that
   the server decides eligibility (problem codes are listed when it says No).
5. Click **Issue prototype certificate**. The portal redirects to
   `/officer/certificates/<id>` with _Prototype certificate issued…_ or _Prototype
   certificate prepared and its PDF stored…_ (pending ledger confirmation).
6. Refresh until the status badge reads **ISSUED** (worker or inline delivery, normally a
   few seconds). Explain: `ISSUED` is written only after Fabric confirms the commit.
7. Show the certificate number `SLP-YYYY-XXXX-XXXX` (random, not sequential), the
   snapshot facts, _Certificate date (generated)_ and _Issued (ledger confirmed)_.
8. Show **Ledger commitments**: `ISSUE`, `ANCHORED`, `IssueCertificate`, a real 64-hex
   transaction ID, block number, confirmation time, attempts.
9. Show the history: `PREPARED`, `PDF GENERATED`, `ANCHOR REQUESTED`, `ISSUED`.
10. Click **Download PDF**. Show the diagonal watermark, "PROTOTYPE — NOT A LEGALLY BINDING
    LAND TITLE" at top and bottom, "SL-DLRBVP Prototype Registry Authority" described as
    fictional, no crest, seal or signature, the QR, the verification address, the
    template version `pr1-certificate-v1` in the footer and the LEGAL VALIDATION REQUIRED
    text.
11. `Get-FileHash -Algorithm SHA256 <downloaded.pdf>` → equals _PDF SHA-256_ on the page
    (PowerShell prints upper-case hex). That hash is what the ledger holds.
12. Click **Verify certificate against the ledger** → `MATCH` (snapshot, stored PDF,
    ledger record and registration agree).
13. Point out the QR card: the QR holds only `<base>/verify/<32-char reference>`; no name,
    status or ledger data. A land officer is **not** offered _Revoke_.
14. Citizen: sign in to the mobile app as `aminata.citizen`, open the registered
    application → **Prototype certificate**: number, _Issued — verifiable_, certificate
    date, _Integrity record created_, no transaction ID or hash.
    `ANDROID NATIVE FIELD VALIDATION PENDING`, `IOS DEVICE VALIDATION PENDING`: until a
    native build exists, show the same data via `GET /api/v1/me/certificates` with the
    citizen's token.
15. Tap **Open certificate PDF**: the app obtains a 2-minute signed API link and hands it
    to the device's viewer (no storage URL). Same native-validation labels apply.
16. Scan the QR on the PDF with a phone (or open the address in a signed-out browser
    profile). `/verify/<reference>` shows **VALID prototype certificate**, no login.
17. Show the projection: certificate number, parcel reference, **masked** owner name
    (e.g. `A***** K*****`), district/community, area, registration date, certificate
    date, valid from, issuing authority, _Ledger integrity: Matches the prototype ledger
    integrity record_, the prototype disclaimer. No
    transaction ID, internal id or storage location.
18. On `/verify`, enter the certificate number → the same **VALID** result.
19. Open `/verify/` followed by 32 `A` characters → _Not a valid prototype certificate_
    (generic `INVALID`), with no detail.
    Unknown and unissued references look identical.
20. On the verification page, **Check this PDF file** with the genuine download →
    _File check: MATCH_. The file was checked in memory and not stored.
21. Make a modified copy (`Copy-Item c.pdf modified.pdf; Add-Content modified.pdf 'x'`)
    and check it → _File check: MISMATCH_. Explain: an altered PDF can carry a genuine
    QR, so compare the displayed details and use the file check.
22. Sign out; sign in as `admin.national` (national administrator) and open the same
    `/officer/certificates/<id>`. _Revoke_ is offered only to this role.
23. Revoke with reason `SYNTHETIC_TEST` and an explanation. The page shows the **REVOKED**
    banner with reason, time and actor; the explanation stays off the ledger (only its
    SHA-256 is committed).
24. Commitments now list `REVOKE` → `ANCHORED` with its own transaction ID; history adds
    `REVOKED` and `REVOCATION ANCHORED`. The `ISSUE` record, the snapshot and the PDF are
    unchanged: **Download PDF** still returns the original bytes with the same SHA-256.
25. Reload the public page → _REVOKED — do not rely on this certificate_. Re-check the genuine PDF →
    _MATCH_, with the warning that the certificate is revoked.
26. Outage (scratch database, real ledger stopped and restarted):
    `python blockchain/scripts/fabric_scenarios.py certificate-outage`. It shows a
    prepared certificate staying `PENDING_ANCHOR` (public `INVALID`) during the outage,
    a new issue request refused because the registration `MATCH` cannot be confirmed
    (`registration_verification_ledger_unavailable`), registrations untouched, and after
    restart the certificate reconciled to `ISSUED` / `VALID`. Ends with
    `SCENARIO certificate-outage: PASSED` or `FAILED`.
27. Close: nothing here transfers ownership; `SUPERSEDED` is reached only through an M9
    transfer (Demo 0g). LEGAL VALIDATION REQUIRED on the certificate format, authority,
    signatures, disclosure level and the evidential meaning of a verification result.

### Demo 0g — Prototype ownership transfer, supersession and replacement (PR1-M9)

Status: **PR1-M9 — COMPLETE** (ADR-0017, Accepted). Needs migration `0012`,
the upgraded Fabric network (`landregistry` 1.2.0, adapter 0.3.0; SETUP.md §5c),
`FABRIC_ENABLED=true` and the anchor worker running. **A transfer here is a prototype
workflow record, not a legally binding conveyance; it does not transfer land.**

1. Start from a parcel registered for `aminata.citizen` with an ISSUED certificate
   (Demos 0c, 0e, 0f). Note its public verification page: `VALID`.
2. As `ibrahim.citizen` on the mobile app, open **My parcels and transfers** and read the
   recipient code `RCP-XXXX-XXXX-XXXX`. It reveals no contact details.
3. As `aminata.citizen`, open the same section: the parcel is listed with
   **Request a transfer**. Enter Ibrahim's code → the app shows only a **masked** name →
   review → **Submit transfer request**. Status: _Submitted - waiting for an officer_.
   Nothing about ownership, certificates or the ledger has changed.
4. Optional refusals: Ibrahim trying to transfer Aminata's parcel (API) → 403; a second
   request for the same parcel → `transfer_already_pending`; Aminata can cancel only now.
5. As `fatmata.officer`, open **Ownership transfers** (`/officer/transfers`), open the
   request: parties, request snapshot hash, full ownership history, warnings, and only the
   actions the server allows. **Start review**, then **Approve ownership transfer**.
6. The workspace now shows: previous interest **CLOSED · TRANSFER**, new interest
   **CURRENT** (source `TRANSFER`), the previous certificate **SUPERSEDED**, and the ledger
   record with a real 64-hex transaction id and block number. Within seconds the
   **replacement certificate** appears as ISSUED (or use **Issue replacement certificate**).
7. Public verification of the **old** certificate: **SUPERSEDED — do not rely on this
   certificate**, "Replaced by certificate SLP-…". The **new** certificate: **VALID**, owner
   masked. The old PDF still checks as the original file, but superseded.
8. Aminata's app: the parcel is no longer listed; her old certificate remains visible as
   superseded. Ibrahim's app: the parcel is listed; the incoming transfer shows _Approved_.
9. **Verify transfer against the ledger** on the workspace → MATCH.
10. Failure behaviour (optional, from the host): `python blockchain/scripts/fabric_scenarios.py m9`
    — approvals while the ledger is down keep the new owner and record the registration
    check as `LEDGER_UNAVAILABLE`; the ledger record and the replacement follow after
    recovery. A worker crash after a real commit is reconciled without a second write.

**Proves:** S-11 in its PR1 form (§3c of PR1-SCOPE) end to end on real Fabric.
**Does not prove:** any legal effect, consent, multi-party or partial transfers. Mobile
steps are `ANDROID NATIVE FIELD VALIDATION PENDING` / `IOS DEVICE VALIDATION PENDING`
(shared code is tested with Jest only). LEGAL VALIDATION REQUIRED.

**Proves (once gates pass):** S-09 and S-10 as narrowed in `PR1-SCOPE.md` §3b. Real Fabric
transactions only. Development topology only (single orderer, no production CA/HSM).

### M0 outlines (superseded by Demo M and Demos 0c–0g; kept for traceability)

### Demo 1 — New registration (the core vertical slice)

1. Citizen logs in on the mobile app and starts a land application.
2. Enters property details and uploads two documents.
3. Submits; status timeline shows `SUBMITTED`.
4. Officer logs in on the web portal, opens the application, reviews documents.
5. Officer assigns a surveyor with instructions and a due date.
6. Surveyor sees the task appear on the device.
7. Surveyor captures boundary points, a photo and notes; syncs.
8. Server validates the geometry and returns area, perimeter and a no-overlap report.
9. Officer reviews the parcel on the map and approves.
10. Parcel is registered, ownership created, Fabric transaction submitted, certificate
    issued.
11. Citizen opens the certificate on the device.

**Proves:** AC-04 to AC-10, AC-14 to AC-19. Show the audit trail and the blockchain
transaction view afterwards for AC-16 and AC-26.

### Demo 2 — Offline survey

1. Put the device in airplane mode.
2. Open a previously downloaded survey task.
3. Capture boundary points, a photo and notes; save.
4. Force-quit and relaunch the app, still offline — data is intact and encrypted.
5. Show the sync badge reading `OFFLINE` with pending jobs.
6. Restore connectivity; watch the outbox drain through `SYNCING` to `SYNCED`.
7. Trigger a forced duplicate retry; show that no duplicate survey is created.

**Proves:** AC-07, AC-08, AC-09.

### Demo 3 — Overlap detection

1. Submit a survey deliberately overlapping an already-registered parcel.
2. Show the server's `BLOCKING` overlap report with the intersecting area and the
   affected parcel code.
3. Show the officer's approve action disabled with the reason displayed.
4. Optionally submit a self-intersecting polygon to show the validity rejection.

**Proves:** AC-11, AC-12, AC-13, AC-32.

### Demo 4 — QR verification

M0 outline. The M8 implementation is Demo 0f: the encumbrance flag and the RBAC full-name
view are not part of the M8 public page.

1. In a signed-out browser, scan or open the certificate QR from Demo 1.
2. Verification page returns `VALID`, showing parcel ID, certificate number, registration
   and certificate status, area, general location, blockchain integrity status and the
   encumbrance flag.
3. Point out that the **owner's name is masked** (`M****** O**** K*****`) and that no
   contact details, addresses, coordinates, documents or officer notes are exposed.
4. Sign in as the owner in the other browser profile and show the full name appearing
   under RBAC — the same record, two disclosure levels.

**Proves:** AC-19, AC-17, and data minimisation per ADR-0010.

### Demo 5 — Ownership transfer

1. The Demo 1 owner requests a transfer to another seeded citizen.
2. Automatic checks run: current ownership, parcel status, restrictions.
3. Officer reviews and approves.
4. Show ownership history listing both owners with correct dates.
5. Show the Fabric transfer transaction.
6. Show the new certificate, then re-scan the old QR — it now returns `SUPERSEDED` with a
   pointer to the successor.

**Proves:** AC-22 to AC-25, AC-33.

### Demo 6 — Tampered certificate

M0 outline. In M8 there is no seeded tampered certificate; Demo 0f steps 20–21 show the
file check (`MISMATCH` for an altered file).

1. Verify the altered certificate from the seeded invalid-certificate scenario.
2. System detects the hash mismatch against the ledger anchor and returns `INVALID`.
3. Contrast with the `VALID` result from Demo 4.

**Proves:** AC-20, and the practical value of anchoring.

---

### Demo PR2-M2 — landholding groups, rights register and restrictions

PROTOTYPE, synthetic data; not a legally binding land title. Needs migration `0014` and
the identity seed (grants for `registrar.wau`, `lfc.audit`).

1. As `officer.wau`: **Groups and rights → Landholding groups → Register a group**
   (`/register/groups`): FAMILY, district WAU, an evidence reference. Open it; **Find a
   person** ("Synthetic"), add two members, appoint a PRIMARY representative.
2. Appoint another person with **Replace the current PRIMARY representative**: the first
   representative stays in the table as ENDED with the reason; the history lists both.
3. Record consent evidence from a member. The notice states it is never counted.
4. Open a registered WAU parcel (`/officer/parcels/<id>` → **Rights register**, or
   `/register` and enter the reference). The PR1 owner appears as an **OWNERSHIP** right
   (PR1 ownership) that cannot be ended here.
5. As `registrar.wau`: register an **Occupancy / use** right held by the group, then end it
   (it stays, with CREATED and ENDED events). **Family / community ownership** on this
   parcel is refused (`ownership_share_exceeded`): the PR1 owner holds the whole.
6. Record an **Administrative restriction** affecting the OWNERSHIP right: shown as
   *recorded only*; it does not block a PR1 transfer. As `lfc.audit`, release it.
7. As `officer.war`: the WAU group and parcel register are refused
   (`outside_jurisdiction`) and the WAU group is absent from the WAR list. A citizen is
   sent to `/not-authorised`.

Automated equivalent: `tests/integration/test_pr2m2_register.py`, and the transfer with a
recorded restriction on the real ledger in `tests/integration/test_m9_fabric_transfers.py`.

### Demo PR2-M3 (increment 1) — technical survey QA before registry review

PROTOTYPE, synthetic data. Who may QA or certify a survey and the QA tolerances: **LEGAL
VALIDATION REQUIRED**. Needs migration `0015` and the identity seed (QA grants for
`surveyor.wau`, `surveyor.war`). Increment 1 had no QA web pages, so the steps below use
the API with a token for `surveyor.wau` (password grant on the prototype-only
`sl-dlrbvp-test-harness` client, as the integration tests do); from increment 2 the
portal pages at the end of this demo do the same.

1. Take a submitted WAU survey (for example the survey of `APP-2026-996001`, or one
   captured by `musa.surveyor`). On `/officer/surveys/<id>` as `fatmata.officer`: status
   `SUBMITTED_FOR_REVIEW`, and **Accept** is not offered.
2. As `musa.surveyor` (the capturer): `GET /api/v1/survey-qa/queue` is 403 (no QA grant).
   A surveyor who holds the QA grant but captured the survey is refused with
   `qa_forbidden` (`assigned_surveyor_cannot_qa`), by the API and by PostgreSQL.
3. As `surveyor.wau`: `GET /api/v1/survey-qa/surveys/<id>` shows the server's QA checks
   (point count, validity, self-intersection, area/perimeter in EPSG:32628, overlap;
   accuracy and photo evidence as warnings) and `allowedActions` `["START_QA"]`.
   `POST …/start` with `{"expectedSurveyVersion": <captureVersion>}`, then
   `POST …/approve` with the same version and an `Idempotency-Key`: `QA_APPROVED`.
4. As `surveyor.war`: the same survey is `outside_jurisdiction` (403).
5. Reload `/officer/surveys/<id>`: status `QA_APPROVED`, **Accept** is offered; accept and
   continue with Demo 0c step 3. QA approval alone never registered anything.
6. `python -m app.ops.survey_qa_report` (in the `api` container) lists the legacy
   classification: ACCEPTED PR1 surveys are "Accepted under PR1 (pre-QA)", never
   QA-approved.

Automated equivalent: `tests/integration/test_pr2m3_survey_qa.py` and step `13a` of
`tests/integration/test_m10_release_vertical.py`.

From increment 2 the same QA runs in the portal: sign in as `surveyor.wau`, open
**Survey QA** (`/survey-qa`), open the survey, **Start QA**, then **Approve QA** (the
capturer `musa.surveyor` is refused the page; the forms appear only when the server
lists them). `infrastructure/scripts/web-officer-e2e.ps1` drives exactly these forms.

### Demo PR2-M3 (increment 2) — resurvey case, field evidence, boundary PROPOSAL (never applied)

PROTOTYPE, synthetic data. Who may order, QA or accept a resurvey, request or review a
boundary correction, and the legal effect of a proposal: **LEGAL VALIDATION REQUIRED**.
Needs migration `0016` and the identity seed. The registered boundary never changes in
this demo.

1. As `fatmata.officer`, open a REGISTERED WAU parcel (`/officer/parcels/<id>`) and its
   **GIS workspace**: authoritative boundary and SHA-256, boundary history (one version),
   status history (back-filled `BACKFILL_0016` row or a trigger row), neighbours in your
   jurisdiction, "Restriction recorded — not enforced by this prototype", "Dispute
   information not available (planned for PR2-M5)". No export button (no grant).
2. **Cadastral quality → Resurvey cases**: open a case for the parcel reference with a
   reason. A second case for the same parcel is refused (`resurvey_case_exists`); a
   PROVISIONAL parcel is refused.
3. Assign the resurvey to `musa.surveyor` (subject id). The surveyor syncs points,
   records field evidence (a marker photo; parties by role, never name) and submits
   through the API (as `tests/integration/test_pr2m3_resurvey.py` does; the mobile app is
   not validated for resurvey cases).
4. On the case page **Accept** is not offered yet. As `surveyor.wau`, run QA in
   `/survey-qa` (the QA page shows the case reference and the field evidence).
5. Back on the case as `fatmata.officer`: **Accept the resurvey** (registry review; the
   case becomes SURVEY_ACCEPTED). The parcel's status, boundary, hash and version count
   are unchanged.
6. **Propose a boundary correction** with a reason: the proposal page shows the
   registered boundary (version 1, unchanged) and the proposed boundary (dotted purple,
   "Proposed — not applied; the registered boundary is unchanged"), both hashes, areas
   and the PR2-M4 / PR2-M10 dependency. There is no approve or apply form.
7. As `fatmata.officer` (the requester) **Start review** is not offered. As
   `registrar.wau`: start review, add a note, reject with a reason (or, as the requester,
   withdraw). The proposal is final; the parcel is still unchanged.
8. As `registrar.wau` (holds `gis:export`), the GIS workspace offers **Export GeoJSON
   (audited)**: layers AUTHORITATIVE_PARCEL, BOUNDARY_HISTORY, NEIGHBOUR, BOUNDARY_PROPOSAL
   with `applied: false`; no owner or contact data.
9. As `officer.war`, the WAU case and proposal pages show HTTP 403 and no record data.
10. Close the case with a reason.

Automated equivalent: `tests/integration/test_pr2m3_resurvey.py`,
`tests/db/test_pr2m3_resurvey.py`, `infrastructure/scripts/web_m1_access_checks.py`.

## 5. Closing points

- The 36-step lifecycle ran against real services: real PostGIS spatial operations, real
  Hyperledger Fabric transactions, private object storage and real identity tokens.
- The surveyor's offline capture was exercised through the app's sync contract, **not on a
  device**: `ANDROID NATIVE FIELD VALIDATION PENDING`, `IOS DEVICE VALIDATION PENDING`.
- No personal data was written to the ledger; only hashes and opaque references.
- Ownership history was preserved, not overwritten.
- PR1 is demo ready, not production ready (`PR1-LIMITATIONS.md` §1). Every legal
  uncertainty is marked **LEGAL VALIDATION REQUIRED**.

---

## 6. Reset and recovery

**Before a demo, take a reset point** (non-destructive):

```powershell
python infrastructure/scripts/db_backup.py backup --out <dir outside the repo> --quiesce
```

**Reset to that point** (DESTRUCTIVE to the registry database; it replaces its content):

```powershell
python infrastructure/scripts/db_backup.py restore --dump <file>.dump --target-db sl_dlrbvp `
  --replace --replace-live-database
```

It stops api, anchor-worker and web, restores, compares every table with the backup
manifest and starts them again. Implications:

- The Fabric ledger is **not** reset and should not be. Every anchor in the restored
  database still verifies `MATCH`, because the ledger is append-only. Records anchored
  after the reset point stay on the ledger with no database row; that is harmless.
- Certificate PDFs and evidence in object storage are never deleted, so every restored
  certificate still has its file.
- Keycloak users are not affected (separate database).
- `fabric_network.py reset --destroy-ledger` is **never** part of a demo reset: it makes
  every existing anchor verify `ANCHOR_NOT_FOUND`.

**Seed only** (non-destructive, idempotent): `docker compose --profile core run --rm db-seed`
re-adds missing seed fixtures; it never resets changed records.

## 7. Troubleshooting

| Symptom                                   | Cause and fix                                                                                                                                             |
| ----------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `health_check.py` fails `identity_usable` | `docker compose --profile core run --rm --no-deps keycloak-init`, then re-check                                                                           |
| Ledger status stays `PENDING`             | Fabric stopped or `FABRIC_ENABLED=false`: `python blockchain/scripts/fabric_network.py status`, then `start`; the worker retries on its own               |
| Public page says **UNAVAILABLE**          | the ledger cannot be read right now; it is not a fraud result. Start Fabric and reload                                                                    |
| Officer page loops to sign-in             | the web session store is in memory: a web restart signs everyone out. Sign in again                                                                       |
| QR on a phone opens nothing               | the QR was frozen with `PUBLIC_VERIFICATION_BASE_URL`; set it to a LAN address **before** issuing                                                         |
| `parcel_conflict` on acceptance           | intended: the boundary overlaps a registered parcel (Demo 0d, conflict case)                                                                              |
| Service start order problems              | `docker compose --profile core up -d` handles it; Fabric needs `fabric_network.py start` (or `bootstrap` on a fresh machine) before the worker can anchor |
| Mobile device pairing                     | not available in PR1-RC1 (no native build)                                                                                                                |
