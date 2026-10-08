CREATE SCHEMA citizen AUTHORIZATION dlrbvp_owner;
GRANT USAGE ON SCHEMA citizen TO dlrbvp_api;
GRANT USAGE ON SCHEMA workflow,registry,iam,ref,foundation TO dlrbvp_citizen;
SET ROLE dlrbvp_guard;
GRANT EXECUTE ON FUNCTION foundation.current_principal() TO dlrbvp_citizen;
SET ROLE dlrbvp_registration;
GRANT EXECUTE ON FUNCTION workflow.registration_summary(uuid) TO dlrbvp_citizen;
SET ROLE dlrbvp_owner;
DO $$ DECLARE t text; BEGIN
  FOREACH t IN ARRAY ARRAY['iam.users','workflow.cases','workflow.applications','workflow.registration_cases',
   'workflow.case_events','workflow.decisions','registry.parcels','registry.land_rights','registry.right_versions',
   'registry.ownership_interests','registry.certificates','registry.certificate_rights',
   'registry.certificate_lifecycle_events','ref.tenure_types'] LOOP
    EXECUTE format('GRANT SELECT ON %s TO dlrbvp_citizen',t);
    EXECUTE format('CREATE POLICY citizen_internal_read ON %s FOR SELECT TO dlrbvp_citizen USING(true)',t);
  END LOOP;
END $$;
-- Append-only verification observation; the citizen role may never update or delete it.
GRANT INSERT ON registry.verification_records TO dlrbvp_citizen;
CREATE POLICY citizen_verification_insert ON registry.verification_records
 FOR INSERT TO dlrbvp_citizen WITH CHECK(true);
GRANT CREATE ON SCHEMA citizen TO dlrbvp_citizen;
SET ROLE dlrbvp_citizen;
