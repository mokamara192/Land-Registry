-- Additive infrastructure only. See ADR-021 and Phase 5 schema-additions.json.
CREATE TABLE foundation.context_keys (
    key_id text PRIMARY KEY CHECK (length(key_id) BETWEEN 1 AND 64),
    secret bytea NOT NULL CHECK (octet_length(secret) = 32),
    environment_code text NOT NULL CHECK (environment_code IN ('development','test','staging','production')),
    active boolean NOT NULL DEFAULT true,
    max_lifetime_seconds integer NOT NULL DEFAULT 60 CHECK (max_lifetime_seconds BETWEEN 1 AND 300),
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
);
CREATE TABLE foundation.collection_seals (
    collection_code text NOT NULL CHECK (collection_code IN (
      'manifest_items','role_permissions','right_holders','transfer_lines',
      'certificate_coverage','certificate_proofs','proof_dependencies','survey_points','survey_documents')),
    parent_id uuid NOT NULL,
    member_count integer NOT NULL CHECK (member_count >= 0),
    membership_digest bytea NOT NULL CHECK (octet_length(membership_digest) = 32),
    sealed_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    PRIMARY KEY (collection_code, parent_id)
);
ALTER TABLE foundation.context_keys ENABLE ROW LEVEL SECURITY;
ALTER TABLE foundation.context_keys FORCE ROW LEVEL SECURITY;
ALTER TABLE foundation.collection_seals ENABLE ROW LEVEL SECURITY;
ALTER TABLE foundation.collection_seals FORCE ROW LEVEL SECURITY;
ALTER TABLE foundation.alembic_version ENABLE ROW LEVEL SECURITY;
ALTER TABLE foundation.alembic_version FORCE ROW LEVEL SECURITY;
CREATE POLICY migration_version_owner ON foundation.alembic_version TO dlrbvp_owner
  USING (true) WITH CHECK (true);
CREATE POLICY migration_version_api ON foundation.alembic_version FOR SELECT TO dlrbvp_api USING (true);
CREATE TRIGGER protect_seals BEFORE UPDATE OR DELETE ON foundation.collection_seals
  FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_seals_truncate BEFORE TRUNCATE ON foundation.collection_seals
  FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
REVOKE ALL ON ALL TABLES IN SCHEMA foundation FROM PUBLIC;
GRANT USAGE ON SCHEMA foundation, iam TO dlrbvp_api;
GRANT SELECT ON foundation.alembic_version TO dlrbvp_api;
