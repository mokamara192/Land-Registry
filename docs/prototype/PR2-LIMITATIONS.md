# PR2 limitations register

**Status:** Seeded at PR2-M0 (2026-10-26). Updated by every PR2 milestone. PR2-M1 (§3,
baseline `d565d42`) and PR2-M2 (§4, baseline `604aed5`) are complete; PR2-M3 increment 1
(§5) is committed (`14e4ebd`) and increment 2 (§5a) is implemented and awaiting approval. This
register lists the PR1 limitations PR2 inherits, the boundaries PR2 sets for itself and
what each milestone leaves open.

> **PROTOTYPE.** PR2 is a synthetic-data prototype. It is not production ready, not legally
> authoritative, not government approved and not national deployment ready. Legal and
> institutional questions: **LEGAL VALIDATION REQUIRED**
> ([PR2-M0-PLANNING.md](PR2-M0-PLANNING.md) §17).

## 1. Inherited from PR1-RC1 (still open)

Binding detail: [PR1-LIMITATIONS.md](PR1-LIMITATIONS.md).

| Limitation | PR2 plan |
|---|---|
| 7 of 9 local `.env` secrets equal the `.env.example` placeholders (hard deployment boundary) | New PR2 secrets strong from the start; rotation in M12 (decision D-11) |
| `ANDROID NATIVE FIELD VALIDATION PENDING`; Android release build not validated; this machine has no Android SDK and only Java 27 | D-10 approved on 2026-10-28 **as preparation and planning only** for PR2-M3 (prerequisites: PR2-M0-PLANNING §16a). Nothing is installed yet (re-checked 2026-10-28: `JAVA_HOME` / `ANDROID_HOME` unset, no SDK, no `adb`). Remains pending until a build and device run actually happen |
| `IOS DEVICE VALIDATION PENDING` (no macOS) | Remains pending |
| SCREEN-READER VALIDATION NOT PERFORMED; no WCAG claim | Automated checks per milestone; manual review planned for M12 |
| In-memory web session store; in-process rate limiting; plain HTTP on localhost | Unchanged unless an ADR replaces them |
| No district scoping; `district_admin` not district-bound | **Closed in PR2-M1** (ADR-0019): memberships, scopes and server-side jurisdiction checks |
| No user, role or district administration endpoints, although PR1-SCOPE S-12 lists "user/role/district management" (finding F4, PR2-M0-COMPLETION) | **User, role, membership, jurisdiction and grant administration delivered in PR2-M1.** District/reference-data editing is still not implemented (see §3) |
| No external integrations | MOCK/DISABLED adapters only (ADR-0027) |
| Fabric production HA/DR, PKI/HSM not proven | Out of PR2 |
| Object-storage backup/restore not fully proven | AC2-28 in M12 |
| PR1-M10 F7: one unexplained PostgreSQL crash during testing | Watched (R-14) |

## 2. PR2 boundaries (by design)

- Partial-share transfers, inheritance/succession, multiple parties, subdivision,
  amalgamation, full mortgage/lease/easement lifecycles: **OUT OF PR2 / LEGAL VALIDATION
  REQUIRED** unless separately approved.
- Mortgage/lien, easement and government acquisition notice are placeholder right types.
- No real money, no card data, no real payment, SMS or e-mail provider.
- Durations, thresholds, fees, SLAs and maker-checker switches are configurable prototype
  values, never statutory.
- The system records human decisions on objections and disputes; it never adjudicates.
- Risk flags support human review; they never decide ownership.
- Digitized legacy records never become authoritative without the approval workflow.
- Document `VERIFIED` means checked by a prototype officer, not externally authenticated.

## 3. Added by PR2-M1 (identity, permissions and jurisdiction)

| Limitation | Notes |
|---|---|
| Organizations, memberships, scopes and grants are synthetic; which real office may exercise which power | **LEGAL VALIDATION REQUIRED** |
| No Keycloak user creation from the API or the portal | Accounts come from the provisioner or citizen self-registration; `POST /admin/users/register` links an existing Keycloak user |
| District, chiefdom and community reference data cannot be edited | Seeded; editing not implemented |
| ~~The adjacent-parcel listing (`GET /parcels/{id}/adjacent-parcels`) is not jurisdiction-filtered~~ | **Removed (fixed in PR2-M1, 2026-10-26):** neighbours are filtered to the caller's jurisdiction inside the PostGIS query (`PR2-M1-COMPLETION.md` §11) |
| Ledger diagnostics (`/blockchain/status`, `/blockchain/parcels/{id}/anchor`) are national-only rather than district-filtered | Deliberate fail-closed choice |
| Audit export, audit timeline, `case_id`, session/IP hashes | ADR-0029 parts still Proposed; not implemented |
| Legal/finance/compliance permissions other than audit search and the registry summary (fees, payments, receipts, disputes, restrictions, objections, valuation, investigation export) | Grantable and enforced, but their workflows arrive in later milestones; nothing is simulated |
| The web portal's session cookie keeps the sign-in snapshot | Guards and navigation use the live `/api/v1/me` on every render; the API remains the boundary |
| Mobile role routing for the sixth role | Pure-function Jest test only: `ANDROID NATIVE FIELD VALIDATION PENDING`, `IOS DEVICE VALIDATION PENDING` |

## 4. Added by PR2-M2 (landholding groups and rights registry)

| Limitation | Notes |
|---|---|
| Restrictions are **recorded only** | `restriction_details.enforcement = 'RECORDED_ONLY'` (CHECK). Nothing blocks a transfer or other transaction because of a restriction; enforcement and eligibility arrive with PR2-M5 (ADR-0024). Legal force of a restriction: **LEGAL VALIDATION REQUIRED** |
| Consent / acknowledgment records are evidence only | Never counted; no threshold, quorum or "consent achieved" exists. Consent percentage, quorum, representation thresholds, gender-specific statutory rules and the legal effect of consent: **LEGAL VALIDATION REQUIRED** |
| No maker-checker on `right:register`, `right:end`, `restriction:apply`, `restriction:release` | The matrix marks them MC; the workflow engine is PR2-M4. Until then a single registrar holding the grant acts alone (audited) |
| Group ownership cannot coexist with a whole PR1 owner | `land_rights_ownership_share_total` refuses ownership-category shares above the whole. Every PR1-registered parcel has a whole PR1 owner, so in PR2-M2 a group holds non-ownership rights (occupancy/use, leasehold, easement) on such a parcel; group ownership of newly registered land arrives with the PR2 registration workflow (PR2-M4). Priority between rights: **LEGAL VALIDATION REQUIRED** |
| Only PR1 OWNERSHIP mirrors follow PR1 transfers | Other rights, restrictions and group-held rights are not transferred or ended by a PR1 transfer; group ownership transfer, partial shares, inheritance and mortgage conveyance are out of scope |
| Supporting evidence is a reference and a note | No document upload or verification for groups, members, representatives, rights or consent (documents v2, PR2-M4) |
| Persons cannot be created from the register | Members, representatives and holders are existing synthetic persons; the person search returns only persons linked to a parcel interest, a submitted application or a group in the caller's jurisdiction |
| No citizen view of rights or groups (`right:view_own`, `group:act_as_representative`) | Citizens get 403 on every register route; citizen experience is PR2-M7 |
| No API to inactivate a group or edit reference data | `landholding_groups` supports ACTIVE → INACTIVE in the database; no route uses it. Classifications and right types are configured by migration |
| Certificates and the ledger are unchanged | No certificate v2 (restrictions or group holders on a certificate) and no ledger event for rights (PR2-M10). PR1 anchors and certificates are verified unchanged |
| Duplicate-party review | Deferred to PR2-M9 (ADR-0020 item 7); nothing merges parties |
| Mobile | No mobile change in PR2-M2 |
| Legal meaning | Family land, community land, membership, representative authority, succession and inheritance, priority between rights and encumbrances, mortgage/lien, easement and customary-right effects: **LEGAL VALIDATION REQUIRED** |

## 5. Added by PR2-M3 increment 1 (survey QA gate and registered-parcel status protection)

Increment 1 was committed by the operator in `14e4ebd`. Rows that increment 2 resolved
are marked; §5a lists what increment 2 adds.

| Limitation | Notes |
|---|---|
| QA tolerances and minimums are synthetic | Blocking checks: point count ≥ 3, PostGIS validity, self-intersection, area/perimeter recomputation, interior overlap. Warnings only: accuracy (assignment target, default 5.00 m) and ≥ 1 photo. Real survey standards and tolerances: **LEGAL VALIDATION REQUIRED** |
| Who may QA or certify is synthetic | QA and certification are surveyor grants given to the synthetic `surveyor.wau` and `surveyor.war`. Professional licensing of surveyors and the legal meaning of "certified": **LEGAL VALIDATION REQUIRED** |
| QA is not maker-checker | One QA reviewer decides. Maker-checker on registry decisions arrives with PR2-M4 (ADR-0023) |
| No QA route for an ACCEPTED survey that fails L-1..L-4 | **Resolved by increment 2** (separate append-only legacy QA review). Such a survey keeps its status; if unregistered, registration is refused (`survey_qa_required`) until an APPROVED legacy QA review of the current capture version exists; if registered, it is listed for review only. The dev database has none (235 of 235 ACCEPTED surveys pass L-1..L-4) |
| No web QA screens | **Resolved by increment 2** (`/survey-qa` portal pages) |
| No mobile QA feedback | **Implemented by C-7 (2026-10-31; first version in `c4f733a`, structured follow-up committed separately; §5b).** A return opens a successor revision exactly as a PR1 correction request does; the app shows the reason and the returned revision from the structured `qaFeedback` field |
| Registered parcels cannot change status at all | `sl_parcels_guard` refuses every status change away from REGISTERED (C-5). Lifecycle states (DISPUTED overlay, boundary versions) need PR2-M5 / PR2-M10 and are not implemented |
| Not yet built in PR2-M3 | **Resolved by increment 2** except where §5a says otherwise (OI-9 resolved by the parcel-only resurvey case) |
| Mobile | No mobile code change in increment 1: `ANDROID NATIVE FIELD VALIDATION PENDING`, `IOS DEVICE VALIDATION PENDING` |

## 5a. Added by PR2-M3 increment 2 (legacy QA, resurvey cases, field evidence, status history, GIS workspace, boundary proposals)

Implemented and committed in `e3e9d83` (2026-10-31); PR2-M3 was closed by the owner on
2026-11-02.

| Limitation | Notes |
|---|---|
| Boundary corrections are never applied | A proposal is `REQUESTED` / `UNDER_REVIEW` / `REJECTED` / `WITHDRAWN` only; no approved or applied state, capability or route exists. Applying needs PR2-M4 maker-checker and the PR2-M10 `BOUNDARY_VERSIONED` ledger event (ADR-0022 C-2) |
| No "return" state for a proposal | The accepted W-07 vocabulary has none: a reviewer records a note; the requester withdraws and may propose again |
| Who may order, QA, accept or review is synthetic | `survey:assign` opens cases; `survey:review` decides case surveys; `correction:request` (land officer, district officer) and `correction:review` (land officer) are baselines. Legal authority for resurveys and boundary corrections: **LEGAL VALIDATION REQUIRED** |
| Surveyor chosen by Keycloak subject | The case form takes the surveyor's subject id, as the PR1 assignment form does; the API checks the surveyor's active membership covers the parcel |
| Field evidence is metadata plus an optional file | Evidential weight, witness standing, neighbour acknowledgement meaning: **LEGAL VALIDATION REQUIRED**. Parties are recorded by role only. Files reuse the `SURVEY_PHOTOS` bucket (`field_evidence/` prefix); no virus scanning (prototype) |
| Evidence on submitted surveys is frozen | Survey evidence can be added only while the survey is open for capture; later evidence goes on the case or the proposal |
| Status history before 0016 is not known | One back-filled row per parcel with its status when 0016 ran (`effective_at` from `registered_at` / `created_at`); earlier transitions are not invented |
| DISPUTED overlay unavailable | Shown as "Dispute information not available (planned for PR2-M5)"; never synthetic |
| Restriction overlay is information only | Shown only to `restriction:view` holders and labelled "Restriction recorded — not enforced by this prototype" (enforcement is PR2-M5) |
| GIS export is coarse | One parcel workspace per export (grant-only, audited); no bulk or layer export |
| Map is illustrative | Server-rendered SVG of API GeoJSON; PostGIS is authoritative; no basemap or measuring tools |
| Mobile QA feedback (C-7) not built | **Superseded by §5b** (C-7 implemented in shared code). Resurvey capture and evidence were proven through the API (integration tests), not through the app; whether the app presents a parcel-only RESURVEY assignment correctly is still **not verified** on a device. `ANDROID NATIVE FIELD VALIDATION PENDING`, `IOS DEVICE VALIDATION PENDING` |

## 5b. Added by PR2-M3 C-7 (mobile QA feedback, shared React Native code)

Implemented 2026-10-31. The first version was committed by the operator as `c4f733a`; the
structured-feedback follow-up was committed separately on 2026-11-02 (SHA in
`PR2-M3-COMPLETION.md` §C12). Report: `PR2-M3-COMPLETION.md` Part C.

| Limitation | Notes |
|---|---|
| Feedback arrives only with the next revision | The surveyor contract (`GET /api/v1/surveys/assigned`) lists `ASSIGNED`/`IN_PROGRESS` surveys only. A QA return is shown on the successor revision through the structured `qaFeedback` field (state, returned revision, reason). No endpoint gives a baseline surveyor the QA review record, so the app cannot show the review time, the capture version reviewed, the checks, `QA_IN_REVIEW` or `QA_APPROVED` |
| Registry corrections are not structured | A registry correction request is not a QA return: it carries no `qaFeedback`, and its reason appears only as the ordinary assignment instructions (`CORRECTION REQUESTED (revision N): …`, as in PR1) |
| Submitted revisions are not refreshed | The device copy of a submitted revision stays `SUBMITTED_FOR_REVIEW`; the screen says that QA and registry outcomes are not sent to the device and that an approval is not shown |
| Text-prefix false positives | **Resolved by the C-7 follow-up (2026-10-31):** QA feedback is identified only by the structured, database-derived `qaFeedback` field; instructions that imitate the QA text are shown as ordinary instructions (API, DB and Jest tests). A reason is at most 2,000 characters (database CHECK) |
| Older cached copies | A device copy saved before the follow-up has no cached `qaFeedback`; it shows the instructions only until the assignment is downloaded again online |
| Offline copies may be stale | Offline, the list shows the encrypted copies saved on this device, labelled as possibly out of date; nothing is fetched, queued or changed by reading them |
| No QA actions on mobile | Surveyors never QA, approve or return on the device (QA is a web workflow; SoD-2 stays server-side); nothing new is queued in the outbox |
| Native behaviour unverified | Logic is Jest-tested and both Metro release bundles build; nothing ran on a device. `ANDROID NATIVE FIELD VALIDATION PENDING`, `IOS DEVICE VALIDATION PENDING` |

## 5c. Carried out of PR2-M3 (closed 2026-11-02)

| Limitation | Notes |
|---|---|
| Fabric outage scenarios not re-run for C-7 | The 18 phase-gated scenario tests (M7 ×5, M8 ×5, M9 ×5, M10 ×3) were skipped in the isolated C-7 integration run; their host script stops and starts Fabric containers without a Compose project name (`PR2-M3-COMPLETION.md` §C11a) |
| Isolated adapter contract version unverified | The isolated gateway accepted its token, but the contract-version lookup logged `contract None`; the reported contract version was not verified |
| Native mobile | `ANDROID NATIVE FIELD VALIDATION PENDING`, `IOS DEVICE VALIDATION PENDING`; Metro release bundles are not device validation |
| Local commits | `128fe9f`, `5003742` and `9837876` were local and not on `origin/main` when PR2-M3 was closed |

## 6. PR2-M4 (workflow, tasks and maker-checker; in progress)

Authorized 2026-11-02 for increments M4-0 and M4-A only (ADR-0023 accepted). Report:
`PR2-M4-COMPLETION.md`.

| Limitation | Notes |
|---|---|
| Registry covers two workflows (M4-A) | Only the PR1 registration-application and ownership-transfer matrices are behind the code-defined registry. Survey, QA, certificate, resurvey-case, boundary-proposal and rights-register state machines keep their own service checks and database guards until a later increment moves them |
| No maker-checker yet | Until M4-C, sensitive actions stay single-actor as in PR1 and PR2-M2 (registration approval, transfer approval, `right:register`, `right:end`, `restriction:apply`, restriction release), each audited |
| PR1 transfers have no reviewer ≠ approver rule | Verified 2026-11-02 in the code and the live database definitions: only a party to the transfer is refused (service rule `party_cannot_decide`); the database guard does not compare the reviewer with the decider. The two-person control is `transfer.sensitive` (M4-H) |
| Boundary corrections | Never executed or applied in PR2-M4 (ADR-0023 A-11; ADR-0022 OI-2 hard deferral) |
| Correction kinds | CLERICAL and RIGHTS_HOLDER only (M4-F); clerical never changes a certificate snapshot or an anchor payload; rights-holder excludes OWNERSHIP rights; certificate reissue on correction is deferred |
| Notifications | In-app only (M4-G); no e-mail, SMS or templates |
| Eligibility, notices and fees | Out of PR2-M4 (PR2-M5, PR2-M6) |
| Legal meaning | Approval levels, correction authority, durations and required documents are prototype values: **LEGAL VALIDATION REQUIRED** |
