-- ADR-032 through ADR-034. No institutional policy or trusted evidence is seeded.
ALTER TABLE field.surveys ADD COLUMN submitted_version_id uuid;
ALTER TABLE field.surveys ADD CONSTRAINT field_submitted_parent
 FOREIGN KEY(id,submitted_version_id) REFERENCES field.survey_versions(survey_id,id) DEFERRABLE INITIALLY DEFERRED;
CREATE TABLE field.mobile_profiles (
 policy_version_id uuid PRIMARY KEY REFERENCES workflow.policy_versions(id),
 validation_status text NOT NULL CHECK(validation_status='SYNTHETIC_ONLY'),
 offline_seconds integer NOT NULL CHECK(offline_seconds BETWEEN 60 AND 86400),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE field.mobile_challenges (
 id uuid PRIMARY KEY, user_id uuid NOT NULL REFERENCES iam.users(id),
 public_key bytea NOT NULL CHECK(octet_length(public_key)=32),
 challenge text NOT NULL CHECK(length(challenge) BETWEEN 60 AND 300),
 expires_at timestamptz NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE field.mobile_keys (
 device_id uuid PRIMARY KEY REFERENCES field.devices(id),
 challenge_id uuid NOT NULL UNIQUE REFERENCES field.mobile_challenges(id),
 public_key bytea NOT NULL CHECK(octet_length(public_key)=32),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE field.mobile_uploads (
 upload_id uuid PRIMARY KEY REFERENCES evidence.upload_sessions(id),
 principal_id uuid NOT NULL REFERENCES iam.users(id), device_id uuid NOT NULL REFERENCES field.devices(id),
 survey_id uuid NOT NULL REFERENCES field.surveys(id), assignment_version bigint NOT NULL CHECK(assignment_version>0),
 policy_version_id uuid NOT NULL REFERENCES workflow.policy_versions(id),
 file_id uuid NOT NULL, media_type text NOT NULL CHECK(media_type IN ('image/jpeg','image/png','application/pdf')),
 purpose text NOT NULL CHECK(purpose IN ('PHOTO','SURVEY_PLAN')), created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(principal_id,device_id,survey_id,file_id)
);
CREATE TABLE field.mobile_chunks (
 upload_id uuid NOT NULL REFERENCES field.mobile_uploads(upload_id),
 offset_bytes bigint NOT NULL CHECK(offset_bytes>=0), length_bytes integer NOT NULL CHECK(length_bytes BETWEEN 1 AND 262144),
 object_info jsonb NOT NULL CHECK(jsonb_typeof(object_info)='object'),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(), PRIMARY KEY(upload_id,offset_bytes)
);
CREATE TABLE field.mobile_receipts (
 operation_id uuid PRIMARY KEY REFERENCES field.sync_operations(id),
 receipt jsonb NOT NULL CHECK(jsonb_typeof(receipt)='object'),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
DO $$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['mobile_profiles','mobile_challenges','mobile_keys','mobile_uploads','mobile_chunks','mobile_receipts'] LOOP
  EXECUTE format('ALTER TABLE field.%I ENABLE ROW LEVEL SECURITY',t);
  EXECUTE format('ALTER TABLE field.%I FORCE ROW LEVEL SECURITY',t);
  EXECUTE format('CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON field.%I FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation()',t);
  EXECUTE format('CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON field.%I FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation()',t);
 END LOOP;
END $$;
