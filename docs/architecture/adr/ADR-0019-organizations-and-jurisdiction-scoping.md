# ADR-0019 — Organizations, memberships and server-side jurisdiction scoping

**Status:** Proposed (PR2-M0, 2026-10-26). Decision due before PR2-M1 implementation.
**Deciders:** PR2 project team; approver.
**Relates to:** ADR-0002, ADR-0006, ADR-0010, ADR-0014, ADR-0018.

> **PROTOTYPE.** Organizations and jurisdictions are synthetic. Real institutional
> mandates, office boundaries and delegations: **LEGAL VALIDATION REQUIRED**.

## Context

PR1 does not enforce district scope anywhere. `core/security.py` deliberately refuses to
take scope from a token claim and expects a local `users` table that was never created.
`/officer/review-queue?districtCode=` is a filter, not an authorization boundary. The PR1-M6
decision record states "district scoping not enforced in PR1". Reference geography exists:
`districts` (WAU, WAR), `administrative_areas` (`CHIEFDOM`/`WARD`/`OTHER`, unseeded) and
`communities`. Parcels and applications carry `district_id` and `community_id`; an
application's `district_id` is nullable while it is a draft (migration 0003).

PR2 requires User → Organization → Role → Permission → Geographic jurisdiction, with
cross-district access failing reliably (PR2-M1 exit).

## Proposed decision

### Data model (PR2-M1 migration)

| Table | Purpose |
|---|---|
| `user_accounts` | One row per Keycloak subject; status; optional synthetic `person_id` link (for SoD-3); first/last seen. Citizens are created on first authenticated call; staff accounts are created by an administrator |
| `organizations` | `NATIONAL_REGISTRY`, `DISTRICT_LAND_OFFICE`, `COMMUNITY_BODY`, `LANDHOLDING_ORGANIZATION`, `PARTNER_INSTITUTION`; parent hierarchy; synthetic flag |
| `user_memberships` | user × organization × role, validity window, ended-not-deleted |
| `membership_scopes` | `NATIONAL`, `DISTRICT`, `ADMIN_AREA` (chiefdom/ward), `COMMUNITY`; exactly the matching FK set by CHECK |
| `membership_permission_grants` | ADR-0018 grants |

Nullable `administrative_area_id` (same-district composite FK, as PR1 does for communities)
is added to `parcels` and `registration_applications` so chiefdom/ward scope can be resolved.

### Resource jurisdiction resolution

Every protected resource resolves server-side to `(district_id, administrative_area_id,
community_id)` through a single `ScopeResolver`: application → own columns; survey →
application; parcel → own columns; transfer → parcel; certificate → parcel; dispute,
notice, correction, restriction, payment → their case or parcel(s). Multi-parcel cases:
viewing needs scope over any affected parcel; deciding needs scope over all of them.
Unscoped drafts (district NULL) are visible only to their citizen owner and national scope.

### Enforcement points

1. **Object access**: `authorize()` (ADR-0018) checks the resolved jurisdiction against the
   caller's active scopes. Failure writes a `DENIED` audit row.
2. **Lists and search**: repositories take the caller's scope set and add it to the SQL
   `WHERE` clause; counts and dashboards use the same filter. Never filter after fetching.
3. **Exports, reports, map tiles/GeoJSON**: same repository filter.
4. **Workers** act as the system and do not need scope; their effects are audited as
   `system`.

### Response convention

PR1 citizen BOLA returns **403** deliberately (`services/applications.py`, "so clients can
distinguish BOLA denial from their own missing draft"). PR2 keeps 403 for out-of-scope
object access by staff, with no resource details in the body, and filters lists so
out-of-scope objects are never enumerated. Decision D-03 asks whether to switch staff
out-of-scope access to 404.

### Seeded synthetic data

National registry; one district land office per seed district; synthetic area codes
(`WAU-AREA-01`…) that do not reuse real place names; staff memberships so PR1 users keep
PR1 behaviour (the PR1 officer gets both seed districts) and new users prove isolation
(an officer scoped to WAU only, another to WAR only).

## Alternatives considered

| Option | Why not |
|---|---|
| Scope in a token claim or Keycloak group attribute | Rejected by the PR1 security design; claim freshness and revocation problems; not auditable as a registry record |
| PostgreSQL row-level security | Strong, but the API connects as one role and would need per-request `SET` of scope; harder to test and to keep consistent with service-level SoD rules. Candidate hardening after PR2 |
| UI-only district filters | Forbidden ("Do not rely on UI hiding") |

## Consequences

- Every existing officer endpoint is retrofitted (PR2-M1); this is the largest regression
  risk of PR2 (risk R-02).
- Chiefdom scope is supported by the model; the seed geography (Western Area only) has no
  chiefdom data. Decision D-02.
- Integration tests need several synthetic staff users per role (risk R-16).

## Open points

- D-02 seed geography and chiefdoms; D-03 403 vs 404.
- Whether Western Area administrative units are chiefdoms, wards or other units:
  **LEGAL VALIDATION REQUIRED** (PR1 treated chiefdom mapping the same way).
