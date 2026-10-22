"""PR1-M3 core relational and spatial schema.

Revision ID: 0001_m3_core_schema
Revises:
Create Date: 2026-10-21

What this creates, and why it is written as SQL:

- administrative geography: districts, administrative_areas, communities
- parties: persons, institutions (synthetic-only in the prototype)
- registration_applications: the minimum M4 needs for referential integrity
- parcels + parcel_geometry_versions: the cadastral register and its history
- surveys + survey_points: field-survey persistence with provenance
- ownership_interests + ownership_history: multi-party, historical ownership

The database protects its own integrity. Every rule that can be stated as a
constraint or trigger is enforced here, not only in Python: typed SRID-4326
geometry, validity, server-side measurement in the configured UTM zone, the
centroid zone guard, no interior overlap between active parcels, immutable
parcel identity, append-only history, and fractional-share limits.

Error codes raised by triggers, mapped by the API in app/db/errors.py:
  23514 check_violation          geometry invalid / outside measurement zone
  23P01 exclusion_violation      interior overlap with an active parcel
  55000 object_not_in_prerequisite_state  immutable or append-only record
"""

from __future__ import annotations

import os
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.util import await_only

revision: str = "0001_m3_core_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


EXTENSIONS = """
-- Created by infrastructure/docker/postgis/initdb on a fresh volume; repeated
-- here so a database provisioned any other way still migrates. Extensions are
-- never dropped by a downgrade (see downgrade()).
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pgcrypto;
"""

SHARED_FUNCTIONS = r"""
CREATE OR REPLACE FUNCTION sl_set_updated_at() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END
$$;

CREATE OR REPLACE FUNCTION sl_forbid_mutation() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION '% is append-only: % is not permitted', TG_TABLE_NAME, TG_OP
        USING ERRCODE = 'object_not_in_prerequisite_state';
END
$$;

-- Longitude band of a WGS 84 UTM zone SRID (326xx north, 327xx south).
-- Returns NULLs for any SRID that is not a UTM zone, which the measurement
-- trigger treats as a configuration error.
CREATE OR REPLACE FUNCTION sl_utm_zone_lon_band(
    srid integer,
    OUT min_lon double precision,
    OUT max_lon double precision
)
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT -180.0 + 6.0 * ((srid % 100) - 1), -180.0 + 6.0 * (srid % 100)
     WHERE (srid BETWEEN 32601 AND 32660) OR (srid BETWEEN 32701 AND 32760)
$$;
"""

GEOGRAPHY = r"""
CREATE TABLE districts (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    code            text NOT NULL,
    name            text NOT NULL,
    boundary        geometry(MultiPolygon, 4326),
    boundary_source text NOT NULL,
    is_active       boolean NOT NULL DEFAULT true,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT districts_code_key UNIQUE (code),
    CONSTRAINT districts_name_key UNIQUE (name),
    CONSTRAINT districts_code_format CHECK (code ~ '^[A-Z]{2,6}$'),
    CONSTRAINT districts_name_not_blank CHECK (length(btrim(name)) > 0),
    CONSTRAINT districts_boundary_source CHECK (boundary_source IN ('SYNTHETIC', 'AUTHORITATIVE')),
    CONSTRAINT districts_boundary_valid CHECK (boundary IS NULL OR ST_IsValid(boundary))
);
CREATE INDEX districts_boundary_gix ON districts USING gist (boundary);
CREATE TRIGGER districts_set_updated_at BEFORE UPDATE ON districts
    FOR EACH ROW EXECUTE FUNCTION sl_set_updated_at();

COMMENT ON TABLE districts IS
    'Top-level administrative districts. PR1 seeds Western Area Urban and Western Area Rural '
    'with SYNTHETIC boundaries that are not authoritative administrative geometry.';

-- Neutral sub-district unit. Sierra Leone provinces use chiefdoms; the Western
-- Area does not map neatly onto that structure. Rather than fabricate an
-- administrative hierarchy, one self-referencing table carries a typed unit.
-- LEGAL / ADMINISTRATIVE VALIDATION REQUIRED for the real hierarchy.
CREATE TABLE administrative_areas (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    district_id     uuid NOT NULL REFERENCES districts (id) ON DELETE RESTRICT,
    parent_id       uuid REFERENCES administrative_areas (id) ON DELETE RESTRICT,
    area_type       text NOT NULL,
    code            text NOT NULL,
    name            text NOT NULL,
    boundary        geometry(MultiPolygon, 4326),
    boundary_source text NOT NULL,
    is_active       boolean NOT NULL DEFAULT true,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT administrative_areas_district_code_key UNIQUE (district_id, code),
    CONSTRAINT administrative_areas_id_district_key UNIQUE (id, district_id),
    CONSTRAINT administrative_areas_type CHECK (area_type IN ('CHIEFDOM', 'WARD', 'OTHER')),
    CONSTRAINT administrative_areas_not_own_parent CHECK (parent_id IS NULL OR parent_id <> id),
    CONSTRAINT administrative_areas_boundary_source CHECK (boundary_source IN ('SYNTHETIC', 'AUTHORITATIVE')),
    CONSTRAINT administrative_areas_boundary_valid CHECK (boundary IS NULL OR ST_IsValid(boundary))
);
CREATE INDEX administrative_areas_district_idx ON administrative_areas (district_id);
CREATE INDEX administrative_areas_boundary_gix ON administrative_areas USING gist (boundary);
CREATE TRIGGER administrative_areas_set_updated_at BEFORE UPDATE ON administrative_areas
    FOR EACH ROW EXECUTE FUNCTION sl_set_updated_at();

CREATE TABLE communities (
    id                      uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    district_id             uuid NOT NULL REFERENCES districts (id) ON DELETE RESTRICT,
    administrative_area_id  uuid,
    code                    text NOT NULL,
    name                    text NOT NULL,
    centroid                geometry(Point, 4326),
    is_synthetic            boolean NOT NULL DEFAULT true,
    is_active               boolean NOT NULL DEFAULT true,
    created_at              timestamptz NOT NULL DEFAULT now(),
    updated_at              timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT communities_district_code_key UNIQUE (district_id, code),
    CONSTRAINT communities_id_district_key UNIQUE (id, district_id),
    -- The community's area must lie in the same district as the community.
    CONSTRAINT communities_area_same_district FOREIGN KEY (administrative_area_id, district_id)
        REFERENCES administrative_areas (id, district_id) ON DELETE RESTRICT
);
CREATE INDEX communities_district_idx ON communities (district_id);
CREATE INDEX communities_centroid_gix ON communities USING gist (centroid);
CREATE TRIGGER communities_set_updated_at BEFORE UPDATE ON communities
    FOR EACH ROW EXECUTE FUNCTION sl_set_updated_at();
"""

PARTIES = r"""
-- Minimal party records. No national ID, phone or address in M3: nothing in
-- this milestone needs them, so they are not collected (data minimisation).
CREATE TABLE persons (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    display_name    text NOT NULL,
    is_synthetic    boolean NOT NULL DEFAULT true,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT persons_display_name_not_blank CHECK (length(btrim(display_name)) > 0),
    -- PROTOTYPE GUARD: this database must never hold a real person.
    CONSTRAINT persons_prototype_synthetic_only CHECK (is_synthetic)
);
CREATE TRIGGER persons_set_updated_at BEFORE UPDATE ON persons
    FOR EACH ROW EXECUTE FUNCTION sl_set_updated_at();

CREATE TABLE institutions (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    code                text NOT NULL,
    name                text NOT NULL,
    institution_type    text NOT NULL,
    is_synthetic        boolean NOT NULL DEFAULT true,
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT institutions_code_key UNIQUE (code),
    CONSTRAINT institutions_type CHECK (institution_type IN ('GOVERNMENT', 'PRIVATE', 'COMMUNITY', 'OTHER')),
    CONSTRAINT institutions_prototype_synthetic_only CHECK (is_synthetic)
);
CREATE TRIGGER institutions_set_updated_at BEFORE UPDATE ON institutions
    FOR EACH ROW EXECUTE FUNCTION sl_set_updated_at();
"""

APPLICATIONS = r"""
-- PR1-M3 boundary: only what surveys and parcels need to reference. The status
-- domain, submission workflow and documents belong to PR1-M4, which extends
-- this table with an additive migration.
CREATE TABLE registration_applications (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    reference_no        text NOT NULL,
    applicant_person_id uuid NOT NULL REFERENCES persons (id) ON DELETE RESTRICT,
    district_id         uuid NOT NULL REFERENCES districts (id) ON DELETE RESTRICT,
    community_id        uuid,
    status              text NOT NULL DEFAULT 'DRAFT',
    created_by_subject  text NOT NULL,
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT registration_applications_reference_no_key UNIQUE (reference_no),
    CONSTRAINT registration_applications_reference_format CHECK (reference_no ~ '^APP-[0-9]{4}-[0-9]{6}$'),
    CONSTRAINT registration_applications_status CHECK (status IN ('DRAFT', 'SUBMITTED')),
    CONSTRAINT registration_applications_community_same_district FOREIGN KEY (community_id, district_id)
        REFERENCES communities (id, district_id) ON DELETE RESTRICT
);
CREATE INDEX registration_applications_status_idx ON registration_applications (status);
CREATE INDEX registration_applications_applicant_idx ON registration_applications (applicant_person_id);
CREATE TRIGGER registration_applications_set_updated_at BEFORE UPDATE ON registration_applications
    FOR EACH ROW EXECUTE FUNCTION sl_set_updated_at();
"""

PARCELS = r"""
CREATE SEQUENCE parcel_ref_seq AS bigint START 1;

CREATE TABLE parcels (
    id                          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    -- Human-readable prototype parcel reference. Distinct from the database id
    -- and from any future ledger identifier (PR1-M7). Immutable.
    parcel_ref                  text NOT NULL,
    district_id                 uuid NOT NULL REFERENCES districts (id) ON DELETE RESTRICT,
    community_id                uuid,
    geometry                    geometry(MultiPolygon, 4326) NOT NULL,
    -- Server-computed in GIS_MEASUREMENT_SRID by trigger. Client values are
    -- overwritten, never trusted. Units: square metres and metres, 2 dp.
    area_sqm                    numeric(14, 2) NOT NULL,
    perimeter_m                 numeric(12, 2) NOT NULL,
    measurement_srid            integer NOT NULL,
    measured_at                 timestamptz NOT NULL,
    status                      text NOT NULL DEFAULT 'PROVISIONAL',
    land_use                    text,
    -- Placeholder vocabulary. LEGAL VALIDATION REQUIRED.
    tenure_type                 text,
    source_survey_id            uuid,
    registration_application_id uuid REFERENCES registration_applications (id) ON DELETE RESTRICT,
    data_origin                 text NOT NULL,
    created_by_subject          text NOT NULL,
    created_at                  timestamptz NOT NULL DEFAULT now(),
    updated_at                  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT parcels_parcel_ref_key UNIQUE (parcel_ref),
    CONSTRAINT parcels_parcel_ref_format CHECK (parcel_ref ~ '^SL-[A-Z]{2,6}-[0-9]{6}$'),
    CONSTRAINT parcels_community_same_district FOREIGN KEY (community_id, district_id)
        REFERENCES communities (id, district_id) ON DELETE RESTRICT,
    CONSTRAINT parcels_geometry_valid CHECK (ST_IsValid(geometry)),
    CONSTRAINT parcels_geometry_not_empty CHECK (NOT ST_IsEmpty(geometry)),
    CONSTRAINT parcels_area_positive CHECK (area_sqm > 0),
    CONSTRAINT parcels_perimeter_positive CHECK (perimeter_m > 0),
    CONSTRAINT parcels_measurement_srid_is_utm CHECK (
        (measurement_srid BETWEEN 32601 AND 32660) OR (measurement_srid BETWEEN 32701 AND 32760)
    ),
    CONSTRAINT parcels_status CHECK (status IN ('PROVISIONAL', 'REGISTERED', 'SUPERSEDED', 'RETIRED')),
    CONSTRAINT parcels_land_use CHECK (
        land_use IS NULL OR land_use IN
        ('RESIDENTIAL', 'COMMERCIAL', 'AGRICULTURAL', 'MIXED', 'INSTITUTIONAL', 'OTHER')
    ),
    CONSTRAINT parcels_tenure_type CHECK (
        tenure_type IS NULL OR tenure_type IN ('FREEHOLD', 'LEASEHOLD', 'CUSTOMARY', 'STATE', 'UNDETERMINED')
    ),
    CONSTRAINT parcels_data_origin CHECK (data_origin IN ('SYNTHETIC_SEED', 'SYNTHETIC_TEST', 'PROTOTYPE_API'))
);
CREATE INDEX parcels_geometry_gix ON parcels USING gist (geometry);
CREATE INDEX parcels_district_idx ON parcels (district_id);
CREATE INDEX parcels_community_idx ON parcels (community_id);

COMMENT ON TABLE parcels IS
    'Prototype cadastral register. All PR1 parcels are synthetic and have no legal effect.';

-- 1) Validity, zone guard and authoritative measurement.
CREATE OR REPLACE FUNCTION sl_parcels_measure() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    band        record;
    centroid    geometry;
    projected   geometry;
BEGIN
    IF NOT ST_IsValid(NEW.geometry) THEN
        RAISE EXCEPTION 'parcel geometry is invalid: %', ST_IsValidReason(NEW.geometry)
            USING ERRCODE = 'check_violation', CONSTRAINT = 'parcels_geometry_valid';
    END IF;

    SELECT * INTO band FROM sl_utm_zone_lon_band(NEW.measurement_srid);
    IF band.min_lon IS NULL THEN
        RAISE EXCEPTION 'measurement SRID % is not a WGS 84 UTM zone', NEW.measurement_srid
            USING ERRCODE = 'check_violation', CONSTRAINT = 'parcels_measurement_srid_is_utm';
    END IF;

    centroid := ST_Centroid(NEW.geometry);
    IF ST_X(centroid) < band.min_lon OR ST_X(centroid) >= band.max_lon THEN
        RAISE EXCEPTION 'parcel centroid longitude % is outside the measurement zone [%, %)',
            ST_X(centroid), band.min_lon, band.max_lon
            USING ERRCODE = 'check_violation', CONSTRAINT = 'parcels_within_measurement_zone';
    END IF;

    projected := ST_Transform(NEW.geometry, NEW.measurement_srid);
    NEW.area_sqm := round(ST_Area(projected)::numeric, 2);
    NEW.perimeter_m := round(ST_Perimeter(projected)::numeric, 2);
    NEW.measured_at := now();
    RETURN NEW;
END
$$;
CREATE TRIGGER parcels_10_measure
    BEFORE INSERT OR UPDATE OF geometry, measurement_srid ON parcels
    FOR EACH ROW EXECUTE FUNCTION sl_parcels_measure();

-- 2) Identity immutability and lifecycle.
CREATE OR REPLACE FUNCTION sl_parcels_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.id IS DISTINCT FROM OLD.id OR NEW.parcel_ref IS DISTINCT FROM OLD.parcel_ref THEN
        RAISE EXCEPTION 'parcel identity is immutable (%)', OLD.parcel_ref
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF OLD.status IN ('SUPERSEDED', 'RETIRED') THEN
        RAISE EXCEPTION 'parcel % is % and can no longer change', OLD.parcel_ref, OLD.status
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF OLD.status = 'REGISTERED' AND (
        NOT ST_OrderingEquals(NEW.geometry, OLD.geometry)
        OR NEW.district_id IS DISTINCT FROM OLD.district_id
        OR NEW.measurement_srid IS DISTINCT FROM OLD.measurement_srid
    ) THEN
        RAISE EXCEPTION 'registered parcel % cannot be re-shaped in place; supersede it', OLD.parcel_ref
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF OLD.status = 'REGISTERED' AND NEW.status = 'PROVISIONAL' THEN
        RAISE EXCEPTION 'parcel % cannot return from REGISTERED to PROVISIONAL', OLD.parcel_ref
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    NEW.created_at := OLD.created_at;
    NEW.created_by_subject := OLD.created_by_subject;
    NEW.data_origin := OLD.data_origin;
    NEW.updated_at := now();
    RETURN NEW;
END
$$;
CREATE TRIGGER parcels_05_guard BEFORE UPDATE ON parcels
    FOR EACH ROW EXECUTE FUNCTION sl_parcels_guard();
CREATE TRIGGER parcels_no_delete BEFORE DELETE ON parcels
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();

-- 3) No two active parcels may share interior. Boundary contact is allowed.
-- The advisory lock serialises concurrent writers so two transactions cannot
-- each insert one half of an overlapping pair without seeing the other.
CREATE OR REPLACE FUNCTION sl_parcels_no_interior_overlap() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    conflicting text;
BEGIN
    IF NEW.status NOT IN ('PROVISIONAL', 'REGISTERED') THEN
        RETURN NEW;
    END IF;
    PERFORM pg_advisory_xact_lock(hashtext('sl_dlrbvp.parcels.spatial'));
    SELECT p.parcel_ref INTO conflicting
      FROM parcels p
     WHERE p.id <> NEW.id
       AND p.status IN ('PROVISIONAL', 'REGISTERED')
       AND p.geometry && NEW.geometry
       AND ST_Relate(p.geometry, NEW.geometry, 'T********')
     LIMIT 1;
    IF conflicting IS NOT NULL THEN
        RAISE EXCEPTION 'parcel % interior intersects active parcel %', NEW.parcel_ref, conflicting
            USING ERRCODE = 'exclusion_violation', CONSTRAINT = 'parcels_no_interior_overlap';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER parcels_20_no_interior_overlap
    BEFORE INSERT OR UPDATE OF geometry, status ON parcels
    FOR EACH ROW EXECUTE FUNCTION sl_parcels_no_interior_overlap();

-- 4) Append-only geometry history: every shape a parcel has ever had.
CREATE TABLE parcel_geometry_versions (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    parcel_id           uuid NOT NULL REFERENCES parcels (id) ON DELETE RESTRICT,
    version_no          integer NOT NULL,
    geometry            geometry(MultiPolygon, 4326) NOT NULL,
    area_sqm            numeric(14, 2) NOT NULL,
    perimeter_m         numeric(12, 2) NOT NULL,
    measurement_srid    integer NOT NULL,
    source_survey_id    uuid,
    recorded_at         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT parcel_geometry_versions_parcel_version_key UNIQUE (parcel_id, version_no),
    CONSTRAINT parcel_geometry_versions_version_positive CHECK (version_no >= 1)
);
CREATE TRIGGER parcel_geometry_versions_append_only
    BEFORE UPDATE OR DELETE ON parcel_geometry_versions
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();

CREATE OR REPLACE FUNCTION sl_parcels_record_geometry_version() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'UPDATE' AND ST_OrderingEquals(NEW.geometry, OLD.geometry)
       AND NEW.measurement_srid = OLD.measurement_srid THEN
        RETURN NEW;
    END IF;
    INSERT INTO parcel_geometry_versions
        (parcel_id, version_no, geometry, area_sqm, perimeter_m, measurement_srid, source_survey_id)
    SELECT NEW.id,
           COALESCE(max(v.version_no), 0) + 1,
           NEW.geometry, NEW.area_sqm, NEW.perimeter_m, NEW.measurement_srid, NEW.source_survey_id
      FROM parcel_geometry_versions v
     WHERE v.parcel_id = NEW.id;
    RETURN NEW;
END
$$;
CREATE TRIGGER parcels_90_record_geometry_version
    AFTER INSERT OR UPDATE OF geometry, measurement_srid ON parcels
    FOR EACH ROW EXECUTE FUNCTION sl_parcels_record_geometry_version();
"""

SURVEYS = r"""
CREATE TABLE surveys (
    id                              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    registration_application_id     uuid REFERENCES registration_applications (id) ON DELETE RESTRICT,
    parcel_id                       uuid REFERENCES parcels (id) ON DELETE RESTRICT,
    survey_purpose                  text NOT NULL,
    -- Keycloak subjects until the local users table arrives; never usernames.
    assigned_surveyor_subject       text NOT NULL,
    assigned_by_subject             text NOT NULL,
    status                          text NOT NULL DEFAULT 'ASSIGNED',
    capture_method                  text NOT NULL,
    -- Survey versions: a re-survey is a new row that supersedes the old one.
    version                         integer NOT NULL DEFAULT 1,
    supersedes_survey_id            uuid REFERENCES surveys (id) ON DELETE RESTRICT,
    client_survey_uuid              uuid,
    device_id                       text,
    notes                           text,
    horizontal_accuracy_target_m    numeric(6, 2),
    -- Built from survey_points in sequence order. A DRAFT: never the register.
    draft_geometry                  geometry(Polygon, 4326),
    started_at                      timestamptz,
    completed_at                    timestamptz,
    submitted_at                    timestamptz,
    created_at                      timestamptz NOT NULL DEFAULT now(),
    updated_at                      timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT surveys_client_survey_uuid_key UNIQUE (client_survey_uuid),
    CONSTRAINT surveys_has_subject CHECK (num_nonnulls(registration_application_id, parcel_id) >= 1),
    CONSTRAINT surveys_purpose CHECK (survey_purpose IN ('NEW_REGISTRATION', 'RESURVEY', 'VERIFICATION')),
    CONSTRAINT surveys_status CHECK (
        status IN ('ASSIGNED', 'IN_PROGRESS', 'COMPLETED', 'SUBMITTED', 'ACCEPTED', 'REJECTED', 'SUPERSEDED')
    ),
    CONSTRAINT surveys_capture_method CHECK (
        capture_method IN ('GNSS_HANDHELD', 'GNSS_RTK', 'TOTAL_STATION', 'DIGITISED', 'SYNTHETIC')
    ),
    CONSTRAINT surveys_subjects_not_blank CHECK (
        length(btrim(assigned_surveyor_subject)) > 0 AND length(btrim(assigned_by_subject)) > 0
    ),
    CONSTRAINT surveys_version_positive CHECK (version >= 1),
    CONSTRAINT surveys_version_lineage CHECK ((supersedes_survey_id IS NULL) = (version = 1)),
    CONSTRAINT surveys_not_own_predecessor CHECK (supersedes_survey_id IS NULL OR supersedes_survey_id <> id),
    CONSTRAINT surveys_notes_length CHECK (notes IS NULL OR length(notes) <= 2000),
    CONSTRAINT surveys_accuracy_target_positive CHECK (
        horizontal_accuracy_target_m IS NULL OR horizontal_accuracy_target_m > 0
    ),
    CONSTRAINT surveys_completed_after_started CHECK (
        completed_at IS NULL OR (started_at IS NOT NULL AND completed_at >= started_at)
    ),
    CONSTRAINT surveys_submitted_after_completed CHECK (
        submitted_at IS NULL OR (completed_at IS NOT NULL AND submitted_at >= completed_at)
    ),
    CONSTRAINT surveys_submitted_status_has_timestamp CHECK (
        status NOT IN ('SUBMITTED', 'ACCEPTED', 'REJECTED') OR submitted_at IS NOT NULL
    )
);
CREATE INDEX surveys_surveyor_status_idx ON surveys (assigned_surveyor_subject, status);
CREATE INDEX surveys_status_idx ON surveys (status);
CREATE INDEX surveys_application_idx ON surveys (registration_application_id);
CREATE INDEX surveys_parcel_idx ON surveys (parcel_id);
CREATE INDEX surveys_draft_geometry_gix ON surveys USING gist (draft_geometry);
CREATE TRIGGER surveys_set_updated_at BEFORE UPDATE ON surveys
    FOR EACH ROW EXECUTE FUNCTION sl_set_updated_at();
CREATE TRIGGER surveys_no_delete BEFORE DELETE ON surveys
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();

ALTER TABLE parcels
    ADD CONSTRAINT parcels_source_survey_fkey FOREIGN KEY (source_survey_id)
        REFERENCES surveys (id) ON DELETE RESTRICT;

CREATE TABLE survey_points (
    id                      uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    survey_id               uuid NOT NULL REFERENCES surveys (id) ON DELETE RESTRICT,
    sequence                integer NOT NULL,
    latitude                double precision NOT NULL,
    longitude               double precision NOT NULL,
    -- Derived, so the typed point can never disagree with lat/lon.
    point                   geometry(Point, 4326)
                            GENERATED ALWAYS AS (ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)) STORED,
    altitude_m              numeric(8, 2),
    horizontal_accuracy_m   numeric(7, 2),
    vertical_accuracy_m     numeric(7, 2),
    captured_at             timestamptz NOT NULL,
    source                  text,
    created_at              timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT survey_points_survey_sequence_key UNIQUE (survey_id, sequence),
    CONSTRAINT survey_points_sequence_positive CHECK (sequence >= 1),
    CONSTRAINT survey_points_latitude_range CHECK (latitude BETWEEN -90 AND 90),
    CONSTRAINT survey_points_longitude_range CHECK (longitude BETWEEN -180 AND 180),
    CONSTRAINT survey_points_horizontal_accuracy_non_negative CHECK (
        horizontal_accuracy_m IS NULL OR horizontal_accuracy_m >= 0
    ),
    CONSTRAINT survey_points_vertical_accuracy_non_negative CHECK (
        vertical_accuracy_m IS NULL OR vertical_accuracy_m >= 0
    ),
    CONSTRAINT survey_points_source_length CHECK (source IS NULL OR length(source) <= 200)
);
CREATE INDEX survey_points_point_gix ON survey_points USING gist (point);

-- Captured points are evidence. Once a survey leaves the field states they are
-- frozen; corrections require a new survey version.
CREATE OR REPLACE FUNCTION sl_survey_points_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    survey_status text;
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'survey points are never deleted'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF TG_OP = 'UPDATE' THEN
        RAISE EXCEPTION 'survey points are immutable once captured'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    SELECT s.status INTO survey_status FROM surveys s WHERE s.id = NEW.survey_id;
    IF survey_status NOT IN ('ASSIGNED', 'IN_PROGRESS') THEN
        RAISE EXCEPTION 'survey is % and no longer accepts points', survey_status
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER survey_points_guard BEFORE INSERT OR UPDATE OR DELETE ON survey_points
    FOR EACH ROW EXECUTE FUNCTION sl_survey_points_guard();

-- Draft polygon from the captured ring, in sequence order, closed explicitly.
-- NULL with fewer than three points. The result may be INVALID (for example a
-- self-intersecting walk): it records what was captured, and validation
-- reports on it.
CREATE OR REPLACE FUNCTION sl_survey_draft_polygon(p_survey_id uuid) RETURNS geometry
LANGUAGE sql STABLE AS $$
    WITH ordered AS (
        SELECT array_agg(sp.point ORDER BY sp.sequence) AS pts
          FROM survey_points sp
         WHERE sp.survey_id = p_survey_id
    )
    SELECT CASE
        WHEN cardinality(pts) < 3 THEN NULL
        ELSE ST_SetSRID(ST_MakePolygon(ST_MakeLine(array_append(pts, pts[1]))), 4326)
    END
      FROM ordered
$$;
"""

OWNERSHIP = r"""
-- Ownership is a set of interests, never parcels.owner_id: that would make
-- joint ownership, institutional ownership and history impossible.
-- Interest vocabulary is a placeholder. LEGAL VALIDATION REQUIRED.
CREATE TABLE ownership_interests (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    parcel_id           uuid NOT NULL REFERENCES parcels (id) ON DELETE RESTRICT,
    person_id           uuid REFERENCES persons (id) ON DELETE RESTRICT,
    institution_id      uuid REFERENCES institutions (id) ON DELETE RESTRICT,
    interest_type       text NOT NULL,
    share_numerator     integer NOT NULL DEFAULT 1,
    share_denominator   integer NOT NULL DEFAULT 1,
    start_date          date NOT NULL,
    end_date            date,
    is_current          boolean NOT NULL DEFAULT true,
    source_event        text NOT NULL,
    created_by_subject  text NOT NULL,
    created_at          timestamptz NOT NULL DEFAULT now(),
    closed_at           timestamptz,
    closed_by_subject   text,
    CONSTRAINT ownership_interests_closed_by_matches CHECK ((closed_by_subject IS NULL) = is_current),
    CONSTRAINT ownership_interests_exactly_one_party CHECK (num_nonnulls(person_id, institution_id) = 1),
    CONSTRAINT ownership_interests_type CHECK (
        interest_type IN
        ('FREEHOLD_SOLE', 'FREEHOLD_JOINT', 'FREEHOLD_IN_COMMON', 'LEASEHOLD', 'CUSTOMARY', 'STATE')
    ),
    CONSTRAINT ownership_interests_share_bounds CHECK (
        share_numerator > 0 AND share_denominator > 0 AND share_numerator <= share_denominator
    ),
    CONSTRAINT ownership_interests_sole_is_whole CHECK (
        interest_type <> 'FREEHOLD_SOLE' OR share_numerator = share_denominator
    ),
    CONSTRAINT ownership_interests_dates CHECK (end_date IS NULL OR end_date >= start_date),
    CONSTRAINT ownership_interests_current_is_open CHECK ((end_date IS NULL) = is_current),
    CONSTRAINT ownership_interests_closed_at_matches CHECK ((closed_at IS NULL) = is_current),
    CONSTRAINT ownership_interests_source_event CHECK (
        source_event IN ('INITIAL_REGISTRATION', 'TRANSFER', 'CORRECTION', 'SEED')
    )
);
CREATE UNIQUE INDEX ownership_interests_one_current_sole_owner
    ON ownership_interests (parcel_id) WHERE is_current AND interest_type = 'FREEHOLD_SOLE';
CREATE UNIQUE INDEX ownership_interests_person_once_per_parcel
    ON ownership_interests (parcel_id, person_id) WHERE is_current AND person_id IS NOT NULL;
CREATE UNIQUE INDEX ownership_interests_institution_once_per_parcel
    ON ownership_interests (parcel_id, institution_id) WHERE is_current AND institution_id IS NOT NULL;
CREATE INDEX ownership_interests_parcel_current_idx ON ownership_interests (parcel_id) WHERE is_current;
CREATE INDEX ownership_interests_person_idx ON ownership_interests (person_id);

-- The only permitted change is closing a current interest.
CREATE OR REPLACE FUNCTION sl_ownership_interests_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'ownership interests are never deleted'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NOT OLD.is_current OR NEW.is_current
       OR (NEW.id, NEW.parcel_id, NEW.person_id, NEW.institution_id, NEW.interest_type,
           NEW.share_numerator, NEW.share_denominator, NEW.start_date, NEW.source_event,
           NEW.created_by_subject, NEW.created_at)
          IS DISTINCT FROM
          (OLD.id, OLD.parcel_id, OLD.person_id, OLD.institution_id, OLD.interest_type,
           OLD.share_numerator, OLD.share_denominator, OLD.start_date, OLD.source_event,
           OLD.created_by_subject, OLD.created_at)
    THEN
        RAISE EXCEPTION 'an ownership interest may only be closed, never edited or reopened'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    NEW.closed_at := COALESCE(NEW.closed_at, now());
    RETURN NEW;
END
$$;
CREATE TRIGGER ownership_interests_guard BEFORE UPDATE OR DELETE ON ownership_interests
    FOR EACH ROW EXECUTE FUNCTION sl_ownership_interests_guard();

-- Current freehold shares on one parcel may not exceed the whole. Deferred to
-- commit so a transfer can close and open interests in one transaction.
CREATE OR REPLACE FUNCTION sl_ownership_interests_share_limit() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    total numeric;
BEGIN
    SELECT COALESCE(sum(share_numerator::numeric / share_denominator), 0) INTO total
      FROM ownership_interests
     WHERE parcel_id = NEW.parcel_id AND is_current AND interest_type LIKE 'FREEHOLD%';
    IF total > 1 THEN
        RAISE EXCEPTION 'current freehold shares on parcel % total % (> 1)', NEW.parcel_id, total
            USING ERRCODE = 'check_violation', CONSTRAINT = 'ownership_interests_share_total';
    END IF;
    RETURN NULL;
END
$$;
CREATE CONSTRAINT TRIGGER ownership_interests_share_total
    AFTER INSERT OR UPDATE ON ownership_interests
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION sl_ownership_interests_share_limit();

CREATE TABLE ownership_history (
    id                      uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    parcel_id               uuid NOT NULL REFERENCES parcels (id) ON DELETE RESTRICT,
    ownership_interest_id   uuid NOT NULL REFERENCES ownership_interests (id) ON DELETE RESTRICT,
    event_type              text NOT NULL,
    effective_on            date NOT NULL,
    recorded_by_subject     text NOT NULL,
    -- clock_timestamp(), not now(): several events in one transaction (a
    -- transfer closes and opens) must still have a strict recorded order.
    recorded_at             timestamptz NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT ownership_history_event_type CHECK (event_type IN ('INTEREST_OPENED', 'INTEREST_CLOSED'))
);
CREATE INDEX ownership_history_parcel_idx ON ownership_history (parcel_id, recorded_at);
CREATE TRIGGER ownership_history_append_only BEFORE UPDATE OR DELETE ON ownership_history
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();

-- History is written by the database itself, so it cannot be forgotten.
CREATE OR REPLACE FUNCTION sl_ownership_interests_record_history() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO ownership_history
            (parcel_id, ownership_interest_id, event_type, effective_on, recorded_by_subject)
        VALUES (NEW.parcel_id, NEW.id, 'INTEREST_OPENED', NEW.start_date, NEW.created_by_subject);
    ELSIF OLD.is_current AND NOT NEW.is_current THEN
        INSERT INTO ownership_history
            (parcel_id, ownership_interest_id, event_type, effective_on, recorded_by_subject)
        VALUES (NEW.parcel_id, NEW.id, 'INTEREST_CLOSED', NEW.end_date, NEW.closed_by_subject);
    END IF;
    RETURN NULL;
END
$$;
CREATE TRIGGER ownership_interests_record_history
    AFTER INSERT OR UPDATE ON ownership_interests
    FOR EACH ROW EXECUTE FUNCTION sl_ownership_interests_record_history();
"""

#: Every table this revision owns, in dependency order (children last).
TABLES = (
    "districts",
    "administrative_areas",
    "communities",
    "persons",
    "institutions",
    "registration_applications",
    "parcels",
    "parcel_geometry_versions",
    "surveys",
    "survey_points",
    "ownership_interests",
    "ownership_history",
)

FUNCTIONS = (
    "sl_ownership_interests_record_history()",
    "sl_ownership_interests_share_limit()",
    "sl_ownership_interests_guard()",
    "sl_survey_draft_polygon(uuid)",
    "sl_survey_points_guard()",
    "sl_parcels_record_geometry_version()",
    "sl_parcels_no_interior_overlap()",
    "sl_parcels_guard()",
    "sl_parcels_measure()",
    "sl_utm_zone_lon_band(integer)",
    "sl_forbid_mutation()",
    "sl_set_updated_at()",
)


def _run_script(sql: str) -> None:
    """Execute a multi-statement SQL block.

    SQLAlchemy's asyncpg adapter prepares every statement, and a prepared
    statement may contain only one command. Online, the block therefore goes to
    asyncpg's simple-query protocol on the SAME connection, inside Alembic's
    transaction. Offline (`--sql`), it is emitted verbatim.
    """
    if context.is_offline_mode():
        op.execute(sql)
        return
    driver = op.get_bind().connection.driver_connection
    await_only(driver.execute(sql))


def upgrade() -> None:
    for block in (
        EXTENSIONS,
        SHARED_FUNCTIONS,
        GEOGRAPHY,
        PARTIES,
        APPLICATIONS,
        PARCELS,
        SURVEYS,
        OWNERSHIP,
    ):
        _run_script(block)


def downgrade() -> None:
    """Remove the M3 schema — only from a database that holds no records.

    Dropping the base schema destroys data, so this refuses unless every M3
    table is empty, or ALEMBIC_ALLOW_DESTRUCTIVE_DOWNGRADE=1 is set for a
    disposable development database. Extensions are never dropped: PostGIS is
    platform infrastructure (initdb), not owned by this revision.
    """
    bind = op.get_bind()
    if os.environ.get("ALEMBIC_ALLOW_DESTRUCTIVE_DOWNGRADE") != "1":
        populated = [
            table
            for table in TABLES
            # Table names come from the fixed tuple above, never from input.
            if bind.execute(sa.text(f"SELECT EXISTS (SELECT 1 FROM {table})")).scalar()  # noqa: S608
        ]
        if populated:
            raise RuntimeError(
                "Refusing to downgrade 0001_m3_core_schema: tables contain data "
                f"({', '.join(populated)}). Set ALEMBIC_ALLOW_DESTRUCTIVE_DOWNGRADE=1 "
                "only for a disposable development database."
            )

    for table in reversed(TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
    op.execute("DROP SEQUENCE IF EXISTS parcel_ref_seq")
    for function in FUNCTIONS:
        op.execute(f"DROP FUNCTION IF EXISTS {function}")
