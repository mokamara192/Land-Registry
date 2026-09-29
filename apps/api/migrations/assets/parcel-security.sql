GRANT USAGE ON SCHEMA gis,registry,iam,foundation,workflow,evidence,ref,ops,field,proof,public TO dlrbvp_gis;
SET ROLE dlrbvp_guard;
GRANT EXECUTE ON FUNCTION foundation.current_principal() TO dlrbvp_gis;
SET ROLE dlrbvp_identity;
GRANT EXECUTE ON FUNCTION iam.identity_require_assurance(),iam.identity_policy_valid(uuid),
 iam.identity_principal_can(uuid,text,text,uuid) TO dlrbvp_gis;
SET ROLE dlrbvp_owner;
GRANT SELECT ON iam.users,iam.grant_versions,registry.parcels,registry.parcel_commands,
 gis.parcel_draft_versions,gis.boundary_versions,ref.administrative_units,ref.land_use_types,
 workflow.policy_versions,foundation.collection_seals,registry.land_rights,registry.restrictions,
 registry.certificates,registry.certificate_rights,registry.parcel_lineage,field.surveys,
 workflow.disputes,proof.streams TO dlrbvp_gis;
-- UPDATE of coordination columns permits FOR UPDATE, but no runtime role can assume this owner.
GRANT UPDATE(authorization_version) ON iam.users TO dlrbvp_gis;
GRANT INSERT ON registry.parcels,gis.parcel_draft_versions,registry.parcel_commands,
 ops.audit_entries,ops.domain_events TO dlrbvp_gis;
GRANT UPDATE(land_use_type_id,record_state,current_draft_id,lock_version,updated_at)
 ON registry.parcels TO dlrbvp_gis;
GRANT SELECT ON ops.audit_entries TO dlrbvp_gis;
DO $$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['iam.users','iam.grant_versions','registry.parcels','registry.parcel_commands',
 'gis.parcel_draft_versions','gis.boundary_versions','ref.administrative_units','ref.land_use_types',
 'workflow.policy_versions','foundation.collection_seals','registry.land_rights','registry.restrictions',
 'registry.certificates','registry.certificate_rights','registry.parcel_lineage','field.surveys',
 'workflow.disputes','proof.streams'] LOOP
  EXECUTE format('CREATE POLICY gis_internal_read ON %s FOR SELECT TO dlrbvp_gis USING(true)',t);
 END LOOP;
 FOREACH t IN ARRAY ARRAY['registry.parcels','gis.parcel_draft_versions','registry.parcel_commands'] LOOP
  EXECUTE format('CREATE POLICY gis_internal_insert ON %s FOR INSERT TO dlrbvp_gis WITH CHECK(true)',t);
 END LOOP;
END $$;
CREATE POLICY gis_coordinate_principal ON iam.users FOR UPDATE TO dlrbvp_gis USING(true) WITH CHECK(true);
CREATE POLICY gis_update_draft ON registry.parcels FOR UPDATE TO dlrbvp_gis
 USING(record_state='PROVISIONAL') WITH CHECK(record_state IN ('PROVISIONAL','RETIRED'));
CREATE POLICY gis_audit_read ON ops.audit_entries FOR SELECT TO dlrbvp_gis USING(stream_ref='parcel.draft');
CREATE POLICY gis_audit_insert ON ops.audit_entries FOR INSERT TO dlrbvp_gis WITH CHECK(stream_ref='parcel.draft');
CREATE POLICY gis_event_insert ON ops.domain_events FOR INSERT TO dlrbvp_gis
 WITH CHECK(event_name IN ('ParcelDraftCreated','ParcelDraftUpdated','ParcelDraftRetired'));
GRANT CREATE ON SCHEMA gis TO dlrbvp_gis;
SET ROLE dlrbvp_gis;
