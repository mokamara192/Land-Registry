# ADR-0020 — Parties, landholding groups and duplicate-party review

**Status:** Proposed (PR2-M0, 2026-10-26). Decision due before PR2-M2 implementation
(duplicate review: PR2-M9).
**Deciders:** PR2 project team; approver.
**Relates to:** ADR-0017, ADR-0019, ADR-0021.

> **PROTOTYPE.** Family and community land, group membership, representation and consent
> rules: **LEGAL VALIDATION REQUIRED**. No statutory consent threshold is hard-coded.

## Context

PR1 holders are `persons` (synthetic only, `is_synthetic CHECK`) or `institutions`
(`ownership_interests` holds `person_id` XOR `institution_id`). CUSTOMARY exists only as a
tenure/interest value. PR2 needs individual, family, community/communal and state/public
landholding (prompt §13–§14) and representatives who act for a group.

## Proposed decision

1. **Holder kinds**: PERSON, INSTITUTION, LANDHOLDING_GROUP. New rights (ADR-0021) reference
   exactly one. PR1 `ownership_interests` keeps its person/institution XOR; group-held
   ownership is recorded in the rights register only.
2. **`landholding_groups`**: reference (`LHG-YYYY-XXXX`), name, group type from a
   configurable classification (`FAMILY`, `COMMUNITY`, `OTHER`), district/area/community,
   status (W-08), synthetic flag.
3. **`landholding_group_members`** and **`landholding_group_representatives`**: start/end,
   status, basis document; ended rows kept (representative history).
4. **`group_consent_records`**: who acknowledged what, when, with which evidence; the
   workflow checks that a configured evidence type exists, not a statutory count.
5. **Citizen acting for a group**: allowed only with an `ACTIVE` representative row
   (`group:act_as_representative`, relationship-scoped); every action is audited with the
   group and the representative.
6. **Landholding classification** on parcels (`INDIVIDUAL`, `FAMILY`, `COMMUNITY`, `STATE`)
   from a configurable reference table with a `legal_effect_note` that defaults to
   **LEGAL VALIDATION REQUIRED**.
7. **Duplicate-party review (P1, PR2-M9)**: `party_duplicate_candidates` produced by rules
   (normalised-name similarity, same identity-evidence hash, same contact where held);
   review outcome CONFIRMED_SEPARATE / LINKED / MERGE_PROPOSED. **No automatic merge**; a
   merge never rewrites history, it links records.

## Alternatives considered

| Option | Why not |
|---|---|
| Model a group as an `institutions` row of type COMMUNITY | Loses members, representatives and their history; conflates community bodies with landholding families |
| Store group members as co-owners with shares | Invents a legal share rule; prompt forbids hard-coding unverified rules |

## Consequences

- Public verification never names group members or representatives (ADR-0010 masking
  extends to groups).
- Data minimisation: no national ID, phone or address columns are added; contact data for
  duplicate detection stays synthetic and optional.
