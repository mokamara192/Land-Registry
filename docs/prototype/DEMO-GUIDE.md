# DEMO-GUIDE — SL-DLRBVP PR1

**Status:** Outline set at PR1-M0. PR1-M4 adds a verified citizen application/demo
scenario, PR1-M5 the surveyor scenario and PR1-M6 the officer review and registration
scenarios (Demos 0c, 0d) below; the complete cross-role demonstration remains finalised in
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
17. Sign in as `national.admin` → http://localhost:3000/admin/blockchain: ledger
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
