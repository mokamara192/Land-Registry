# DEMO-GUIDE — SL-DLRBVP PR1

**Status:** Outline set at PR1-M0. PR1-M4 adds a verified citizen application/demo
scenario, PR1-M5 the surveyor scenario, PR1-M6 the officer review and registration
scenarios (Demos 0c, 0d), PR1-M7 the ledger scenario (Demo 0e) and PR1-M8 the certificate
scenario (Demo 0f; PR1-M8 — COMPLETE) below; the
complete cross-role demonstration remains finalised in
PR1-M10 once later milestone screens exist. Demos 0c/0d consume seeded cases; to repeat
them, restore the pre-demo database backup (the seed adds its M6 cases only once).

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

## 2. Prerequisites (to be finalised in M10)

- Docker Desktop or Docker Engine with Compose v2, 16 GB RAM available.
- `docker compose --profile core up -d`, then the Fabric network script, then the seed
  loader. Exact commands land with the installation guide in M10.
- One Android device or emulator with the development build installed. Android is the
  approved hands-on platform for PR1 (ADR-0011); any feature not exercised on iOS is
  labelled `IOS DEVICE VALIDATION PENDING` and must not be presented as iOS-validated.
- Two browser profiles: one signed in as an officer, one signed out for public
  verification.
- Health check green for API, PostGIS, Keycloak, MinIO and the Fabric gateway.

---

## 3. Seed dataset

Districts are **Western Area Urban** and **Western Area Rural**, with clearly labelled
synthetic/demo boundaries and synthetic parcels. Say this out loud during the demo: the
boundaries are not authoritative administrative geometry.

Per master prompt §14: 2 districts, 3–5 communities, 1 national administrator,
2 district officers, 2 surveyors, 4 citizens, 5–10 parcels, 2 completed registrations,
1 pending registration, 1 ownership transfer, 1 overlapping parcel attempt, and
1 invalid certificate scenario. All records flagged synthetic. Credentials are documented
in M10 and are prototype-only values.

---

## 4. Demo scenarios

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
   (illustrative only) and the captured points. Accept the survey.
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
Needs migration `0010`, the seeded database, and the `fabric` profile. Say first: *the
ledger holds hashes only; the registration lives in the registry database; nothing here
is a legal title.*

1. `python blockchain/scripts/fabric_network.py bootstrap` — show the channel join, the
   chaincode commit approved by **both** synthetic organisations, and `SELF-TEST PASSED`
   (a District Land Authority identity is refused write access).
2. `python blockchain/scripts/fabric_network.py status` — two peers, one orderer,
   `landchannel` height, `landregistry 1.0.0` committed.
3. Set `FABRIC_ENABLED=true`, run `docker compose --profile core --profile fabric up -d
   api anchor-worker`. Open http://localhost:3000/status: `Hyperledger Fabric` is *up*
   and marked optional.
4. `docker logs sl-dlrbvp-anchor-worker` — the worker discovered the already registered
   parcels (including seeded `SL-WAU-996005`) and anchored each one.
5. As `fatmata.officer`, open the parcel page of `SL-WAU-996005`: ledger status
   **ANCHORED**, the record reference `reg:v1:…`, the 64-hex Fabric transaction ID, block
   number and the record fingerprint (`payloadSha256`).
6. Point out what is *not* there: no name, no contact detail, no geometry on the ledger.
7. Click **Verify against the ledger** → *Verified: the record, its snapshot and the
   ledger entry agree* (`MATCH`). The verification is in the audit trail.
8. Register a new case end to end (Demo 0c). On its parcel page the status is `PENDING`
   or already `ANCHORED` a few seconds later — registration did not wait for the ledger.
9. Click **Create integrity record now** on a parcel that is not yet anchored → anchored
   inline with a real transaction ID.
10. Request it again (API `POST …/ledger/anchor`): `replayed: true`, same transaction ID —
    idempotent; the chaincode would also answer `ALREADY_ANCHORED`.
11. Outage: `docker compose --profile fabric stop fabric-orderer fabric-peer-nla
    fabric-peer-dla`.
12. Register another case: approval still succeeds; the parcel is `REGISTERED`.
13. Its parcel page shows **FAILED_RETRYABLE** with *Last problem: the prototype ledger
    could not be reached* and the next retry time. Readiness stays `ready`.
14. Verify an anchored parcel during the outage → `LEDGER_UNAVAILABLE`, nothing changed.
15. `docker compose --profile fabric start fabric-orderer fabric-peer-nla fabric-peer-dla`.
16. Within the backoff window the worker reconciles and anchors the queued parcel; the
    page shows `ANCHORED`.
17. Sign in as `admin.national` → http://localhost:3000/admin/blockchain: ledger
    reachable, counts per state, recent attempts with error classes.
18. API `GET /api/v1/blockchain/parcels/{id}/anchor` (national admin): the exact
    ledger argument and the attempt log (`RECONCILE NOT_ON_LEDGER`, `SUBMIT FAILED`, …,
    `SUBMIT COMMITTED`).
19. As the citizen, the application shows only *Integrity record created* — no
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
*this is a prototype certificate from synthetic data; it is not a legally binding land
title, and the ledger holds only its fingerprint.*

1. Sign in at http://localhost:3000/sign-in as `fatmata.officer` (land officer).
2. Review queue → the registered application → its parcel (`/officer/parcels/<id>`).
   Ledger status **ANCHORED** with its 64-hex transaction ID (M7).
3. Click **Verify against the ledger** → `MATCH`. A certificate requires this.
4. Show the **Prototype certificate** card: *Eligible for a new certificate: Yes*,
   registration ledger status `ANCHORED`, registration verification `MATCH`. Explain that
   the server decides eligibility (problem codes are listed when it says No).
5. Click **Issue prototype certificate**. The portal redirects to
   `/officer/certificates/<id>` with *Prototype certificate issued…* or *Prototype
   certificate prepared and its PDF stored…* (pending ledger confirmation).
6. Refresh until the status badge reads **ISSUED** (worker or inline delivery, normally a
   few seconds). Explain: `ISSUED` is written only after Fabric confirms the commit.
7. Show the certificate number `SLP-YYYY-XXXX-XXXX` (random, not sequential), the
   snapshot facts, *Certificate date (generated)* and *Issued (ledger confirmed)*.
8. Show **Ledger commitments**: `ISSUE`, `ANCHORED`, `IssueCertificate`, a real 64-hex
   transaction ID, block number, confirmation time, attempts.
9. Show the history: `PREPARED`, `PDF GENERATED`, `ANCHOR REQUESTED`, `ISSUED`.
10. Click **Download PDF**. Show the diagonal watermark, "PROTOTYPE — NOT A LEGALLY BINDING
    LAND TITLE" at top and bottom, "SL-DLRBVP Prototype Registry Authority" described as
    fictional, no crest, seal or signature, the QR, the verification address, the
    template version `pr1-certificate-v1` in the footer and the LEGAL VALIDATION REQUIRED
    text.
11. `Get-FileHash -Algorithm SHA256 <downloaded.pdf>` → equals *PDF SHA-256* on the page
    (PowerShell prints upper-case hex). That hash is what the ledger holds.
12. Click **Verify certificate against the ledger** → `MATCH` (snapshot, stored PDF,
    ledger record and registration agree).
13. Point out the QR card: the QR holds only `<base>/verify/<32-char reference>`; no name,
    status or ledger data. A land officer is **not** offered *Revoke*.
14. Citizen: sign in to the mobile app as `aminata.citizen`, open the registered
    application → **Prototype certificate**: number, *Issued — verifiable*, certificate
    date, *Integrity record created*, no transaction ID or hash.
    `ANDROID NATIVE FIELD VALIDATION PENDING`, `IOS DEVICE VALIDATION PENDING`: until a
    native build exists, show the same data via `GET /api/v1/me/certificates` with the
    citizen's token.
15. Tap **Open certificate PDF**: the app obtains a 2-minute signed API link and hands it
    to the device's viewer (no storage URL). Same native-validation labels apply.
16. Scan the QR on the PDF with a phone (or open the address in a signed-out browser
    profile). `/verify/<reference>` shows **VALID prototype certificate**, no login.
17. Show the projection: certificate number, parcel reference, **masked** owner name
    (e.g. `A***** K*****`), district/community, area, registration date, certificate
    date, valid from, issuing authority, *Ledger integrity: Matches the prototype ledger
    integrity record*, the prototype disclaimer. No
    transaction ID, internal id or storage location.
18. On `/verify`, enter the certificate number → the same **VALID** result.
19. Open `/verify/` followed by 32 `A` characters → *Not a valid prototype certificate*
    (generic `INVALID`), with no detail.
    Unknown and unissued references look identical.
20. On the verification page, **Check this PDF file** with the genuine download →
    *File check: MATCH*. The file was checked in memory and not stored.
21. Make a modified copy (`Copy-Item c.pdf modified.pdf; Add-Content modified.pdf 'x'`)
    and check it → *File check: MISMATCH*. Explain: an altered PDF can carry a genuine
    QR, so compare the displayed details and use the file check.
22. Sign out; sign in as `admin.national` (national administrator) and open the same
    `/officer/certificates/<id>`. *Revoke* is offered only to this role.
23. Revoke with reason `SYNTHETIC_TEST` and an explanation. The page shows the **REVOKED**
    banner with reason, time and actor; the explanation stays off the ledger (only its
    SHA-256 is committed).
24. Commitments now list `REVOKE` → `ANCHORED` with its own transaction ID; history adds
    `REVOKED` and `REVOCATION ANCHORED`. The `ISSUE` record, the snapshot and the PDF are
    unchanged: **Download PDF** still returns the original bytes with the same SHA-256.
25. Reload the public page → *REVOKED — do not rely on this certificate*. Re-check the genuine PDF →
    *MATCH*, with the warning that the certificate is revoked.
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
   review → **Submit transfer request**. Status: *Submitted - waiting for an officer*.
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
   superseded. Ibrahim's app: the parcel is listed; the incoming transfer shows *Approved*.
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

## 5. Closing points

- The complete 28-step lifecycle ran against real services: real PostGIS spatial
  operations, a real Hyperledger Fabric transaction, and a genuinely offline survey.
- No personal data was written to the ledger; only hashes and references.
- Ownership history was preserved, not overwritten.
- What remains for production is listed in `PR1-SCOPE.md` §2, and every legal uncertainty
  is marked **LEGAL VALIDATION REQUIRED**.

---

## 6. Troubleshooting

To be completed in M10 alongside the installation guide: service start-up order, Fabric
network reset, seed reload, device pairing for the mobile demo, and common failure modes.
