# ADR-0022 — Parcel lifecycle, survey QA gate and parcel boundary versions

**Status:** Proposed (PR2-M0, 2026-10-26). Decision due before PR2-M3 implementation.
**Deciders:** PR2 project team; approver.
**Relates to:** ADR-0002, ADR-0009, ADR-0014, ADR-0021, ADR-0023, ADR-0028.

> **PROTOTYPE.** Parcel state names, survey certification and the legal standing of a
> boundary: **LEGAL VALIDATION REQUIRED**. CRS policy is unchanged (EPSG:4326 storage,
> EPSG:32628 measurement, existing zone guard; ADR-0002/0009).

## Context

PR1 `parcels.status` is `PROVISIONAL`, `REGISTERED`, `SUPERSEDED`, `RETIRED`; no workflow
writes SUPERSEDED or RETIRED. An authoritative parcel row is created only at registration
(atomic with approval, PR1-M6). Pre-registration progress lives on the application and the
survey. Triggers: registered parcels cannot be reshaped (`parcels_05_guard`), active
interior overlap is forbidden (`parcels_20_no_interior_overlap` for PROVISIONAL and
REGISTERED), and every geometry change appends to `parcel_geometry_versions`.

PR2 asks for explicit lifecycle states (PROPOSED, UNDER_SURVEY, TECHNICAL_REVIEW,
REGISTRY_REVIEW, REGISTERED, DISPUTED, RESTRICTED, INACTIVE, ARCHIVED), versioned
boundaries with reason, survey, approver, hashes and audit, and a QA gate:
**Field Capture → Survey QA → Registry Review → Authoritative Parcel**.

## Proposed decision

1. **Pre-registration stages are derived, not stored on `parcels`** (Option A,
   recommended): PROPOSED / UNDER_SURVEY / TECHNICAL_REVIEW / REGISTRY_REVIEW are computed
   from the application and survey state and exposed as `lifecycleStage`. The PR1
   invariant "a `parcels` row with `REGISTERED` is authoritative" and the overlap trigger
   semantics stay intact.
2. **Stored post-registration states**: `REGISTERED`, `INACTIVE` (replaces the unused
   `RETIRED` in new writes; PR1 value stays valid), `ARCHIVED`, and PR1 `SUPERSEDED`
   (reserved for future subdivision lineage). Every change appends to a new
   `parcel_status_history` table and audit.
3. **DISPUTED and RESTRICTED are overlays**, computed from active disputes and
   restrictions (ADR-0021/0024) and shown as badges. A disputed registered parcel stays
   REGISTERED; it is the eligibility check that blocks transactions. This avoids a state
   that must be "undone" and keeps one source of truth.
4. **Survey QA**: survey states gain `QA_IN_REVIEW`, `QA_RETURNED`, `QA_APPROVED`;
   `survey_qa_reviews` (append-only, checks JSON, decision, reviewer, certification flag);
   the existing survey guard refuses `ACCEPTED` without a `QA_APPROVED` review. PR1
   accepted surveys are marked `qa_basis = 'PR1_PRE_QA'`, never back-dated. Field evidence
   tables: `survey_boundary_markers`, `survey_witnesses`, `survey_neighbour_acknowledgements`;
   point accuracy metadata where PR1 lacks it.
5. **Boundary versions**: `parcel_geometry_versions` remains the technical history and gains
   `version_no`, `change_kind` (INITIAL, BOUNDARY_CORRECTION), `source_survey_id`,
   `boundary_correction_id`, `approved_by_subject`, `geometry_sha256`. A registered
   parcel's geometry may change only inside an approved boundary-correction transaction
   (W-07) that sets a transaction-local flag the reshape guard checks; any other reshape is
   still refused. The previous geometry is never lost.

## Alternatives considered

| Option | Why not |
|---|---|
| B: create the `parcels` row at application time as PROPOSED | Requires geometry before survey (NOT NULL), changes overlap-reservation semantics, and breaks the PR1 "row = authoritative" invariant used by integrity checks |
| Store DISPUTED/RESTRICTED as exclusive statuses | A parcel can be both; leaving the state requires remembering the previous one; duplicates dispute/restriction truth |

## Consequences

- New ledger event BOUNDARY_VERSIONED (ADR-0028).
- Officer GIS workspace reads boundary history and overlays (PR2-M3).
- Decision D-04 confirms Option A.
