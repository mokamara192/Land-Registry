-- ADR-029/030: deployment-controlled synthetic rules; no real legal profile is seeded.
CREATE TABLE workflow.registration_profiles (
 policy_version_id uuid PRIMARY KEY REFERENCES workflow.policy_versions(id),
 validation_status text NOT NULL CHECK(validation_status='SYNTHETIC_ONLY'),
 tenure_type_ids uuid[] NOT NULL CHECK(cardinality(tenure_type_ids) BETWEEN 1 AND 16),
 interest_models text[] NOT NULL CHECK(cardinality(interest_models)>0 AND interest_models <@ ARRAY['SOLE','FRACTIONAL','UNDIVIDED','COLLECTIVE']),
 right_kinds text[] NOT NULL CHECK(cardinality(right_kinds)>0 AND right_kinds <@ ARRAY['OWNERSHIP','LEASE','OTHER_VALIDATED_RIGHT']),
 native_srid integer NOT NULL REFERENCES gis.crs_definitions(srid),
 analysis_srid integer NOT NULL REFERENCES gis.crs_definitions(srid),
 analysis_transformation_id uuid NOT NULL REFERENCES gis.transformations(id),
 search_transformation_id uuid NOT NULL REFERENCES gis.transformations(id),
 maximum_accuracy_m numeric NOT NULL CHECK(maximum_accuracy_m>0 AND maximum_accuracy_m<'Infinity'::numeric),
 freshness_seconds integer NOT NULL CHECK(freshness_seconds BETWEEN 1 AND 86400),
 notice_seconds integer NOT NULL CHECK(notice_seconds BETWEEN 0 AND 31536000),
 allow_holes boolean NOT NULL,
 allow_multipart boolean NOT NULL,
 allow_touching boolean NOT NULL,
 effect_mode text NOT NULL CHECK(effect_mode IN ('RECORDED_PENDING','ON_RECORDING')),
 required_external_checks text[] NOT NULL CHECK(required_external_checks <@ ARRAY['IDENTITY','COURT','TAX','PAYMENT','ENCUMBRANCE','OTHER']),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
ALTER TABLE workflow.registration_profiles ADD CONSTRAINT registration_profile_no_null_members CHECK(
 array_position(tenure_type_ids,NULL) IS NULL AND array_position(interest_models,NULL) IS NULL
 AND array_position(right_kinds,NULL) IS NULL AND array_position(required_external_checks,NULL) IS NULL
 AND analysis_transformation_id<>search_transformation_id);

CREATE TABLE workflow.registration_cases (
 case_id uuid PRIMARY KEY REFERENCES workflow.applications(case_id),
 parcel_id uuid NOT NULL REFERENCES registry.parcels(id),
 applicant_user_id uuid NOT NULL REFERENCES iam.users(id),
 intake_draft_id uuid NOT NULL,
 reviewer_id uuid REFERENCES iam.users(id),
 survey_id uuid REFERENCES field.surveys(id),
 survey_review_id uuid,
 document_review_id uuid,
 approval_id uuid REFERENCES workflow.decisions(id),
 approved_submission_id uuid,
 notice_id uuid REFERENCES workflow.public_notices(id),
 suspended_state text,
 active boolean NOT NULL DEFAULT true,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 FOREIGN KEY(parcel_id,intake_draft_id) REFERENCES gis.parcel_draft_versions(parcel_id,id),
 FOREIGN KEY(case_id,approved_submission_id) REFERENCES workflow.application_versions(application_id,id)
);
CREATE UNIQUE INDEX ix_registration_active_parcel ON workflow.registration_cases(parcel_id) WHERE active;
CREATE INDEX ix_registration_applicant ON workflow.registration_cases(applicant_user_id,case_id);
CREATE INDEX ix_registration_case_scope ON workflow.cases(jurisdiction_id,state_code,id) WHERE kind='REGISTRATION';

CREATE TABLE workflow.registration_submissions (
 application_version_id uuid PRIMARY KEY,
 case_id uuid NOT NULL REFERENCES workflow.registration_cases(case_id),
 details jsonb NOT NULL CHECK(jsonb_typeof(details)='object' AND octet_length(details::text)<=14000),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 FOREIGN KEY(case_id,application_version_id) REFERENCES workflow.application_versions(application_id,id)
);
CREATE TABLE workflow.registration_reviews (
 id uuid PRIMARY KEY,
 case_id uuid NOT NULL REFERENCES workflow.registration_cases(case_id),
 application_version_id uuid NOT NULL,
 kind text NOT NULL CHECK(kind IN ('SURVEY','DOCUMENTS')),
 actor_id uuid NOT NULL REFERENCES iam.users(id),
 manifest_id uuid NOT NULL REFERENCES evidence.manifests(id),
 survey_version_id uuid REFERENCES field.survey_versions(id),
 proposal_id uuid REFERENCES gis.proposed_geometries(id),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 FOREIGN KEY(case_id,application_version_id) REFERENCES workflow.application_versions(application_id,id),
 UNIQUE(case_id,id),
 CHECK((kind='SURVEY' AND survey_version_id IS NOT NULL AND proposal_id IS NOT NULL) OR
       (kind='DOCUMENTS' AND survey_version_id IS NULL AND proposal_id IS NULL))
);
ALTER TABLE workflow.registration_cases ADD CONSTRAINT fk_registration_survey_review
 FOREIGN KEY(case_id,survey_review_id) REFERENCES workflow.registration_reviews(case_id,id) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE workflow.registration_cases ADD CONSTRAINT fk_registration_document_review
 FOREIGN KEY(case_id,document_review_id) REFERENCES workflow.registration_reviews(case_id,id) DEFERRABLE INITIALLY DEFERRED;

ALTER TABLE workflow.objections ADD COLUMN received_by uuid REFERENCES iam.users(id);
ALTER TABLE workflow.objections ADD COLUMN application_version_id uuid;
ALTER TABLE workflow.objections ADD CONSTRAINT fk_registration_objection_version
 FOREIGN KEY(case_id,application_version_id) REFERENCES workflow.application_versions(application_id,id);
ALTER TABLE workflow.external_checks ADD COLUMN application_version_id uuid;
ALTER TABLE workflow.external_checks ADD CONSTRAINT fk_registration_external_version
 FOREIGN KEY(case_id,application_version_id) REFERENCES workflow.application_versions(application_id,id);
CREATE TABLE workflow.registration_objection_resolutions (
 objection_id uuid PRIMARY KEY REFERENCES workflow.objections(id),
 case_id uuid NOT NULL REFERENCES workflow.registration_cases(case_id),
 application_version_id uuid NOT NULL,
 decision_id uuid NOT NULL REFERENCES workflow.decisions(id),
 outcome text NOT NULL CHECK(outcome IN ('CLEARED','CORRECTION_REQUIRED')),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 FOREIGN KEY(case_id,application_version_id) REFERENCES workflow.application_versions(application_id,id)
);
CREATE TABLE workflow.registration_commands (
 principal_id uuid NOT NULL REFERENCES iam.users(id),
 operation_id uuid NOT NULL,
 case_id uuid NOT NULL REFERENCES workflow.registration_cases(case_id),
 action text NOT NULL,
 payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object' AND octet_length(payload::text)<=16384),
 manifest_id uuid NOT NULL REFERENCES evidence.manifests(id),
 result jsonb NOT NULL CHECK(jsonb_typeof(result)='object'),
 audit_entry_id uuid NOT NULL REFERENCES ops.audit_entries(id),
 event_id uuid NOT NULL REFERENCES ops.domain_events(id),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(principal_id,operation_id)
);
CREATE INDEX ix_registration_commands_case ON workflow.registration_commands(case_id,created_at);
DO $$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['registration_profiles','registration_cases','registration_submissions',
 'registration_reviews','registration_objection_resolutions','registration_commands'] LOOP
  EXECUTE format('ALTER TABLE workflow.%I ENABLE ROW LEVEL SECURITY',t);
  EXECUTE format('ALTER TABLE workflow.%I FORCE ROW LEVEL SECURITY',t);
  EXECUTE format('REVOKE ALL ON workflow.%I FROM PUBLIC',t);
  IF t<>'registration_cases' THEN
   EXECUTE format('CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON workflow.%I FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation()',t);
   EXECUTE format('CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON workflow.%I FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation()',t);
  END IF;
 END LOOP;
END $$;
