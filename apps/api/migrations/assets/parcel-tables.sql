-- ADR-026: pre-survey drafts are separate from accepted cadastral geometry.
CREATE TABLE gis.parcel_draft_versions (
 id uuid PRIMARY KEY,
 parcel_id uuid NOT NULL REFERENCES registry.parcels(id),
 revision bigint NOT NULL CHECK(revision>0),
 predecessor_id uuid,
 action text NOT NULL CHECK(action IN ('CREATE','UPDATE','RETIRE')),
 jurisdiction_id uuid NOT NULL REFERENCES ref.administrative_units(id),
 land_use_type_id uuid REFERENCES ref.land_use_types(id),
 geom public.geometry(Geometry,4326) NOT NULL,
 indicative_area_m2 numeric(24,6) NOT NULL CHECK(indicative_area_m2>0),
 indicative_perimeter_m numeric(24,6) NOT NULL CHECK(indicative_perimeter_m>0),
 actor_id uuid NOT NULL REFERENCES iam.users(id),
 policy_version_id uuid NOT NULL REFERENCES workflow.policy_versions(id),
 manifest_id uuid NOT NULL REFERENCES evidence.manifests(id),
 correlation_id uuid NOT NULL,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(parcel_id,id), UNIQUE(parcel_id,revision),
 FOREIGN KEY(parcel_id,predecessor_id) REFERENCES gis.parcel_draft_versions(parcel_id,id),
 CHECK((revision=1 AND predecessor_id IS NULL AND action='CREATE') OR
       (revision>1 AND predecessor_id IS NOT NULL AND action IN ('UPDATE','RETIRE'))),
 CHECK(public.ST_NDims(geom)=2 AND public.GeometryType(geom) IN ('POLYGON','MULTIPOLYGON')
       AND NOT public.ST_IsEmpty(geom) AND public.ST_IsValid(geom) AND public.ST_NPoints(geom)<=500)
);
ALTER TABLE registry.parcels ADD COLUMN current_draft_id uuid;
ALTER TABLE registry.parcels ADD CONSTRAINT fk_parcel_current_draft
 FOREIGN KEY(id,current_draft_id) REFERENCES gis.parcel_draft_versions(parcel_id,id)
 DEFERRABLE INITIALLY DEFERRED;
CREATE TABLE registry.parcel_commands (
 principal_id uuid NOT NULL REFERENCES iam.users(id),
 operation_id uuid NOT NULL,
 action text NOT NULL CHECK(action IN ('CREATE','UPDATE','RETIRE')),
 target_id uuid NOT NULL REFERENCES registry.parcels(id),
 payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object' AND octet_length(payload::text)<=16384),
 policy_version_id uuid NOT NULL REFERENCES workflow.policy_versions(id),
 manifest_id uuid NOT NULL REFERENCES evidence.manifests(id),
 result jsonb NOT NULL CHECK(jsonb_typeof(result)='object'),
 audit_entry_id uuid NOT NULL REFERENCES ops.audit_entries(id),
 event_id uuid NOT NULL REFERENCES ops.domain_events(id),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(principal_id,operation_id)
);
CREATE INDEX ix_parcel_draft_geom ON gis.parcel_draft_versions USING gist(geom);
CREATE INDEX ix_parcel_scope_state_id ON registry.parcels(jurisdiction_id,record_state,id);
CREATE INDEX ix_parcel_command_target ON registry.parcel_commands(target_id,created_at);
ALTER TABLE gis.parcel_draft_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE gis.parcel_draft_versions FORCE ROW LEVEL SECURITY;
ALTER TABLE registry.parcel_commands ENABLE ROW LEVEL SECURITY;
ALTER TABLE registry.parcel_commands FORCE ROW LEVEL SECURITY;
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON gis.parcel_draft_versions
 FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON gis.parcel_draft_versions
 FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON registry.parcel_commands
 FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON registry.parcel_commands
 FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
REVOKE ALL ON gis.parcel_draft_versions,registry.parcel_commands FROM PUBLIC;
