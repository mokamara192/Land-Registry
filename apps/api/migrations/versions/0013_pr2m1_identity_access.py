"""PR2-M1 identity, organizations, memberships, jurisdiction scopes, grants and audit v2.

Revision ID: 0013_pr2m1_identity_access
Revises: 0012_m9_ownership_transfers

(The revision id is kept within alembic_version's varchar(32).)

Additive only. No PR1 table is rewritten and no PR1 row changes. ADR-0018 and
ADR-0019 (Accepted with their PR2-M1 clarifications) and the PR2-M1 part of
ADR-0029.

* ``organizations`` - synthetic registry organizations: one national registry,
  district land offices, and types reserved for later milestones. A district
  land office belongs to exactly one district; the national registry to none.
* ``user_accounts`` - one row per Keycloak subject, created on the first
  authenticated request (or by the identity seed). Holds the registry-side
  account status: a ``DISABLED`` account is refused every permission by the API
  regardless of the token it presents.
* ``user_memberships`` - user x organization x role. Ended, never edited or
  deleted. A role can only be held in an organization type that suits it.
* ``membership_scopes`` - the geographic jurisdiction of a membership:
  NATIONAL, DISTRICT, ADMIN_AREA or COMMUNITY, with exactly the matching
  references (CHECK). A district office can only hold scopes inside its own
  district. Revoked, never edited or deleted.
* ``membership_permission_grants`` - optional permissions on a membership. The
  role ceiling is enforced by the API (the permission catalogue lives in code);
  the database guarantees shape, history and that only an active membership
  receives a grant.
* ``audit_events`` - nullable PR2 context columns (actor account, organization,
  permission, resolved district, previous and new state) and the new resource
  types. Append-only exactly as before; PR1 rows are untouched.

Downgrade is refused, as for 0009-0012: the audit context and the membership
history are evidence and must be retained.

PROTOTYPE: organizations, memberships and jurisdictions are synthetic. Which real
office may exercise which power: LEGAL VALIDATION REQUIRED.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import context, op
from sqlalchemy.util import await_only

revision: str = "0013_pr2m1_identity_access"
down_revision: str | None = "0012_m9_ownership_transfers"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SQL = r"""
-- ---------------------------------------------------------------------------
-- 1. Organizations.
-- ---------------------------------------------------------------------------
CREATE TABLE organizations (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    code                text NOT NULL,
    name                text NOT NULL,
    organization_type   text NOT NULL,
    parent_id           uuid REFERENCES organizations (id) ON DELETE RESTRICT,
    district_id         uuid REFERENCES districts (id) ON DELETE RESTRICT,
    is_active           boolean NOT NULL DEFAULT true,
    is_synthetic        boolean NOT NULL DEFAULT true,
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT organizations_code_key UNIQUE (code),
    CONSTRAINT organizations_code_shape CHECK (code ~ '^[A-Z][A-Z0-9-]{1,39}$'),
    CONSTRAINT organizations_name_length CHECK (char_length(name) BETWEEN 3 AND 200),
    CONSTRAINT organizations_type CHECK (organization_type IN (
        'NATIONAL_REGISTRY', 'DISTRICT_LAND_OFFICE', 'COMMUNITY_BODY',
        'LANDHOLDING_ORGANIZATION', 'PARTNER_INSTITUTION')),
    CONSTRAINT organizations_district_office_has_district CHECK (
        organization_type <> 'DISTRICT_LAND_OFFICE' OR district_id IS NOT NULL),
    CONSTRAINT organizations_registry_is_national CHECK (
        organization_type <> 'NATIONAL_REGISTRY' OR district_id IS NULL),
    CONSTRAINT organizations_not_own_parent CHECK (parent_id IS NULL OR parent_id <> id),
    -- PROTOTYPE: every organization is synthetic.
    CONSTRAINT organizations_synthetic CHECK (is_synthetic)
);
CREATE INDEX organizations_district_idx ON organizations (district_id);
CREATE TRIGGER organizations_set_updated_at BEFORE UPDATE ON organizations
    FOR EACH ROW EXECUTE FUNCTION sl_set_updated_at();
CREATE TRIGGER organizations_no_delete BEFORE DELETE ON organizations
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();

CREATE OR REPLACE FUNCTION sl_organizations_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF (NEW.code, NEW.organization_type, NEW.district_id)
       IS DISTINCT FROM (OLD.code, OLD.organization_type, OLD.district_id) THEN
        RAISE EXCEPTION 'organization % identity, type and district are immutable', OLD.code
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER organizations_05_guard BEFORE UPDATE ON organizations
    FOR EACH ROW EXECUTE FUNCTION sl_organizations_guard();

COMMENT ON TABLE organizations IS
    'PR2-M1 synthetic registry organizations. PROTOTYPE; real mandates: LEGAL VALIDATION REQUIRED.';

-- ---------------------------------------------------------------------------
-- 2. User accounts (registry-side record of a Keycloak subject).
-- ---------------------------------------------------------------------------
CREATE TABLE user_accounts (
    id                          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    keycloak_subject            text NOT NULL,
    username                    text NOT NULL,
    display_name                text,
    account_status              text NOT NULL DEFAULT 'ACTIVE',
    person_id                   uuid REFERENCES persons (id) ON DELETE RESTRICT,
    is_synthetic                boolean NOT NULL DEFAULT true,
    first_seen_at               timestamptz,
    last_seen_at                timestamptz,
    status_changed_at           timestamptz,
    status_changed_by_subject   text,
    status_reason               text,
    version                     integer NOT NULL DEFAULT 1,
    created_at                  timestamptz NOT NULL DEFAULT now(),
    updated_at                  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT user_accounts_subject_key UNIQUE (keycloak_subject),
    CONSTRAINT user_accounts_subject_length CHECK (char_length(keycloak_subject) BETWEEN 1 AND 128),
    CONSTRAINT user_accounts_username_length CHECK (char_length(username) BETWEEN 1 AND 255),
    CONSTRAINT user_accounts_display_name_length CHECK (
        display_name IS NULL OR char_length(display_name) <= 255),
    CONSTRAINT user_accounts_status CHECK (account_status IN ('ACTIVE', 'DISABLED')),
    CONSTRAINT user_accounts_disabled_has_reason CHECK (
        account_status = 'ACTIVE'
        OR (status_changed_at IS NOT NULL AND status_changed_by_subject IS NOT NULL
            AND status_reason IS NOT NULL)),
    CONSTRAINT user_accounts_reason_length CHECK (
        status_reason IS NULL OR char_length(status_reason) BETWEEN 3 AND 500),
    CONSTRAINT user_accounts_version_positive CHECK (version >= 1),
    -- PROTOTYPE: every account belongs to a synthetic identity.
    CONSTRAINT user_accounts_synthetic CHECK (is_synthetic)
);
CREATE INDEX user_accounts_username_idx ON user_accounts (username);
CREATE INDEX user_accounts_person_idx ON user_accounts (person_id);
CREATE TRIGGER user_accounts_set_updated_at BEFORE UPDATE ON user_accounts
    FOR EACH ROW EXECUTE FUNCTION sl_set_updated_at();
CREATE TRIGGER user_accounts_no_delete BEFORE DELETE ON user_accounts
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();

CREATE OR REPLACE FUNCTION sl_user_accounts_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.keycloak_subject IS DISTINCT FROM OLD.keycloak_subject THEN
        RAISE EXCEPTION 'a user account subject is immutable'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF OLD.first_seen_at IS NOT NULL AND NEW.first_seen_at IS DISTINCT FROM OLD.first_seen_at THEN
        RAISE EXCEPTION 'first_seen_at is immutable once set'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NEW.account_status IS DISTINCT FROM OLD.account_status
       AND (NEW.status_changed_at IS NOT DISTINCT FROM OLD.status_changed_at
            OR NEW.status_changed_by_subject IS NULL OR NEW.status_reason IS NULL) THEN
        RAISE EXCEPTION 'an account status change must record when, by whom and why'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER user_accounts_05_guard BEFORE UPDATE ON user_accounts
    FOR EACH ROW EXECUTE FUNCTION sl_user_accounts_guard();

-- ---------------------------------------------------------------------------
-- 3. Memberships: user x organization x role. Ended, never edited or deleted.
-- ---------------------------------------------------------------------------
CREATE TABLE user_memberships (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_account_id     uuid NOT NULL REFERENCES user_accounts (id) ON DELETE RESTRICT,
    organization_id     uuid NOT NULL REFERENCES organizations (id) ON DELETE RESTRICT,
    role                text NOT NULL,
    status              text NOT NULL DEFAULT 'ACTIVE',
    reason              text NOT NULL,
    created_by_subject  text NOT NULL,
    created_at          timestamptz NOT NULL DEFAULT clock_timestamp(),
    ended_at            timestamptz,
    ended_by_subject    text,
    end_reason          text,
    -- Citizens are relationship-scoped and hold no membership.
    CONSTRAINT user_memberships_role CHECK (role IN (
        'surveyor', 'land_officer', 'district_admin', 'legal_finance_compliance',
        'national_admin')),
    CONSTRAINT user_memberships_status CHECK (status IN ('ACTIVE', 'ENDED')),
    CONSTRAINT user_memberships_end_shape CHECK (
        (status = 'ACTIVE' AND ended_at IS NULL AND ended_by_subject IS NULL AND end_reason IS NULL)
        OR (status = 'ENDED' AND ended_at IS NOT NULL AND ended_by_subject IS NOT NULL
            AND end_reason IS NOT NULL)),
    CONSTRAINT user_memberships_reason_length CHECK (char_length(reason) BETWEEN 3 AND 500),
    CONSTRAINT user_memberships_end_reason_length CHECK (
        end_reason IS NULL OR char_length(end_reason) BETWEEN 3 AND 500)
);
CREATE UNIQUE INDEX user_memberships_one_active
    ON user_memberships (user_account_id, organization_id, role) WHERE status = 'ACTIVE';
CREATE INDEX user_memberships_user_idx ON user_memberships (user_account_id);
CREATE INDEX user_memberships_organization_idx ON user_memberships (organization_id);

CREATE OR REPLACE FUNCTION sl_user_memberships_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    org_type text;
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'user_memberships are ended, never deleted'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF TG_OP = 'INSERT' THEN
        IF NEW.status <> 'ACTIVE' THEN
            RAISE EXCEPTION 'a new membership starts ACTIVE'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        SELECT o.organization_type INTO org_type
          FROM organizations o WHERE o.id = NEW.organization_id AND o.is_active;
        IF org_type IS NULL THEN
            RAISE EXCEPTION 'a membership requires an active organization'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        IF NOT (
            (NEW.role = 'national_admin' AND org_type = 'NATIONAL_REGISTRY')
            OR (NEW.role IN ('district_admin', 'land_officer', 'surveyor')
                AND org_type = 'DISTRICT_LAND_OFFICE')
            OR (NEW.role = 'legal_finance_compliance'
                AND org_type IN ('NATIONAL_REGISTRY', 'DISTRICT_LAND_OFFICE'))
        ) THEN
            RAISE EXCEPTION 'role % cannot be held in a % organization', NEW.role, org_type
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    -- UPDATE: the only change is ACTIVE -> ENDED with its end facts.
    IF OLD.status <> 'ACTIVE' OR NEW.status <> 'ENDED'
       OR (NEW.user_account_id, NEW.organization_id, NEW.role, NEW.reason,
           NEW.created_by_subject, NEW.created_at)
          IS DISTINCT FROM
          (OLD.user_account_id, OLD.organization_id, OLD.role, OLD.reason,
           OLD.created_by_subject, OLD.created_at) THEN
        RAISE EXCEPTION 'a membership can only be ended, never edited or reopened'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER user_memberships_05_guard BEFORE INSERT OR UPDATE OR DELETE ON user_memberships
    FOR EACH ROW EXECUTE FUNCTION sl_user_memberships_guard();

-- ---------------------------------------------------------------------------
-- 4. Membership scopes (geographic jurisdiction). Revoked, never edited or deleted.
-- ---------------------------------------------------------------------------
CREATE TABLE membership_scopes (
    id                      uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    membership_id           uuid NOT NULL REFERENCES user_memberships (id) ON DELETE RESTRICT,
    scope_level             text NOT NULL,
    district_id             uuid REFERENCES districts (id) ON DELETE RESTRICT,
    administrative_area_id  uuid,
    community_id            uuid,
    status                  text NOT NULL DEFAULT 'ACTIVE',
    reason                  text NOT NULL,
    created_by_subject      text NOT NULL,
    created_at              timestamptz NOT NULL DEFAULT clock_timestamp(),
    revoked_at              timestamptz,
    revoked_by_subject      text,
    revoke_reason           text,
    CONSTRAINT membership_scopes_level CHECK (scope_level IN (
        'NATIONAL', 'DISTRICT', 'ADMIN_AREA', 'COMMUNITY')),
    -- Exactly the references of the level, never more or fewer.
    CONSTRAINT membership_scopes_shape CHECK (
        (scope_level = 'NATIONAL' AND district_id IS NULL
            AND administrative_area_id IS NULL AND community_id IS NULL)
        OR (scope_level = 'DISTRICT' AND district_id IS NOT NULL
            AND administrative_area_id IS NULL AND community_id IS NULL)
        OR (scope_level = 'ADMIN_AREA' AND district_id IS NOT NULL
            AND administrative_area_id IS NOT NULL AND community_id IS NULL)
        OR (scope_level = 'COMMUNITY' AND district_id IS NOT NULL
            AND administrative_area_id IS NULL AND community_id IS NOT NULL)),
    -- An area or community must lie in the scope's district.
    CONSTRAINT membership_scopes_area_same_district FOREIGN KEY (administrative_area_id, district_id)
        REFERENCES administrative_areas (id, district_id) ON DELETE RESTRICT,
    CONSTRAINT membership_scopes_community_same_district FOREIGN KEY (community_id, district_id)
        REFERENCES communities (id, district_id) ON DELETE RESTRICT,
    CONSTRAINT membership_scopes_status CHECK (status IN ('ACTIVE', 'REVOKED')),
    CONSTRAINT membership_scopes_revoke_shape CHECK (
        (status = 'ACTIVE' AND revoked_at IS NULL AND revoked_by_subject IS NULL
            AND revoke_reason IS NULL)
        OR (status = 'REVOKED' AND revoked_at IS NOT NULL AND revoked_by_subject IS NOT NULL
            AND revoke_reason IS NOT NULL)),
    CONSTRAINT membership_scopes_reason_length CHECK (char_length(reason) BETWEEN 3 AND 500),
    CONSTRAINT membership_scopes_revoke_reason_length CHECK (
        revoke_reason IS NULL OR char_length(revoke_reason) BETWEEN 3 AND 500)
);
CREATE UNIQUE INDEX membership_scopes_one_active ON membership_scopes (
    membership_id, scope_level,
    COALESCE(district_id, '00000000-0000-0000-0000-000000000000'::uuid),
    COALESCE(administrative_area_id, '00000000-0000-0000-0000-000000000000'::uuid),
    COALESCE(community_id, '00000000-0000-0000-0000-000000000000'::uuid)
) WHERE status = 'ACTIVE';
CREATE INDEX membership_scopes_membership_idx ON membership_scopes (membership_id);
CREATE INDEX membership_scopes_district_idx ON membership_scopes (district_id);

CREATE OR REPLACE FUNCTION sl_membership_scopes_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    org_type text;
    org_district uuid;
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'membership_scopes are revoked, never deleted'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF TG_OP = 'INSERT' THEN
        IF NEW.status <> 'ACTIVE' THEN
            RAISE EXCEPTION 'a new scope starts ACTIVE'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        SELECT o.organization_type, o.district_id INTO org_type, org_district
          FROM user_memberships m JOIN organizations o ON o.id = m.organization_id
         WHERE m.id = NEW.membership_id AND m.status = 'ACTIVE';
        IF org_type IS NULL THEN
            RAISE EXCEPTION 'a scope requires an active membership'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        -- A district office can only hold jurisdiction inside its own district.
        IF org_type = 'DISTRICT_LAND_OFFICE'
           AND (NEW.scope_level = 'NATIONAL' OR NEW.district_id IS DISTINCT FROM org_district) THEN
            RAISE EXCEPTION 'a district office membership cannot hold jurisdiction outside its district'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF OLD.status <> 'ACTIVE' OR NEW.status <> 'REVOKED'
       OR (NEW.membership_id, NEW.scope_level, NEW.district_id, NEW.administrative_area_id,
           NEW.community_id, NEW.reason, NEW.created_by_subject, NEW.created_at)
          IS DISTINCT FROM
          (OLD.membership_id, OLD.scope_level, OLD.district_id, OLD.administrative_area_id,
           OLD.community_id, OLD.reason, OLD.created_by_subject, OLD.created_at) THEN
        RAISE EXCEPTION 'a scope can only be revoked, never edited or restored'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER membership_scopes_05_guard BEFORE INSERT OR UPDATE OR DELETE ON membership_scopes
    FOR EACH ROW EXECUTE FUNCTION sl_membership_scopes_guard();

-- ---------------------------------------------------------------------------
-- 5. Permission grants on a membership. Revoked, never edited or deleted.
-- ---------------------------------------------------------------------------
CREATE TABLE membership_permission_grants (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    membership_id       uuid NOT NULL REFERENCES user_memberships (id) ON DELETE RESTRICT,
    permission          text NOT NULL,
    status              text NOT NULL DEFAULT 'ACTIVE',
    reason              text NOT NULL,
    granted_by_subject  text NOT NULL,
    granted_at          timestamptz NOT NULL DEFAULT clock_timestamp(),
    revoked_at          timestamptz,
    revoked_by_subject  text,
    revoke_reason       text,
    CONSTRAINT membership_permission_grants_shape CHECK (permission ~ '^[a-z_]{2,40}:[a-z_]{2,40}$'),
    CONSTRAINT membership_permission_grants_status CHECK (status IN ('ACTIVE', 'REVOKED')),
    CONSTRAINT membership_permission_grants_revoke_shape CHECK (
        (status = 'ACTIVE' AND revoked_at IS NULL AND revoked_by_subject IS NULL
            AND revoke_reason IS NULL)
        OR (status = 'REVOKED' AND revoked_at IS NOT NULL AND revoked_by_subject IS NOT NULL
            AND revoke_reason IS NOT NULL)),
    CONSTRAINT membership_permission_grants_reason_length CHECK (
        char_length(reason) BETWEEN 3 AND 500),
    CONSTRAINT membership_permission_grants_revoke_reason_length CHECK (
        revoke_reason IS NULL OR char_length(revoke_reason) BETWEEN 3 AND 500)
);
CREATE UNIQUE INDEX membership_permission_grants_one_active
    ON membership_permission_grants (membership_id, permission) WHERE status = 'ACTIVE';
CREATE INDEX membership_permission_grants_membership_idx
    ON membership_permission_grants (membership_id);

CREATE OR REPLACE FUNCTION sl_membership_permission_grants_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'membership_permission_grants are revoked, never deleted'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF TG_OP = 'INSERT' THEN
        IF NEW.status <> 'ACTIVE' THEN
            RAISE EXCEPTION 'a new grant starts ACTIVE'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        IF NOT EXISTS (
            SELECT 1 FROM user_memberships m WHERE m.id = NEW.membership_id AND m.status = 'ACTIVE'
        ) THEN
            RAISE EXCEPTION 'a grant requires an active membership'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        RETURN NEW;
    END IF;
    IF OLD.status <> 'ACTIVE' OR NEW.status <> 'REVOKED'
       OR (NEW.membership_id, NEW.permission, NEW.reason, NEW.granted_by_subject, NEW.granted_at)
          IS DISTINCT FROM
          (OLD.membership_id, OLD.permission, OLD.reason, OLD.granted_by_subject, OLD.granted_at) THEN
        RAISE EXCEPTION 'a grant can only be revoked, never edited or restored'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER membership_permission_grants_05_guard
    BEFORE INSERT OR UPDATE OR DELETE ON membership_permission_grants
    FOR EACH ROW EXECUTE FUNCTION sl_membership_permission_grants_guard();

-- Ending a membership revokes nothing implicitly; the API revokes its scopes and
-- grants in the same transaction. An ended membership's scopes and grants are inert
-- either way, because only ACTIVE memberships are read.

-- ---------------------------------------------------------------------------
-- 6. Audit v2 context (ADR-0029, PR2-M1 part). Nullable: PR1 rows stay valid.
-- ---------------------------------------------------------------------------
ALTER TABLE audit_events
    ADD COLUMN actor_user_id uuid,
    ADD COLUMN actor_organization_id uuid,
    ADD COLUMN actor_permission text,
    ADD COLUMN jurisdiction_district_id uuid,
    ADD COLUMN previous_state jsonb,
    ADD COLUMN new_state jsonb;
ALTER TABLE audit_events ADD CONSTRAINT audit_events_actor_permission_shape CHECK (
    actor_permission IS NULL OR actor_permission ~ '^[a-z_]{2,40}:[a-z_]{2,40}$');
ALTER TABLE audit_events ADD CONSTRAINT audit_events_states_bounded CHECK (
    (previous_state IS NULL OR char_length(previous_state::text) <= 4000)
    AND (new_state IS NULL OR char_length(new_state::text) <= 4000));
CREATE INDEX audit_events_occurred_idx ON audit_events (occurred_at DESC, id);
CREATE INDEX audit_events_district_idx ON audit_events (jurisdiction_district_id);

ALTER TABLE audit_events DROP CONSTRAINT audit_events_resource_type;
ALTER TABLE audit_events ADD CONSTRAINT audit_events_resource_type CHECK (
    resource_type IN ('APPLICATION', 'SURVEY', 'PARCEL', 'OWNERSHIP', 'REVIEW_QUEUE',
                      'DOCUMENT', 'SURVEY_PHOTO', 'REGISTRATION_ANCHOR', 'BLOCKCHAIN',
                      'CERTIFICATE', 'OWNERSHIP_TRANSFER', 'USER_ACCOUNT', 'USER_MEMBERSHIP',
                      'MEMBERSHIP_SCOPE', 'PERMISSION_GRANT', 'ORGANIZATION', 'AUDIT_LOG',
                      'REPORT')
);
"""


def upgrade() -> None:
    if context.is_offline_mode():
        op.execute(SQL)
        return
    await_only(op.get_bind().connection.driver_connection.execute(SQL))


def downgrade() -> None:
    raise RuntimeError(
        "PR2-M1 intentionally refuses downgrade: membership, scope and grant history and the "
        "audit context columns are evidence and must be retained."
    )
