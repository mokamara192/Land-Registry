GRANT USAGE ON SCHEMA field,evidence,workflow,registry,gis,iam,foundation,ops,public TO dlrbvp_field;
SET ROLE dlrbvp_guard;
GRANT EXECUTE ON FUNCTION foundation.current_principal() TO dlrbvp_field;
SET ROLE dlrbvp_identity;
GRANT EXECUTE ON FUNCTION iam.identity_require_assurance(),iam.identity_policy_valid(uuid),iam.identity_principal_can(uuid,text,text,uuid) TO dlrbvp_field;
SET ROLE dlrbvp_owner;
GRANT EXECUTE ON FUNCTION foundation.collection_definition(text),foundation.seal_collection(text,uuid) TO dlrbvp_field;
DO $$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['field.mobile_profiles','field.mobile_challenges','field.mobile_keys','field.mobile_uploads','field.mobile_chunks','field.mobile_receipts',
 'field.devices','field.surveys','field.survey_versions','field.survey_points','field.survey_documents','field.offline_grants',
 'field.sync_operations','field.sync_conflicts','field.sync_cursors','field.sync_changes',
 'evidence.documents','evidence.document_versions','evidence.document_checks','evidence.upload_sessions','evidence.manifests','evidence.manifest_items','evidence.signatures',
 'workflow.cases','workflow.applications','workflow.registration_cases','workflow.registration_reviews','workflow.application_versions','workflow.decisions','workflow.external_checks','workflow.policy_versions',
 'iam.users','registry.parcels','foundation.collection_seals','gis.proposed_geometries'] LOOP
  EXECUTE format('GRANT SELECT ON %s TO dlrbvp_field',t);
  EXECUTE format('CREATE POLICY field_internal_read ON %s FOR SELECT TO dlrbvp_field USING(true)',t);
 END LOOP;
 FOREACH t IN ARRAY ARRAY['field.mobile_challenges','field.mobile_keys','field.mobile_uploads','field.mobile_chunks','field.mobile_receipts',
 'field.devices','field.survey_versions','field.survey_points','field.survey_documents','field.offline_grants',
 'field.sync_operations','field.sync_conflicts','field.sync_cursors','field.sync_changes',
 'evidence.documents','evidence.document_versions','evidence.document_checks','evidence.upload_sessions','evidence.manifests','evidence.manifest_items','evidence.signatures','gis.proposed_geometries'] LOOP
  EXECUTE format('GRANT INSERT ON %s TO dlrbvp_field',t);
  EXECUTE format('CREATE POLICY field_internal_insert ON %s FOR INSERT TO dlrbvp_field WITH CHECK(true)',t);
 END LOOP;
 FOREACH t IN ARRAY ARRAY['field.surveys','evidence.documents','evidence.upload_sessions','iam.users','registry.parcels','workflow.cases'] LOOP
  EXECUTE format('CREATE POLICY field_internal_update ON %s FOR UPDATE TO dlrbvp_field USING(true) WITH CHECK(true)',t);
 END LOOP;
END $$;
GRANT UPDATE(state,submitted_version_id,sync_sequence,updated_at) ON field.surveys TO dlrbvp_field;
GRANT UPDATE(current_version_id) ON evidence.documents TO dlrbvp_field;
GRANT UPDATE(state,completed_length,final_version_id,updated_at) ON evidence.upload_sessions TO dlrbvp_field;
-- Column privileges for shared coordination locks, without an exposed root mutation function.
GRANT UPDATE(authorization_version) ON iam.users TO dlrbvp_field;
GRANT UPDATE(lock_version) ON registry.parcels,workflow.cases TO dlrbvp_field;
GRANT INSERT ON foundation.collection_seals TO dlrbvp_field;
CREATE POLICY field_seal_insert ON foundation.collection_seals FOR INSERT TO dlrbvp_field
 WITH CHECK(collection_code IN ('survey_points','survey_documents','manifest_items'));
GRANT CREATE ON SCHEMA field TO dlrbvp_field;
GRANT SELECT,INSERT ON ops.audit_entries TO dlrbvp_field;
CREATE POLICY field_audit ON ops.audit_entries TO dlrbvp_field USING(stream_ref='field') WITH CHECK(stream_ref='field');
SET ROLE dlrbvp_field;
