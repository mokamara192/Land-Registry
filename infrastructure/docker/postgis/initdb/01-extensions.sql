-- =============================================================================
--  SL-DLRBVP — PostGIS initialisation
--  Runs once, on first container start, against the database named by
--  POSTGRES_DB. The schema itself is created by Alembic in PR1-M3.
-- =============================================================================

-- Spatial support. PostGIS is mandatory for this platform (ADR-0002):
-- parcel geometry is stored as typed geometry, never as text coordinates.
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS postgis_topology;

-- gen_random_uuid() for uuid primary keys.
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Trigram search, used later for certificate and parcel lookup.
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- -----------------------------------------------------------------------------
-- Verify the coordinate reference systems this prototype depends on.
--   EPSG:4326  WGS 84                  — canonical storage CRS (ADR-0002)
--   EPSG:32628 WGS 84 / UTM zone 28N   — PR1 measurement CRS, correct for the
--                                        Western Area (approx. 13.2 W)
--   EPSG:32629 WGS 84 / UTM zone 29N   — eastern Sierra Leone. Present for the
--                                        future zone-aware strategy (ADR-0009);
--                                        NOT used for PR1 measurement.
-- -----------------------------------------------------------------------------
DO $$
DECLARE
    missing_srids text;
BEGIN
    SELECT string_agg(required.srid::text, ', ')
      INTO missing_srids
      FROM (VALUES (4326), (32628), (32629)) AS required(srid)
     WHERE NOT EXISTS (
               SELECT 1 FROM spatial_ref_sys s WHERE s.srid = required.srid
           );

    IF missing_srids IS NOT NULL THEN
        RAISE EXCEPTION 'Required SRIDs missing from spatial_ref_sys: %', missing_srids;
    END IF;

    RAISE NOTICE 'SL-DLRBVP: PostGIS ready. SRIDs 4326, 32628, 32629 available.';
    RAISE NOTICE 'SL-DLRBVP: PR1 measurement CRS is EPSG:32628 (UTM 28N). See ADR-0002/ADR-0009.';
END
$$;

-- -----------------------------------------------------------------------------
-- Prototype marker. The seed loader (PR1-M10) refuses to run against a
-- database that is not explicitly flagged as a prototype, which is the guard
-- against ever loading real personal data into this system.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS prototype_marker (
    id              integer PRIMARY KEY DEFAULT 1,
    is_prototype    boolean     NOT NULL DEFAULT true,
    environment     text        NOT NULL DEFAULT 'prototype',
    notice          text        NOT NULL,
    initialised_at  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT prototype_marker_single_row CHECK (id = 1),
    CONSTRAINT prototype_marker_must_be_prototype CHECK (is_prototype)
);

INSERT INTO prototype_marker (id, is_prototype, environment, notice)
VALUES (
    1,
    true,
    'prototype',
    'SL-DLRBVP PROTOTYPE DATABASE. Synthetic data only. This database does not '
    'legally register land and must never contain real personal data.'
)
ON CONFLICT (id) DO NOTHING;
