"""PR2-M2 landholding groups and the land-rights register (ADR-0020, ADR-0021 Option A).

Revision ID: 0014_pr2m2_land_rights
Revises: 0013_pr2m1_identity_access

(The revision id is kept within alembic_version's varchar(32).)

Additive only. No PR1 row is inserted, updated or deleted. The PR1 tables receive one
new trigger (``ownership_interests_sync_land_right``) and ``audit_events`` receives the
new resource types; nothing else on a PR1 table changes.

* ``landholding_classifications`` - configurable reference data (INDIVIDUAL, FAMILY,
  COMMUNITY, STATE_PUBLIC, OTHER_GROUP). Descriptive only: no rule reads a code.
* ``landholding_groups`` - synthetic family / community / other groups with a
  jurisdiction (district, optional community). Never deleted.
* ``landholding_group_members`` / ``landholding_group_representatives`` - historised:
  ended, never edited, reopened or deleted. One active membership per person and group;
  one active PRIMARY representative per group.
* ``group_consent_records`` - append-only consent / acknowledgment EVIDENCE. Nothing
  counts it and no threshold exists.
* ``right_types`` - configurable reference data with a holder rule per type.
* ``land_rights`` - the PR2 rights register. Exactly one holder (person, institution or
  landholding group), or none where the type's holder rule is OPTIONAL. Status ACTIVE ->
  ENDED / RELEASED only. ``OWNERSHIP`` rows are the PR1 link: one per
  ``ownership_interests`` row (unique ``source_ownership_interest_id``), consistent with
  their PR1 source by trigger.
* ``land_right_events`` - append-only right history written by the database.
* ``restriction_details`` - restriction facts, ``enforcement = 'RECORDED_ONLY'``: a
  restriction is recorded, never enforced, in PR2-M2 (enforcement is PR2-M5).
* ``parcel_landholding_classifications`` - the parcel's landholding classification as a
  historised record, instead of a column on ``parcels``, so no PR1 parcel row changes.

Backfill: one OWNERSHIP right per existing ownership interest, current interests ACTIVE
and closed interests ENDED with the PR1 dates, holder and share. Afterwards the
``ownership_interests_sync_land_right`` trigger keeps the pair in step inside every PR1
transaction (registration, transfer, seed), so the PR1 services are unchanged.

Downgrade is refused, as for 0009-0013: rights history is evidence.

PROTOTYPE: synthetic data. The legal definition of family and community land, group
membership, representation and consent, right types, priority between rights, mortgage /
lien and easement effects and the legal force of a restriction: LEGAL VALIDATION REQUIRED.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import context, op
from sqlalchemy.util import await_only

revision: str = "0014_pr2m2_land_rights"
down_revision: str | None = "0013_pr2m1_identity_access"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SQL = r"""
-- ---------------------------------------------------------------------------
-- 1. Reference data: landholding classifications and right types.
-- ---------------------------------------------------------------------------
CREATE TABLE landholding_classifications (
    code                text PRIMARY KEY,
    label               text NOT NULL,
    applies_to_parcels  boolean NOT NULL,
    applies_to_groups   boolean NOT NULL,
    legal_effect_note   text NOT NULL DEFAULT 'LEGAL VALIDATION REQUIRED',
    is_active           boolean NOT NULL DEFAULT true,
    sort_order          integer NOT NULL DEFAULT 100,
    created_at          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT landholding_classifications_code_shape CHECK (code ~ '^[A-Z][A-Z_]{2,39}$'),
    CONSTRAINT landholding_classifications_label_length CHECK (char_length(label) BETWEEN 3 AND 100),
    CONSTRAINT landholding_classifications_applies CHECK (applies_to_parcels OR applies_to_groups),
    CONSTRAINT landholding_classifications_note_length CHECK (
        char_length(legal_effect_note) BETWEEN 3 AND 500)
);
INSERT INTO landholding_classifications
    (code, label, applies_to_parcels, applies_to_groups, sort_order) VALUES
    ('INDIVIDUAL', 'Individual landholding', true, false, 10),
    ('FAMILY', 'Family landholding', true, true, 20),
    ('COMMUNITY', 'Community / communal landholding', true, true, 30),
    ('STATE_PUBLIC', 'State / public landholding', true, false, 40),
    ('OTHER_GROUP', 'Other configured group', false, true, 90);
COMMENT ON TABLE landholding_classifications IS
    'PR2-M2 descriptive classifications. Legal meaning: LEGAL VALIDATION REQUIRED.';

CREATE TABLE right_types (
    code                text PRIMARY KEY,
    label               text NOT NULL,
    category            text NOT NULL,
    -- PARTY: person or institution. GROUP: a landholding group. ANY: any of the three.
    -- OPTIONAL: any of the three or no holder (restrictions).
    holder_rule         text NOT NULL,
    is_restriction      boolean NOT NULL,
    allows_share        boolean NOT NULL,
    is_pr1_mirror       boolean NOT NULL DEFAULT false,
    is_placeholder      boolean NOT NULL DEFAULT false,
    legal_effect_note   text NOT NULL DEFAULT 'LEGAL VALIDATION REQUIRED',
    is_active           boolean NOT NULL DEFAULT true,
    sort_order          integer NOT NULL DEFAULT 100,
    created_at          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT right_types_code_shape CHECK (code ~ '^[A-Z][A-Z_]{2,39}$'),
    CONSTRAINT right_types_label_length CHECK (char_length(label) BETWEEN 3 AND 100),
    CONSTRAINT right_types_category CHECK (category IN (
        'OWNERSHIP', 'OCCUPANCY_USE', 'LEASEHOLD', 'RESTRICTION', 'ENCUMBRANCE',
        'MORTGAGE_LIEN', 'EASEMENT')),
    CONSTRAINT right_types_holder_rule CHECK (holder_rule IN ('PARTY', 'GROUP', 'ANY', 'OPTIONAL')),
    CONSTRAINT right_types_restriction_category CHECK (
        is_restriction = (category IN ('RESTRICTION', 'ENCUMBRANCE', 'MORTGAGE_LIEN'))),
    CONSTRAINT right_types_share_only_ownership CHECK (NOT allows_share OR category = 'OWNERSHIP'),
    CONSTRAINT right_types_mirror_is_ownership CHECK (
        NOT is_pr1_mirror OR (code = 'OWNERSHIP' AND category = 'OWNERSHIP' AND holder_rule = 'PARTY')),
    CONSTRAINT right_types_note_length CHECK (char_length(legal_effect_note) BETWEEN 3 AND 500)
);
INSERT INTO right_types
    (code, label, category, holder_rule, is_restriction, allows_share, is_pr1_mirror,
     is_placeholder, sort_order) VALUES
    ('OWNERSHIP', 'Ownership (PR1 register link)', 'OWNERSHIP', 'PARTY', false, true, true, false, 10),
    ('FAMILY_COMMUNITY_OWNERSHIP', 'Family / community ownership', 'OWNERSHIP', 'GROUP', false, true, false, false, 20),
    ('OCCUPANCY_USE', 'Occupancy / use right', 'OCCUPANCY_USE', 'ANY', false, false, false, false, 30),
    ('LEASEHOLD', 'Leasehold', 'LEASEHOLD', 'ANY', false, false, false, false, 40),
    ('EASEMENT', 'Easement (placeholder)', 'EASEMENT', 'ANY', false, false, false, true, 50),
    ('RESTRICTION', 'Restriction', 'RESTRICTION', 'OPTIONAL', true, false, false, false, 60),
    ('COURT_RESTRICTION', 'Court restriction (placeholder)', 'RESTRICTION', 'OPTIONAL', true, false, false, true, 70),
    ('ADMINISTRATIVE_RESTRICTION', 'Administrative restriction', 'RESTRICTION', 'OPTIONAL',
        true, false, false, false, 80),
    ('ENCUMBRANCE', 'Encumbrance (placeholder)', 'ENCUMBRANCE', 'OPTIONAL', true, false, false, true, 90),
    ('MORTGAGE_LIEN', 'Mortgage / lien (placeholder)', 'MORTGAGE_LIEN', 'OPTIONAL', true, false, false, true, 100);
COMMENT ON TABLE right_types IS
    'PR2-M2 configurable right types. Legal effect and priority: LEGAL VALIDATION REQUIRED.';

-- Reference rows are configured, never deleted; a code never changes meaning.
CREATE OR REPLACE FUNCTION sl_reference_code_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.code IS DISTINCT FROM OLD.code THEN
        RAISE EXCEPTION '% code % is immutable', TG_TABLE_NAME, OLD.code
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER landholding_classifications_05_guard BEFORE UPDATE ON landholding_classifications
    FOR EACH ROW EXECUTE FUNCTION sl_reference_code_guard();
CREATE TRIGGER landholding_classifications_no_delete BEFORE DELETE ON landholding_classifications
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();
CREATE TRIGGER right_types_05_guard BEFORE UPDATE ON right_types
    FOR EACH ROW EXECUTE FUNCTION sl_reference_code_guard();
CREATE TRIGGER right_types_no_delete BEFORE DELETE ON right_types
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();

-- Category, holder rule and the restriction / mirror flags define what a stored right
-- means, so they are fixed once rows may refer to the type.
CREATE OR REPLACE FUNCTION sl_right_types_semantics_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF (NEW.category, NEW.holder_rule, NEW.is_restriction, NEW.allows_share, NEW.is_pr1_mirror)
       IS DISTINCT FROM
       (OLD.category, OLD.holder_rule, OLD.is_restriction, OLD.allows_share, OLD.is_pr1_mirror) THEN
        RAISE EXCEPTION 'right type % semantics are immutable', OLD.code
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER right_types_06_semantics BEFORE UPDATE ON right_types
    FOR EACH ROW EXECUTE FUNCTION sl_right_types_semantics_guard();

CREATE SEQUENCE landholding_group_ref_seq;
CREATE SEQUENCE land_right_ref_seq;

-- ---------------------------------------------------------------------------
-- 2. Landholding groups.
-- ---------------------------------------------------------------------------
CREATE TABLE landholding_groups (
    id                          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    group_ref                   text NOT NULL DEFAULT (
        'LHG-' || to_char(now() AT TIME ZONE 'UTC', 'YYYY') || '-'
        || lpad(nextval('landholding_group_ref_seq')::text, 6, '0')),
    name                        text NOT NULL,
    classification_code         text NOT NULL REFERENCES landholding_classifications (code)
                                    ON DELETE RESTRICT,
    district_id                 uuid NOT NULL REFERENCES districts (id) ON DELETE RESTRICT,
    community_id                uuid,
    status                      text NOT NULL DEFAULT 'ACTIVE',
    evidence_reference          text,
    evidence_note               text,
    is_synthetic                boolean NOT NULL DEFAULT true,
    created_by_subject          text NOT NULL,
    created_at                  timestamptz NOT NULL DEFAULT clock_timestamp(),
    status_changed_at           timestamptz,
    status_changed_by_subject   text,
    status_reason               text,
    CONSTRAINT landholding_groups_ref_key UNIQUE (group_ref),
    CONSTRAINT landholding_groups_ref_shape CHECK (group_ref ~ '^LHG-[0-9]{4}-[0-9]{6}$'),
    CONSTRAINT landholding_groups_name_length CHECK (char_length(btrim(name)) BETWEEN 3 AND 200),
    CONSTRAINT landholding_groups_status CHECK (status IN ('ACTIVE', 'INACTIVE')),
    CONSTRAINT landholding_groups_status_shape CHECK (
        (status = 'ACTIVE' AND status_changed_at IS NULL AND status_changed_by_subject IS NULL
            AND status_reason IS NULL)
        OR (status = 'INACTIVE' AND status_changed_at IS NOT NULL
            AND status_changed_by_subject IS NOT NULL AND status_reason IS NOT NULL)),
    CONSTRAINT landholding_groups_community_same_district FOREIGN KEY (community_id, district_id)
        REFERENCES communities (id, district_id) ON DELETE RESTRICT,
    CONSTRAINT landholding_groups_evidence_length CHECK (
        evidence_reference IS NULL OR char_length(evidence_reference) BETWEEN 3 AND 200),
    CONSTRAINT landholding_groups_evidence_note_length CHECK (
        evidence_note IS NULL OR char_length(evidence_note) <= 1000),
    CONSTRAINT landholding_groups_reason_length CHECK (
        status_reason IS NULL OR char_length(status_reason) BETWEEN 3 AND 500),
    -- PROTOTYPE: every group is synthetic.
    CONSTRAINT landholding_groups_synthetic CHECK (is_synthetic)
);
CREATE INDEX landholding_groups_district_idx ON landholding_groups (district_id, status);
CREATE INDEX landholding_groups_community_idx ON landholding_groups (community_id);
COMMENT ON TABLE landholding_groups IS
    'PR2-M2 synthetic landholding groups. Legal standing: LEGAL VALIDATION REQUIRED.';

CREATE OR REPLACE FUNCTION sl_landholding_groups_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'landholding groups are never deleted'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF TG_OP = 'INSERT' THEN
        IF NEW.status <> 'ACTIVE' THEN
            RAISE EXCEPTION 'a new landholding group starts ACTIVE'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        IF NOT EXISTS (SELECT 1 FROM landholding_classifications c
                        WHERE c.code = NEW.classification_code AND c.applies_to_groups
                          AND c.is_active) THEN
            RAISE EXCEPTION 'classification % does not apply to groups', NEW.classification_code
                USING ERRCODE = 'check_violation', CONSTRAINT = 'landholding_groups_classification';
        END IF;
        RETURN NEW;
    END IF;
    IF OLD.status <> 'ACTIVE' OR NEW.status <> 'INACTIVE'
       OR (NEW.id, NEW.group_ref, NEW.name, NEW.classification_code, NEW.district_id,
           NEW.community_id, NEW.evidence_reference, NEW.evidence_note, NEW.is_synthetic,
           NEW.created_by_subject, NEW.created_at)
          IS DISTINCT FROM
          (OLD.id, OLD.group_ref, OLD.name, OLD.classification_code, OLD.district_id,
           OLD.community_id, OLD.evidence_reference, OLD.evidence_note, OLD.is_synthetic,
           OLD.created_by_subject, OLD.created_at) THEN
        RAISE EXCEPTION 'a landholding group can only be made INACTIVE, never edited or reopened'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER landholding_groups_05_guard BEFORE INSERT OR UPDATE OR DELETE ON landholding_groups
    FOR EACH ROW EXECUTE FUNCTION sl_landholding_groups_guard();

-- ---------------------------------------------------------------------------
-- 3. Members and representatives: ended, never edited, reopened or deleted.
-- ---------------------------------------------------------------------------
CREATE TABLE landholding_group_members (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    group_id            uuid NOT NULL REFERENCES landholding_groups (id) ON DELETE RESTRICT,
    person_id           uuid NOT NULL REFERENCES persons (id) ON DELETE RESTRICT,
    -- Descriptive only; no rule reads it. LEGAL VALIDATION REQUIRED.
    member_category     text NOT NULL DEFAULT 'MEMBER',
    start_date          date NOT NULL,
    end_date            date,
    status              text NOT NULL DEFAULT 'ACTIVE',
    evidence_reference  text,
    note                text,
    created_by_subject  text NOT NULL,
    created_at          timestamptz NOT NULL DEFAULT clock_timestamp(),
    ended_at            timestamptz,
    ended_by_subject    text,
    end_reason          text,
    CONSTRAINT landholding_group_members_id_group_key UNIQUE (id, group_id),
    CONSTRAINT landholding_group_members_category CHECK (
        member_category IN ('MEMBER', 'HOUSEHOLD_HEAD', 'ELDER', 'OTHER')),
    CONSTRAINT landholding_group_members_status CHECK (status IN ('ACTIVE', 'ENDED')),
    CONSTRAINT landholding_group_members_end_shape CHECK (
        (status = 'ACTIVE' AND end_date IS NULL AND ended_at IS NULL AND ended_by_subject IS NULL
            AND end_reason IS NULL)
        OR (status = 'ENDED' AND end_date IS NOT NULL AND ended_at IS NOT NULL
            AND ended_by_subject IS NOT NULL AND end_reason IS NOT NULL)),
    CONSTRAINT landholding_group_members_dates CHECK (end_date IS NULL OR end_date >= start_date),
    CONSTRAINT landholding_group_members_evidence_length CHECK (
        evidence_reference IS NULL OR char_length(evidence_reference) BETWEEN 3 AND 200),
    CONSTRAINT landholding_group_members_note_length CHECK (note IS NULL OR char_length(note) <= 1000),
    CONSTRAINT landholding_group_members_reason_length CHECK (
        end_reason IS NULL OR char_length(end_reason) BETWEEN 3 AND 500)
);
CREATE UNIQUE INDEX landholding_group_members_one_active
    ON landholding_group_members (group_id, person_id) WHERE status = 'ACTIVE';
CREATE INDEX landholding_group_members_group_idx ON landholding_group_members (group_id);
CREATE INDEX landholding_group_members_person_idx ON landholding_group_members (person_id);

CREATE TABLE landholding_group_representatives (
    id                      uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    group_id                uuid NOT NULL REFERENCES landholding_groups (id) ON DELETE RESTRICT,
    person_id               uuid NOT NULL REFERENCES persons (id) ON DELETE RESTRICT,
    representative_category text NOT NULL DEFAULT 'PRIMARY',
    start_date              date NOT NULL,
    end_date                date,
    status                  text NOT NULL DEFAULT 'ACTIVE',
    evidence_reference      text,
    note                    text,
    created_by_subject      text NOT NULL,
    created_at              timestamptz NOT NULL DEFAULT clock_timestamp(),
    ended_at                timestamptz,
    ended_by_subject        text,
    end_reason              text,
    CONSTRAINT landholding_group_representatives_id_group_key UNIQUE (id, group_id),
    CONSTRAINT landholding_group_representatives_category CHECK (
        representative_category IN ('PRIMARY', 'ALTERNATE')),
    CONSTRAINT landholding_group_representatives_status CHECK (status IN ('ACTIVE', 'ENDED')),
    CONSTRAINT landholding_group_representatives_end_shape CHECK (
        (status = 'ACTIVE' AND end_date IS NULL AND ended_at IS NULL AND ended_by_subject IS NULL
            AND end_reason IS NULL)
        OR (status = 'ENDED' AND end_date IS NOT NULL AND ended_at IS NOT NULL
            AND ended_by_subject IS NOT NULL AND end_reason IS NOT NULL)),
    CONSTRAINT landholding_group_representatives_dates CHECK (
        end_date IS NULL OR end_date >= start_date),
    CONSTRAINT landholding_group_representatives_evidence_length CHECK (
        evidence_reference IS NULL OR char_length(evidence_reference) BETWEEN 3 AND 200),
    CONSTRAINT landholding_group_representatives_note_length CHECK (
        note IS NULL OR char_length(note) <= 1000),
    CONSTRAINT landholding_group_representatives_reason_length CHECK (
        end_reason IS NULL OR char_length(end_reason) BETWEEN 3 AND 500)
);
-- A data rule, not a legal one: one current PRIMARY representative per group.
CREATE UNIQUE INDEX landholding_group_representatives_one_primary
    ON landholding_group_representatives (group_id)
    WHERE status = 'ACTIVE' AND representative_category = 'PRIMARY';
CREATE UNIQUE INDEX landholding_group_representatives_one_active
    ON landholding_group_representatives (group_id, person_id) WHERE status = 'ACTIVE';
CREATE INDEX landholding_group_representatives_group_idx
    ON landholding_group_representatives (group_id);
CREATE INDEX landholding_group_representatives_person_idx
    ON landholding_group_representatives (person_id);

-- Shared guard for the two historised party tables (same columns).
CREATE OR REPLACE FUNCTION sl_group_party_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION '% rows are ended, never deleted', TG_TABLE_NAME
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF TG_OP = 'INSERT' THEN
        IF NEW.status <> 'ACTIVE' THEN
            RAISE EXCEPTION 'a new % row starts ACTIVE', TG_TABLE_NAME
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        IF NOT EXISTS (SELECT 1 FROM landholding_groups g
                        WHERE g.id = NEW.group_id AND g.status = 'ACTIVE') THEN
            RAISE EXCEPTION '% requires an ACTIVE landholding group', TG_TABLE_NAME
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        RETURN NEW;
    END IF;
    IF OLD.status <> 'ACTIVE' OR NEW.status <> 'ENDED'
       OR to_jsonb(NEW) - ARRAY['status', 'end_date', 'ended_at', 'ended_by_subject', 'end_reason']
          IS DISTINCT FROM
          to_jsonb(OLD) - ARRAY['status', 'end_date', 'ended_at', 'ended_by_subject', 'end_reason']
    THEN
        RAISE EXCEPTION 'a % row can only be ended, never edited or reopened', TG_TABLE_NAME
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER landholding_group_members_05_guard
    BEFORE INSERT OR UPDATE OR DELETE ON landholding_group_members
    FOR EACH ROW EXECUTE FUNCTION sl_group_party_guard();
CREATE TRIGGER landholding_group_representatives_05_guard
    BEFORE INSERT OR UPDATE OR DELETE ON landholding_group_representatives
    FOR EACH ROW EXECUTE FUNCTION sl_group_party_guard();

-- ---------------------------------------------------------------------------
-- 4. The land-rights register.
-- ---------------------------------------------------------------------------
CREATE TABLE land_rights (
    id                              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    right_ref                       text NOT NULL DEFAULT (
        'LR-' || lpad(nextval('land_right_ref_seq')::text, 8, '0')),
    parcel_id                       uuid NOT NULL REFERENCES parcels (id) ON DELETE RESTRICT,
    right_type_code                 text NOT NULL REFERENCES right_types (code) ON DELETE RESTRICT,
    holder_type                     text,
    person_id                       uuid REFERENCES persons (id) ON DELETE RESTRICT,
    institution_id                  uuid REFERENCES institutions (id) ON DELETE RESTRICT,
    landholding_group_id            uuid REFERENCES landholding_groups (id) ON DELETE RESTRICT,
    status                          text NOT NULL DEFAULT 'ACTIVE',
    effective_from                  date NOT NULL,
    effective_to                    date,
    share_numerator                 integer,
    share_denominator               integer,
    -- PR1 link: the interest type of the source row (PR1 vocabulary, OWNERSHIP rows only).
    pr1_interest_type               text,
    source_ownership_interest_id    uuid REFERENCES ownership_interests (id) ON DELETE RESTRICT,
    origin                          text NOT NULL,
    source_instrument_reference     text,
    note                            text,
    created_by_subject              text NOT NULL,
    created_at                      timestamptz NOT NULL DEFAULT clock_timestamp(),
    ended_at                        timestamptz,
    ended_by_subject                text,
    end_reason                      text,
    CONSTRAINT land_rights_ref_key UNIQUE (right_ref),
    CONSTRAINT land_rights_id_parcel_key UNIQUE (id, parcel_id),
    CONSTRAINT land_rights_ref_shape CHECK (right_ref ~ '^LR-[0-9]{8}$'),
    CONSTRAINT land_rights_holder_type CHECK (
        holder_type IS NULL OR holder_type IN ('PERSON', 'INSTITUTION', 'LANDHOLDING_GROUP')),
    -- Exactly the reference of the holder type, never more or fewer.
    CONSTRAINT land_rights_holder_shape CHECK (
        (holder_type IS NULL
            AND num_nonnulls(person_id, institution_id, landholding_group_id) = 0)
        OR (holder_type = 'PERSON' AND person_id IS NOT NULL
            AND institution_id IS NULL AND landholding_group_id IS NULL)
        OR (holder_type = 'INSTITUTION' AND institution_id IS NOT NULL
            AND person_id IS NULL AND landholding_group_id IS NULL)
        OR (holder_type = 'LANDHOLDING_GROUP' AND landholding_group_id IS NOT NULL
            AND person_id IS NULL AND institution_id IS NULL)),
    CONSTRAINT land_rights_status CHECK (status IN ('ACTIVE', 'ENDED', 'RELEASED')),
    CONSTRAINT land_rights_end_shape CHECK (
        (status = 'ACTIVE' AND effective_to IS NULL AND ended_at IS NULL
            AND ended_by_subject IS NULL AND end_reason IS NULL)
        OR (status <> 'ACTIVE' AND effective_to IS NOT NULL AND ended_at IS NOT NULL
            AND ended_by_subject IS NOT NULL AND end_reason IS NOT NULL)),
    CONSTRAINT land_rights_dates CHECK (effective_to IS NULL OR effective_to >= effective_from),
    CONSTRAINT land_rights_share_shape CHECK (
        (share_numerator IS NULL) = (share_denominator IS NULL)
        AND (share_numerator IS NULL
             OR (share_numerator > 0 AND share_denominator > 0
                 AND share_numerator <= share_denominator))),
    CONSTRAINT land_rights_origin CHECK (origin IN ('PR1_BACKFILL', 'PR1_SYNC', 'RIGHTS_REGISTER')),
    -- OWNERSHIP is exactly the PR1 link; PR1 links come only from the backfill or the sync.
    CONSTRAINT land_rights_ownership_is_pr1_link CHECK (
        (right_type_code = 'OWNERSHIP') = (source_ownership_interest_id IS NOT NULL)),
    CONSTRAINT land_rights_pr1_link_origin CHECK (
        (source_ownership_interest_id IS NOT NULL) = (origin IN ('PR1_BACKFILL', 'PR1_SYNC'))),
    CONSTRAINT land_rights_pr1_link_fields CHECK (
        (source_ownership_interest_id IS NULL AND pr1_interest_type IS NULL)
        OR (source_ownership_interest_id IS NOT NULL AND pr1_interest_type IS NOT NULL
            AND share_numerator IS NOT NULL AND holder_type IN ('PERSON', 'INSTITUTION'))),
    CONSTRAINT land_rights_instrument_length CHECK (
        source_instrument_reference IS NULL
        OR char_length(source_instrument_reference) BETWEEN 3 AND 200),
    CONSTRAINT land_rights_note_length CHECK (note IS NULL OR char_length(note) <= 1000),
    CONSTRAINT land_rights_reason_length CHECK (
        end_reason IS NULL OR char_length(end_reason) BETWEEN 3 AND 500)
);
CREATE UNIQUE INDEX land_rights_one_per_ownership_interest
    ON land_rights (source_ownership_interest_id) WHERE source_ownership_interest_id IS NOT NULL;
CREATE INDEX land_rights_parcel_idx ON land_rights (parcel_id, status);
CREATE INDEX land_rights_person_idx ON land_rights (person_id) WHERE person_id IS NOT NULL;
CREATE INDEX land_rights_institution_idx ON land_rights (institution_id)
    WHERE institution_id IS NOT NULL;
CREATE INDEX land_rights_group_idx ON land_rights (landholding_group_id)
    WHERE landholding_group_id IS NOT NULL;
COMMENT ON TABLE land_rights IS
    'PR2-M2 rights register. OWNERSHIP rows mirror PR1 ownership_interests. Legal effect and '
    'priority of every right: LEGAL VALIDATION REQUIRED.';

CREATE OR REPLACE FUNCTION sl_land_rights_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    rt      right_types%ROWTYPE;
    src     ownership_interests%ROWTYPE;
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'land rights are ended, never deleted'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    SELECT * INTO rt FROM right_types WHERE code = NEW.right_type_code;
    IF TG_OP = 'INSERT' THEN
        IF NEW.source_ownership_interest_id IS NOT NULL THEN
            -- A PR1 link must agree with its source in every PR1 fact.
            SELECT * INTO src FROM ownership_interests WHERE id = NEW.source_ownership_interest_id;
            IF NOT FOUND
               OR NEW.parcel_id IS DISTINCT FROM src.parcel_id
               OR NEW.person_id IS DISTINCT FROM src.person_id
               OR NEW.institution_id IS DISTINCT FROM src.institution_id
               OR NEW.holder_type IS DISTINCT FROM
                  (CASE WHEN src.person_id IS NOT NULL THEN 'PERSON' ELSE 'INSTITUTION' END)
               OR NEW.pr1_interest_type IS DISTINCT FROM src.interest_type
               OR NEW.share_numerator IS DISTINCT FROM src.share_numerator
               OR NEW.share_denominator IS DISTINCT FROM src.share_denominator
               OR NEW.effective_from IS DISTINCT FROM src.start_date
               OR NEW.effective_to IS DISTINCT FROM src.end_date
               OR (NEW.status = 'ACTIVE') IS DISTINCT FROM src.is_current
               OR NEW.status = 'RELEASED' THEN
                RAISE EXCEPTION 'an OWNERSHIP right must match its PR1 ownership interest %',
                    NEW.source_ownership_interest_id
                    USING ERRCODE = 'check_violation', CONSTRAINT = 'land_rights_pr1_link_consistent';
            END IF;
            RETURN NEW;
        END IF;
        IF NEW.status <> 'ACTIVE' THEN
            RAISE EXCEPTION 'a new register entry starts ACTIVE'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        IF NOT rt.is_active OR rt.is_pr1_mirror THEN
            RAISE EXCEPTION 'right type % cannot be registered', NEW.right_type_code
                USING ERRCODE = 'check_violation', CONSTRAINT = 'land_rights_type_registrable';
        END IF;
        IF NOT (
            (rt.holder_rule = 'PARTY' AND NEW.holder_type IN ('PERSON', 'INSTITUTION'))
            OR (rt.holder_rule = 'GROUP' AND NEW.holder_type = 'LANDHOLDING_GROUP')
            OR (rt.holder_rule = 'ANY' AND NEW.holder_type IS NOT NULL)
            OR rt.holder_rule = 'OPTIONAL'
        ) THEN
            RAISE EXCEPTION 'holder type % is not allowed for right type %',
                COALESCE(NEW.holder_type, 'NONE'), NEW.right_type_code
                USING ERRCODE = 'check_violation', CONSTRAINT = 'land_rights_holder_rule';
        END IF;
        IF (NEW.share_numerator IS NOT NULL) IS DISTINCT FROM rt.allows_share THEN
            RAISE EXCEPTION 'right type % % a share', NEW.right_type_code,
                CASE WHEN rt.allows_share THEN 'requires' ELSE 'does not take' END
                USING ERRCODE = 'check_violation', CONSTRAINT = 'land_rights_share_rule';
        END IF;
        IF NOT EXISTS (SELECT 1 FROM parcels p WHERE p.id = NEW.parcel_id AND p.status = 'REGISTERED') THEN
            RAISE EXCEPTION 'rights are registered only on a REGISTERED parcel'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        IF NEW.landholding_group_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM landholding_groups g
             WHERE g.id = NEW.landholding_group_id AND g.status = 'ACTIVE') THEN
            RAISE EXCEPTION 'the holder group is not ACTIVE'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        RETURN NEW;
    END IF;
    -- UPDATE: ACTIVE -> ENDED (a right) or RELEASED (a restriction); nothing else changes.
    IF OLD.status <> 'ACTIVE'
       OR NEW.status <> (CASE WHEN rt.is_restriction THEN 'RELEASED' ELSE 'ENDED' END)
       OR to_jsonb(NEW) - ARRAY['status', 'effective_to', 'ended_at', 'ended_by_subject', 'end_reason']
          IS DISTINCT FROM
          to_jsonb(OLD) - ARRAY['status', 'effective_to', 'ended_at', 'ended_by_subject', 'end_reason']
    THEN
        RAISE EXCEPTION 'a land right can only be ended (or a restriction released), never edited or reopened'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NEW.source_ownership_interest_id IS NOT NULL THEN
        SELECT * INTO src FROM ownership_interests WHERE id = NEW.source_ownership_interest_id;
        IF src.is_current OR NEW.effective_to IS DISTINCT FROM src.end_date THEN
            RAISE EXCEPTION 'a PR1-linked OWNERSHIP right ends only with its PR1 ownership interest'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER land_rights_05_guard BEFORE INSERT OR UPDATE OR DELETE ON land_rights
    FOR EACH ROW EXECUTE FUNCTION sl_land_rights_guard();

-- Current ownership-category shares registered through the rights register may not take
-- a parcel past the whole. PR1-linked rows are counted only where PR1 itself counts them
-- (freehold), so this never refuses a PR1 write. Deferred to commit.
CREATE OR REPLACE FUNCTION sl_land_rights_ownership_share_limit() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    total numeric;
BEGIN
    SELECT COALESCE(sum(r.share_numerator::numeric / r.share_denominator), 0) INTO total
      FROM land_rights r JOIN right_types t ON t.code = r.right_type_code
     WHERE r.parcel_id = NEW.parcel_id AND r.status = 'ACTIVE' AND t.category = 'OWNERSHIP'
       AND (r.source_ownership_interest_id IS NULL OR r.pr1_interest_type LIKE 'FREEHOLD%');
    IF total > 1 THEN
        RAISE EXCEPTION 'current ownership shares on parcel % would total % (> 1)', NEW.parcel_id, total
            USING ERRCODE = 'check_violation', CONSTRAINT = 'land_rights_ownership_share_total';
    END IF;
    RETURN NULL;
END
$$;
CREATE CONSTRAINT TRIGGER land_rights_ownership_share_total
    AFTER INSERT ON land_rights
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW WHEN (NEW.source_ownership_interest_id IS NULL AND NEW.share_numerator IS NOT NULL)
    EXECUTE FUNCTION sl_land_rights_ownership_share_limit();

-- ---------------------------------------------------------------------------
-- 5. Right history, written by the database so it cannot be forgotten.
-- ---------------------------------------------------------------------------
CREATE TABLE land_right_events (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    land_right_id       uuid NOT NULL,
    parcel_id           uuid NOT NULL,
    event_type          text NOT NULL,
    effective_on        date NOT NULL,
    -- When the fact happened (a backfilled PR1 interest keeps its PR1 times) ...
    occurred_at         timestamptz NOT NULL,
    -- ... and when the register recorded it.
    recorded_at         timestamptz NOT NULL DEFAULT clock_timestamp(),
    recorded_by_subject text NOT NULL,
    origin              text NOT NULL,
    reason              text,
    CONSTRAINT land_right_events_right_fk FOREIGN KEY (land_right_id, parcel_id)
        REFERENCES land_rights (id, parcel_id) ON DELETE RESTRICT,
    CONSTRAINT land_right_events_type CHECK (event_type IN ('CREATED', 'ENDED', 'RELEASED')),
    CONSTRAINT land_right_events_origin CHECK (
        origin IN ('PR1_BACKFILL', 'PR1_SYNC', 'RIGHTS_REGISTER'))
);
CREATE INDEX land_right_events_right_idx ON land_right_events (land_right_id, recorded_at);
CREATE INDEX land_right_events_parcel_idx ON land_right_events (parcel_id, recorded_at);
CREATE TRIGGER land_right_events_append_only BEFORE UPDATE OR DELETE ON land_right_events
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();

CREATE OR REPLACE FUNCTION sl_land_rights_record_event() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO land_right_events
            (land_right_id, parcel_id, event_type, effective_on, occurred_at,
             recorded_by_subject, origin)
        VALUES (NEW.id, NEW.parcel_id, 'CREATED', NEW.effective_from, NEW.created_at,
                NEW.created_by_subject, NEW.origin);
        IF NEW.status <> 'ACTIVE' THEN
            -- A closed PR1 interest is backfilled with both of its facts.
            INSERT INTO land_right_events
                (land_right_id, parcel_id, event_type, effective_on, occurred_at,
                 recorded_by_subject, origin, reason)
            VALUES (NEW.id, NEW.parcel_id, CASE WHEN NEW.status = 'RELEASED' THEN 'RELEASED' ELSE 'ENDED' END,
                    NEW.effective_to, NEW.ended_at, NEW.ended_by_subject, NEW.origin, NEW.end_reason);
        END IF;
    ELSIF OLD.status = 'ACTIVE' AND NEW.status <> 'ACTIVE' THEN
        INSERT INTO land_right_events
            (land_right_id, parcel_id, event_type, effective_on, occurred_at,
             recorded_by_subject, origin, reason)
        VALUES (NEW.id, NEW.parcel_id, CASE WHEN NEW.status = 'RELEASED' THEN 'RELEASED' ELSE 'ENDED' END,
                NEW.effective_to, NEW.ended_at, NEW.ended_by_subject,
                CASE WHEN NEW.source_ownership_interest_id IS NOT NULL THEN 'PR1_SYNC'
                     ELSE 'RIGHTS_REGISTER' END,
                NEW.end_reason);
    END IF;
    RETURN NULL;
END
$$;
CREATE TRIGGER land_rights_record_event AFTER INSERT OR UPDATE ON land_rights
    FOR EACH ROW EXECUTE FUNCTION sl_land_rights_record_event();

-- ---------------------------------------------------------------------------
-- 6. Restriction details. RECORDED ONLY: no transaction is blocked in PR2-M2.
-- ---------------------------------------------------------------------------
CREATE TABLE restriction_details (
    land_right_id       uuid PRIMARY KEY,
    parcel_id           uuid NOT NULL,
    basis               text NOT NULL,
    source_authority    text NOT NULL,
    source_reference    text NOT NULL,
    affected_right_id   uuid,
    expires_on          date,
    enforcement         text NOT NULL DEFAULT 'RECORDED_ONLY',
    created_at          timestamptz NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT restriction_details_right_fk FOREIGN KEY (land_right_id, parcel_id)
        REFERENCES land_rights (id, parcel_id) ON DELETE RESTRICT,
    -- The affected right must be on the same parcel.
    CONSTRAINT restriction_details_affected_same_parcel FOREIGN KEY (affected_right_id, parcel_id)
        REFERENCES land_rights (id, parcel_id) ON DELETE RESTRICT,
    CONSTRAINT restriction_details_not_self CHECK (
        affected_right_id IS NULL OR affected_right_id <> land_right_id),
    CONSTRAINT restriction_details_basis CHECK (basis IN (
        'COURT', 'ADMINISTRATIVE', 'MORTGAGE_LIEN', 'GOVERNMENT_NOTICE', 'OTHER')),
    CONSTRAINT restriction_details_authority_length CHECK (
        char_length(source_authority) BETWEEN 3 AND 200),
    CONSTRAINT restriction_details_reference_length CHECK (
        char_length(source_reference) BETWEEN 3 AND 200),
    -- PR2-M2 records restrictions only. Enforcement arrives with PR2-M5 (ADR-0024).
    CONSTRAINT restriction_details_recorded_only CHECK (enforcement = 'RECORDED_ONLY')
);
CREATE INDEX restriction_details_parcel_idx ON restriction_details (parcel_id);
CREATE INDEX restriction_details_affected_idx ON restriction_details (affected_right_id)
    WHERE affected_right_id IS NOT NULL;
CREATE TRIGGER restriction_details_append_only BEFORE UPDATE OR DELETE ON restriction_details
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();
COMMENT ON TABLE restriction_details IS
    'PR2-M2 restriction facts, RECORDED ONLY (not enforced until PR2-M5). Legal force: '
    'LEGAL VALIDATION REQUIRED.';

CREATE OR REPLACE FUNCTION sl_restriction_details_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM land_rights r JOIN right_types t ON t.code = r.right_type_code
                    WHERE r.id = NEW.land_right_id AND t.is_restriction AND r.status = 'ACTIVE') THEN
        RAISE EXCEPTION 'restriction details belong to an ACTIVE restriction right'
            USING ERRCODE = 'check_violation', CONSTRAINT = 'restriction_details_is_restriction';
    END IF;
    IF NEW.affected_right_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM land_rights r JOIN right_types t ON t.code = r.right_type_code
         WHERE r.id = NEW.affected_right_id AND NOT t.is_restriction AND r.status = 'ACTIVE') THEN
        RAISE EXCEPTION 'a restriction may only name an ACTIVE non-restriction right'
            USING ERRCODE = 'check_violation', CONSTRAINT = 'restriction_details_affected_right';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER restriction_details_05_guard BEFORE INSERT ON restriction_details
    FOR EACH ROW EXECUTE FUNCTION sl_restriction_details_guard();

-- Every restriction right has its details by commit.
CREATE OR REPLACE FUNCTION sl_land_rights_restriction_has_details() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM right_types t WHERE t.code = NEW.right_type_code AND t.is_restriction)
       AND NOT EXISTS (SELECT 1 FROM restriction_details d WHERE d.land_right_id = NEW.id) THEN
        RAISE EXCEPTION 'restriction % has no restriction details', NEW.right_ref
            USING ERRCODE = 'check_violation', CONSTRAINT = 'land_rights_restriction_details';
    END IF;
    RETURN NULL;
END
$$;
CREATE CONSTRAINT TRIGGER land_rights_restriction_details
    AFTER INSERT ON land_rights
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION sl_land_rights_restriction_has_details();

-- ---------------------------------------------------------------------------
-- 7. Consent / acknowledgment evidence. Append-only. NO threshold, NO count.
-- ---------------------------------------------------------------------------
CREATE TABLE group_consent_records (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    group_id            uuid NOT NULL REFERENCES landholding_groups (id) ON DELETE RESTRICT,
    subject_kind        text NOT NULL,
    land_right_id       uuid REFERENCES land_rights (id) ON DELETE RESTRICT,
    parcel_id           uuid REFERENCES parcels (id) ON DELETE RESTRICT,
    subject_reference   text,
    respondent_kind     text NOT NULL,
    member_id           uuid,
    representative_id   uuid,
    response            text NOT NULL,
    responded_on        date NOT NULL,
    evidence_reference  text,
    note                text,
    recorded_by_subject text NOT NULL,
    recorded_at         timestamptz NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT group_consent_records_member_fk FOREIGN KEY (member_id, group_id)
        REFERENCES landholding_group_members (id, group_id) ON DELETE RESTRICT,
    CONSTRAINT group_consent_records_representative_fk FOREIGN KEY (representative_id, group_id)
        REFERENCES landholding_group_representatives (id, group_id) ON DELETE RESTRICT,
    CONSTRAINT group_consent_records_subject_kind CHECK (
        subject_kind IN ('LAND_RIGHT', 'PARCEL', 'GROUP_ADMINISTRATION', 'OTHER')),
    CONSTRAINT group_consent_records_subject_shape CHECK (
        (subject_kind = 'LAND_RIGHT' AND land_right_id IS NOT NULL AND parcel_id IS NULL)
        OR (subject_kind = 'PARCEL' AND parcel_id IS NOT NULL AND land_right_id IS NULL)
        OR (subject_kind IN ('GROUP_ADMINISTRATION', 'OTHER')
            AND land_right_id IS NULL AND parcel_id IS NULL)),
    CONSTRAINT group_consent_records_respondent_shape CHECK (
        (respondent_kind = 'MEMBER' AND member_id IS NOT NULL AND representative_id IS NULL)
        OR (respondent_kind = 'REPRESENTATIVE' AND representative_id IS NOT NULL
            AND member_id IS NULL)),
    CONSTRAINT group_consent_records_response CHECK (
        response IN ('ACKNOWLEDGED', 'CONSENTED', 'DECLINED')),
    CONSTRAINT group_consent_records_reference_length CHECK (
        subject_reference IS NULL OR char_length(subject_reference) BETWEEN 3 AND 120),
    CONSTRAINT group_consent_records_evidence_length CHECK (
        evidence_reference IS NULL OR char_length(evidence_reference) BETWEEN 3 AND 200),
    CONSTRAINT group_consent_records_note_length CHECK (note IS NULL OR char_length(note) <= 1000)
);
CREATE INDEX group_consent_records_group_idx ON group_consent_records (group_id, recorded_at);
CREATE TRIGGER group_consent_records_append_only BEFORE UPDATE OR DELETE ON group_consent_records
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();
COMMENT ON TABLE group_consent_records IS
    'PR2-M2 consent / acknowledgment EVIDENCE only. Never counted; no threshold. Legal effect '
    'of group consent: LEGAL VALIDATION REQUIRED.';

CREATE OR REPLACE FUNCTION sl_group_consent_records_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM landholding_groups g
                    WHERE g.id = NEW.group_id AND g.status = 'ACTIVE') THEN
        RAISE EXCEPTION 'consent evidence requires an ACTIVE landholding group'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF (NEW.member_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM landholding_group_members m
             WHERE m.id = NEW.member_id AND m.status = 'ACTIVE'))
       OR (NEW.representative_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM landholding_group_representatives r
             WHERE r.id = NEW.representative_id AND r.status = 'ACTIVE')) THEN
        RAISE EXCEPTION 'the respondent is not an ACTIVE member or representative of the group'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER group_consent_records_05_guard BEFORE INSERT ON group_consent_records
    FOR EACH ROW EXECUTE FUNCTION sl_group_consent_records_guard();

-- ---------------------------------------------------------------------------
-- 8. Parcel landholding classification (historised; no column on parcels).
-- ---------------------------------------------------------------------------
CREATE TABLE parcel_landholding_classifications (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    parcel_id           uuid NOT NULL REFERENCES parcels (id) ON DELETE RESTRICT,
    classification_code text NOT NULL REFERENCES landholding_classifications (code)
                            ON DELETE RESTRICT,
    status              text NOT NULL DEFAULT 'ACTIVE',
    basis_note          text NOT NULL,
    created_by_subject  text NOT NULL,
    created_at          timestamptz NOT NULL DEFAULT clock_timestamp(),
    ended_at            timestamptz,
    ended_by_subject    text,
    end_reason          text,
    CONSTRAINT parcel_landholding_classifications_status CHECK (status IN ('ACTIVE', 'ENDED')),
    CONSTRAINT parcel_landholding_classifications_end_shape CHECK (
        (status = 'ACTIVE' AND ended_at IS NULL AND ended_by_subject IS NULL AND end_reason IS NULL)
        OR (status = 'ENDED' AND ended_at IS NOT NULL AND ended_by_subject IS NOT NULL
            AND end_reason IS NOT NULL)),
    CONSTRAINT parcel_landholding_classifications_note_length CHECK (
        char_length(basis_note) BETWEEN 3 AND 500),
    CONSTRAINT parcel_landholding_classifications_reason_length CHECK (
        end_reason IS NULL OR char_length(end_reason) BETWEEN 3 AND 500)
);
CREATE UNIQUE INDEX parcel_landholding_classifications_one_active
    ON parcel_landholding_classifications (parcel_id) WHERE status = 'ACTIVE';
CREATE INDEX parcel_landholding_classifications_parcel_idx
    ON parcel_landholding_classifications (parcel_id, created_at);

CREATE OR REPLACE FUNCTION sl_parcel_landholding_classifications_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'parcel classifications are ended, never deleted'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF TG_OP = 'INSERT' THEN
        IF NEW.status <> 'ACTIVE' THEN
            RAISE EXCEPTION 'a new parcel classification starts ACTIVE'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        IF NOT EXISTS (SELECT 1 FROM landholding_classifications c
                        WHERE c.code = NEW.classification_code AND c.applies_to_parcels
                          AND c.is_active) THEN
            RAISE EXCEPTION 'classification % does not apply to parcels', NEW.classification_code
                USING ERRCODE = 'check_violation',
                      CONSTRAINT = 'parcel_landholding_classifications_applies';
        END IF;
        RETURN NEW;
    END IF;
    IF OLD.status <> 'ACTIVE' OR NEW.status <> 'ENDED'
       OR to_jsonb(NEW) - ARRAY['status', 'ended_at', 'ended_by_subject', 'end_reason']
          IS DISTINCT FROM
          to_jsonb(OLD) - ARRAY['status', 'ended_at', 'ended_by_subject', 'end_reason'] THEN
        RAISE EXCEPTION 'a parcel classification can only be ended, never edited or reopened'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER parcel_landholding_classifications_05_guard
    BEFORE INSERT OR UPDATE OR DELETE ON parcel_landholding_classifications
    FOR EACH ROW EXECUTE FUNCTION sl_parcel_landholding_classifications_guard();

-- ---------------------------------------------------------------------------
-- 9. Backfill: one OWNERSHIP right per PR1 ownership interest (PR1 rows untouched).
-- ---------------------------------------------------------------------------
INSERT INTO land_rights (
    parcel_id, right_type_code, holder_type, person_id, institution_id, status,
    effective_from, effective_to, share_numerator, share_denominator, pr1_interest_type,
    source_ownership_interest_id, origin, created_by_subject, created_at, ended_at,
    ended_by_subject, end_reason)
SELECT o.parcel_id, 'OWNERSHIP',
       CASE WHEN o.person_id IS NOT NULL THEN 'PERSON' ELSE 'INSTITUTION' END,
       o.person_id, o.institution_id,
       CASE WHEN o.is_current THEN 'ACTIVE' ELSE 'ENDED' END,
       o.start_date, o.end_date, o.share_numerator, o.share_denominator, o.interest_type,
       o.id, 'PR1_BACKFILL', o.created_by_subject, o.created_at, o.closed_at,
       o.closed_by_subject,
       CASE WHEN o.is_current THEN NULL
            ELSE 'PR1 ownership interest closed (' || COALESCE(o.end_reason, 'UNSPECIFIED') || ')' END
  FROM ownership_interests o
 WHERE NOT EXISTS (SELECT 1 FROM land_rights r WHERE r.source_ownership_interest_id = o.id)
 ORDER BY o.created_at, o.id;

-- ---------------------------------------------------------------------------
-- 10. Keep the PR1 link in step inside every PR1 transaction.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION sl_ownership_interests_sync_land_right() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    changed integer;
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO land_rights (
            parcel_id, right_type_code, holder_type, person_id, institution_id, status,
            effective_from, effective_to, share_numerator, share_denominator, pr1_interest_type,
            source_ownership_interest_id, origin, created_by_subject, created_at, ended_at,
            ended_by_subject, end_reason)
        VALUES (
            NEW.parcel_id, 'OWNERSHIP',
            CASE WHEN NEW.person_id IS NOT NULL THEN 'PERSON' ELSE 'INSTITUTION' END,
            NEW.person_id, NEW.institution_id,
            CASE WHEN NEW.is_current THEN 'ACTIVE' ELSE 'ENDED' END,
            NEW.start_date, NEW.end_date, NEW.share_numerator, NEW.share_denominator,
            NEW.interest_type, NEW.id, 'PR1_SYNC', NEW.created_by_subject, NEW.created_at,
            NEW.closed_at, NEW.closed_by_subject,
            CASE WHEN NEW.is_current THEN NULL
                 ELSE 'PR1 ownership interest closed (' || COALESCE(NEW.end_reason, 'UNSPECIFIED') || ')'
            END);
    ELSIF OLD.is_current AND NOT NEW.is_current THEN
        UPDATE land_rights
           SET status = 'ENDED', effective_to = NEW.end_date, ended_at = NEW.closed_at,
               ended_by_subject = NEW.closed_by_subject,
               end_reason = 'PR1 ownership interest closed ('
                            || COALESCE(NEW.end_reason, 'UNSPECIFIED') || ')'
         WHERE source_ownership_interest_id = NEW.id AND status = 'ACTIVE';
        GET DIAGNOSTICS changed = ROW_COUNT;
        IF changed <> 1 THEN
            RAISE EXCEPTION 'ownership interest % has no current linked OWNERSHIP right', NEW.id
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
    END IF;
    RETURN NULL;
END
$$;
CREATE TRIGGER ownership_interests_sync_land_right
    AFTER INSERT OR UPDATE ON ownership_interests
    FOR EACH ROW EXECUTE FUNCTION sl_ownership_interests_sync_land_right();

-- ---------------------------------------------------------------------------
-- 11. Audit resource types (ADR-0029 PR2-M2 slice). PR1 and M1 rows untouched.
-- ---------------------------------------------------------------------------
ALTER TABLE audit_events DROP CONSTRAINT audit_events_resource_type;
ALTER TABLE audit_events ADD CONSTRAINT audit_events_resource_type CHECK (
    resource_type IN ('APPLICATION', 'SURVEY', 'PARCEL', 'OWNERSHIP', 'REVIEW_QUEUE',
                      'DOCUMENT', 'SURVEY_PHOTO', 'REGISTRATION_ANCHOR', 'BLOCKCHAIN',
                      'CERTIFICATE', 'OWNERSHIP_TRANSFER', 'USER_ACCOUNT', 'USER_MEMBERSHIP',
                      'MEMBERSHIP_SCOPE', 'PERMISSION_GRANT', 'ORGANIZATION', 'AUDIT_LOG',
                      'REPORT', 'LANDHOLDING_GROUP', 'GROUP_MEMBER', 'GROUP_REPRESENTATIVE',
                      'GROUP_CONSENT', 'LAND_RIGHT', 'RESTRICTION', 'PARCEL_CLASSIFICATION')
);
"""


def upgrade() -> None:
    if context.is_offline_mode():
        op.execute(SQL)
        return
    await_only(op.get_bind().connection.driver_connection.execute(SQL))


def downgrade() -> None:
    raise RuntimeError(
        "PR2-M2 intentionally refuses downgrade: landholding group, membership, "
        "representation, consent and land-right history are evidence and must be retained."
    )
