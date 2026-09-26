-- ADR-025: additive operational identity records; dictionary/catalogue in Phase 6.
CREATE TABLE iam.access_change_requests (
 id uuid PRIMARY KEY,
 requester_id uuid NOT NULL REFERENCES iam.users(id),
 action text NOT NULL CHECK(action IN ('PROVISION_USER','GRANT_ROLE','REVOKE_GRANT','DISABLE_USER','ENABLE_USER')),
 target_id uuid NOT NULL,
 payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object' AND octet_length(payload::text)<=8192),
 policy_version_id uuid NOT NULL REFERENCES workflow.policy_versions(id),
 manifest_id uuid NOT NULL REFERENCES evidence.manifests(id),
 correlation_id uuid NOT NULL,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE iam.access_change_decisions (
 request_id uuid PRIMARY KEY REFERENCES iam.access_change_requests(id),
 approver_id uuid NOT NULL REFERENCES iam.users(id),
 audit_entry_id uuid NOT NULL REFERENCES ops.audit_entries(id),
 result jsonb NOT NULL CHECK(jsonb_typeof(result)='object'),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
ALTER TABLE iam.access_change_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE iam.access_change_requests FORCE ROW LEVEL SECURITY;
ALTER TABLE iam.access_change_decisions ENABLE ROW LEVEL SECURITY;
ALTER TABLE iam.access_change_decisions FORCE ROW LEVEL SECURITY;
CREATE INDEX ix_access_change_target ON iam.access_change_requests(target_id,created_at);
CREATE INDEX ix_access_change_requester ON iam.access_change_requests(requester_id,created_at);
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON iam.access_change_requests
 FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON iam.access_change_requests
 FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON iam.access_change_decisions
 FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON iam.access_change_decisions
 FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
REVOKE ALL ON iam.access_change_requests,iam.access_change_decisions FROM PUBLIC;
