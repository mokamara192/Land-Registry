# ADR-0020 — Parties, landholding groups and duplicate-party review

**Status:** **Accepted** for PR2-M2 (2026-10-26) within the boundaries in "Acceptance
boundaries (PR2-M2)" below. Item 7 (duplicate-party review) stays **Proposed**, deferred to
PR2-M9. Item 5 (a citizen acting for a group) is accepted as a rule but not implemented in
PR2-M2 (citizen experience, PR2-M7). Proposed at PR2-M0.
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

## Acceptance boundaries (PR2-M2)

Accepted only within these boundaries:

1. A landholding group represents a family, a community, or another group classification
   configured in `landholding_classifications` (`applies_to_groups`). The classification is
   descriptive metadata; no workflow or legal effect follows from its value.
2. A group has members (persons) and representatives (persons). Membership and
   representation are **historised**: a row is ended, never edited, reopened or deleted, and
   a change of representative ends the old row and inserts a new one in one transaction.
   One active PRIMARY representative per group is a data rule, not a legal rule.
3. Supporting evidence (a reference and a note) and consent / acknowledgment records may be
   stored. Consent records are append-only **evidence only**: the system never counts them,
   never derives "consent achieved" from them, and holds no threshold field.
4. Duplicate-party resolution (item 7) is deferred to PR2-M9. Nothing merges parties.
5. No unvalidated legal rule is hard-coded. The parcel landholding classification (item 6)
   is held in its own historised table, `parcel_landholding_classifications`, instead of a
   column on `parcels`, so no PR1 parcel row is ever updated by PR2-M2.

The following remain **LEGAL VALIDATION REQUIRED** and are not implemented as rules:
consent percentage; quorum; customary succession; inheritance rules; representation
thresholds; gender-specific statutory decision rules; the legal effect of group consent;
the legal definition of family and community land; the legal effect of group membership;
representative authority.
