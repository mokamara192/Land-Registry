GRANT USAGE ON SCHEMA workflow,registry,gis,field,evidence,iam,party,ref,ops,foundation,public TO dlrbvp_registration;
SET ROLE dlrbvp_guard;
GRANT EXECUTE ON FUNCTION foundation.current_principal() TO dlrbvp_registration;
SET ROLE dlrbvp_identity;
GRANT EXECUTE ON FUNCTION iam.identity_require_assurance(),iam.identity_policy_valid(uuid),iam.identity_principal_can(uuid,text,text,uuid) TO dlrbvp_registration;
SET ROLE dlrbvp_owner;
GRANT EXECUTE ON FUNCTION foundation.collection_definition(text),foundation.seal_collection(text,uuid) TO dlrbvp_registration;
DO $$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['workflow.registration_profiles','workflow.registration_cases',
 'workflow.registration_submissions','workflow.registration_reviews','workflow.registration_objection_resolutions',
 'workflow.registration_commands','workflow.cases','workflow.applications','workflow.application_versions',
 'workflow.tasks','workflow.case_events','workflow.decisions','workflow.public_notices','workflow.objections',
 'workflow.external_checks','workflow.policy_versions','iam.users','party.parties','party.persons','party.organizations',
 'party.party_versions','ref.tenure_types','ref.administrative_units','foundation.collection_seals',
 'registry.parcels','registry.land_rights','registry.right_versions','registry.ownership_interests','registry.right_effect_events',
 'registry.restrictions','registry.restriction_versions','workflow.disputes','registry.certificates','registry.parcel_lineage','proof.streams',
 'gis.parcel_draft_versions','gis.boundary_versions','gis.proposed_geometries','gis.crs_definitions','gis.transformations',
 'field.surveys','field.survey_versions','field.survey_points','field.survey_documents','field.devices',
 'evidence.manifests','evidence.manifest_items','evidence.document_versions','evidence.document_checks','evidence.signatures'] LOOP
  EXECUTE format('GRANT SELECT ON %s TO dlrbvp_registration',t);
  EXECUTE format('CREATE POLICY registration_internal_read ON %s FOR SELECT TO dlrbvp_registration USING(true)',t);
 END LOOP;
 FOREACH t IN ARRAY ARRAY['workflow.registration_cases','workflow.registration_submissions','workflow.registration_reviews',
 'workflow.registration_objection_resolutions','workflow.registration_commands','workflow.cases','workflow.applications',
 'workflow.application_versions','workflow.tasks','workflow.case_events','workflow.decisions','workflow.public_notices',
 'workflow.objections','field.surveys','gis.boundary_versions','registry.land_rights','registry.right_versions',
 'registry.ownership_interests','registry.right_effect_events'] LOOP
  EXECUTE format('GRANT INSERT ON %s TO dlrbvp_registration',t);
  EXECUTE format('CREATE POLICY registration_internal_insert ON %s FOR INSERT TO dlrbvp_registration WITH CHECK(true)',t);
 END LOOP;
 FOREACH t IN ARRAY ARRAY['workflow.registration_cases','workflow.cases','workflow.applications','workflow.tasks',
 'field.surveys','registry.parcels','registry.land_rights','iam.users'] LOOP
  EXECUTE format('CREATE POLICY registration_internal_update ON %s FOR UPDATE TO dlrbvp_registration USING(true) WITH CHECK(true)',t);
 END LOOP;
END $$;
GRANT UPDATE(reviewer_id,survey_id,survey_review_id,document_review_id,approval_id,approved_submission_id,notice_id,suspended_state,active) ON workflow.registration_cases TO dlrbvp_registration;
GRANT UPDATE(state_code,lock_version,updated_at) ON workflow.cases TO dlrbvp_registration;
GRANT UPDATE(current_version_id) ON workflow.applications TO dlrbvp_registration;
GRANT UPDATE(state,updated_at) ON workflow.tasks TO dlrbvp_registration;
GRANT UPDATE(state,accepted_version_id,updated_at) ON field.surveys TO dlrbvp_registration;
GRANT UPDATE(record_state,official_number,current_boundary_id,registered_decision_id,lock_version,updated_at) ON registry.parcels TO dlrbvp_registration;
GRANT UPDATE(record_head_id,operative_version_id) ON registry.land_rights TO dlrbvp_registration;
GRANT UPDATE(authorization_version) ON iam.users TO dlrbvp_registration;
GRANT INSERT ON foundation.collection_seals TO dlrbvp_registration;
CREATE POLICY registration_seal_insert ON foundation.collection_seals FOR INSERT TO dlrbvp_registration WITH CHECK(collection_code='right_holders');
GRANT SELECT,INSERT ON ops.audit_entries TO dlrbvp_registration;
CREATE POLICY registration_audit_read ON ops.audit_entries FOR SELECT TO dlrbvp_registration USING(stream_ref='registration');
CREATE POLICY registration_audit_insert ON ops.audit_entries FOR INSERT TO dlrbvp_registration WITH CHECK(stream_ref='registration');
GRANT SELECT,INSERT ON ops.domain_events TO dlrbvp_registration;
CREATE POLICY registration_event_read ON ops.domain_events FOR SELECT TO dlrbvp_registration USING(event_name IN ('RegistrationCaseChanged','ApplicationSubmitted','ApplicationApproved','ParcelRegistered','OwnershipRegistered'));
CREATE POLICY registration_event_insert ON ops.domain_events FOR INSERT TO dlrbvp_registration WITH CHECK(event_name IN ('RegistrationCaseChanged','ApplicationSubmitted','ApplicationApproved','ParcelRegistered','OwnershipRegistered'));
GRANT SELECT,INSERT ON ops.jobs TO dlrbvp_registration;
CREATE POLICY registration_jobs ON ops.jobs TO dlrbvp_registration
 USING(consumer_code IN ('registration-notifications','registration-proof-preparation','registration-certificate-eligibility'))
 WITH CHECK(consumer_code IN ('registration-notifications','registration-proof-preparation','registration-certificate-eligibility') AND state='PENDING');
GRANT CREATE ON SCHEMA workflow TO dlrbvp_registration;
SET ROLE dlrbvp_registration;
