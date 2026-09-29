GRANT USAGE ON SCHEMA workflow TO dlrbvp_gis;
GRANT SELECT ON workflow.registration_cases TO dlrbvp_gis;
CREATE POLICY gis_registration_link ON workflow.registration_cases FOR SELECT TO dlrbvp_gis USING(true);
GRANT CREATE ON SCHEMA gis TO dlrbvp_gis;
SET ROLE dlrbvp_gis;
CREATE OR REPLACE FUNCTION gis.parcel_require_unlinked(target uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$ BEGIN
 IF EXISTS(SELECT 1 FROM workflow.registration_cases WHERE parcel_id=target)
 OR EXISTS(SELECT 1 FROM registry.land_rights WHERE parcel_id=target)
 OR EXISTS(SELECT 1 FROM registry.restrictions WHERE parcel_id=target)
 OR EXISTS(SELECT 1 FROM registry.certificates WHERE parcel_id=target)
 OR EXISTS(SELECT 1 FROM registry.certificate_rights WHERE parcel_id=target)
 OR EXISTS(SELECT 1 FROM gis.boundary_versions WHERE parcel_id=target)
 OR EXISTS(SELECT 1 FROM registry.parcel_lineage WHERE predecessor_parcel_id=target OR successor_parcel_id=target)
 OR EXISTS(SELECT 1 FROM field.surveys WHERE parcel_id=target)
 OR EXISTS(SELECT 1 FROM workflow.disputes WHERE parcel_id=target)
 OR EXISTS(SELECT 1 FROM proof.streams WHERE parcel_id=target)
 OR EXISTS(SELECT 1 FROM iam.grant_versions WHERE parcel_id=target) THEN
  RAISE EXCEPTION 'Linked parcel requires its domain workflow' USING ERRCODE='40001';
 END IF;
END $$;

SET ROLE dlrbvp_owner;
REVOKE CREATE ON SCHEMA gis FROM dlrbvp_gis;
