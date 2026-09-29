GRANT CREATE ON SCHEMA iam TO dlrbvp_identity;
SET ROLE dlrbvp_identity;
CREATE OR REPLACE FUNCTION iam.identity_validate_change(actor uuid,action_code text,target uuid,p jsonb,policy_id uuid,manifest uuid)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE capability text; scope_code text; jurisdiction uuid; role_code text; target_person uuid;
        policy_jurisdiction uuid; actor_person uuid; version bigint; extra text[];
BEGIN
 IF jsonb_typeof(p) IS DISTINCT FROM 'object' OR octet_length(p::text)>8192
    OR (p->>'expectedVersion') IS NULL OR (p->>'expectedVersion') !~ '^[0-9]{1,19}$' THEN
   RAISE EXCEPTION 'Invalid change payload' USING ERRCODE='22023';
 END IF;
 IF action_code='PROVISION_USER' THEN extra:=ARRAY['issuer','subject','personId','expectedVersion'];
 ELSIF action_code='GRANT_ROLE' THEN extra:=ARRAY['roleId','scope','jurisdictionId','validUntil','mandateManifestId','expectedVersion'];
 ELSIF action_code='REVOKE_GRANT' THEN extra:=ARRAY['grantId','expectedVersion'];
 ELSIF action_code IN ('DISABLE_USER','ENABLE_USER') THEN extra:=ARRAY['expectedVersion'];
 ELSE RAISE EXCEPTION 'Unsupported change' USING ERRCODE='22023'; END IF;
 IF p-extra <> '{}'::jsonb THEN RAISE EXCEPTION 'Unknown payload fields' USING ERRCODE='22023'; END IF;
 scope_code:='ADMINISTRATION'; jurisdiction:=NULL;
 capability:=CASE WHEN action_code IN ('GRANT_ROLE','REVOKE_GRANT') THEN 'iam.grants.manage' ELSE 'iam.users.manage' END;
 IF action_code='GRANT_ROLE' THEN
   scope_code:=p->>'scope'; jurisdiction:=(p->>'jurisdictionId')::uuid;
   SELECT code INTO role_code FROM iam.roles WHERE id=(p->>'roleId')::uuid AND revision>=1;
   IF role_code NOT IN ('NATIONAL_ADMINISTRATOR','SURVEYOR','LAND_REGISTRATION_OFFICER',
      'DISTRICT_LAND_ADMINISTRATOR','REGISTRATION_APPROVER') OR role_code IS NULL
      OR (role_code='NATIONAL_ADMINISTRATOR' AND (scope_code IS DISTINCT FROM 'ADMINISTRATION' OR jurisdiction IS NOT NULL))
      OR (role_code<>'NATIONAL_ADMINISTRATOR' AND (scope_code IS DISTINCT FROM 'JURISDICTION' OR jurisdiction IS NULL)) THEN
     RAISE EXCEPTION 'Role or scope is not enabled for provisioning' USING ERRCODE='42501';
   END IF;
   IF jurisdiction IS NOT NULL AND NOT EXISTS(SELECT 1 FROM ref.administrative_units WHERE id=jurisdiction AND retired_at IS NULL) THEN
     RAISE EXCEPTION 'Invalid jurisdiction' USING ERRCODE='22023';
   END IF;
   IF NOT EXISTS(SELECT 1 FROM foundation.collection_seals WHERE collection_code='role_permissions' AND parent_id=(p->>'roleId')::uuid AND member_count>0)
      OR NOT EXISTS(SELECT 1 FROM foundation.collection_seals WHERE collection_code='manifest_items' AND parent_id=(p->>'mandateManifestId')::uuid)
      OR NOT COALESCE((p->>'validUntil')::timestamptz>clock_timestamp(),false) THEN
     RAISE EXCEPTION 'Sealed mandate, role and future expiry required' USING ERRCODE='42501';
   END IF;
 ELSIF action_code='REVOKE_GRANT' THEN
   SELECT v.scope_kind,v.jurisdiction_id INTO scope_code,jurisdiction FROM iam.grants g
   JOIN iam.grant_versions v ON v.id=g.current_version_id AND v.grant_id=g.id
   WHERE g.id=(p->>'grantId')::uuid AND g.user_id=target AND v.state='ACTIVE';
   IF NOT FOUND OR scope_code NOT IN ('ADMINISTRATION','JURISDICTION') THEN
     RAISE EXCEPTION 'Grant cannot be revoked through this boundary' USING ERRCODE='42501';
   END IF;
 END IF;
 IF NOT iam.identity_principal_can(actor,capability,scope_code,jurisdiction)
    OR NOT iam.identity_policy_valid(policy_id)
    OR NOT EXISTS(SELECT 1 FROM foundation.collection_seals WHERE collection_code='manifest_items' AND parent_id=manifest) THEN
   RAISE EXCEPTION 'Current authority and sealed evidence required' USING ERRCODE='42501';
 END IF;
 SELECT scope_jurisdiction_id INTO policy_jurisdiction FROM workflow.policy_versions WHERE id=policy_id;
 IF policy_jurisdiction IS NOT NULL AND policy_jurisdiction IS DISTINCT FROM jurisdiction THEN
   RAISE EXCEPTION 'Policy scope differs' USING ERRCODE='42501';
 END IF;
 SELECT person_id INTO actor_person FROM iam.users WHERE id=actor;
 IF action_code='PROVISION_USER' THEN
   target_person:=(p->>'personId')::uuid;
   IF p->>'issuer' IS DISTINCT FROM iam.identity_context()->>'issuer'
      OR NOT COALESCE(length(p->>'subject') BETWEEN 1 AND 255,false)
      OR NOT EXISTS(SELECT 1 FROM party.persons WHERE party_id=target_person)
      OR p->>'expectedVersion'<>'0' OR EXISTS(SELECT 1 FROM iam.users WHERE id=target
        OR (issuer=p->>'issuer' AND subject=p->>'subject')) THEN
     RAISE EXCEPTION 'Invalid or existing identity mapping' USING ERRCODE='23514';
   END IF;
 ELSE
   SELECT person_id,authorization_version INTO target_person,version FROM iam.users
   WHERE id=target AND principal_kind='HUMAN';
   IF NOT FOUND OR target_person IS NULL THEN RAISE EXCEPTION 'Canonical target required' USING ERRCODE='42501'; END IF;
   IF version IS DISTINCT FROM (p->>'expectedVersion')::bigint THEN
     RAISE EXCEPTION 'Stale target version' USING ERRCODE='40001';
   END IF;
 END IF;
 IF action_code IN ('GRANT_ROLE','DISABLE_USER') AND NOT EXISTS(
   SELECT 1 FROM iam.users WHERE id=target AND state='ACTIVE') THEN
   RAISE EXCEPTION 'Active target required' USING ERRCODE='40001';
 END IF;
 IF action_code='ENABLE_USER' AND NOT EXISTS(
   SELECT 1 FROM iam.users WHERE id=target AND state='DISABLED') THEN
   RAISE EXCEPTION 'Disabled target required' USING ERRCODE='40001';
 END IF;
 IF action_code='ENABLE_USER' AND EXISTS(SELECT 1 FROM ops.jobs j JOIN ops.domain_events e ON e.id=j.domain_event_id
    WHERE e.aggregate_id=target AND j.consumer_code='keycloak-session-revoker' AND j.state<>'SUCCEEDED') THEN
   RAISE EXCEPTION 'Session revocation must reconcile before reactivation' USING ERRCODE='40001';
 END IF;
 IF actor_person IS NULL OR actor_person=target_person THEN
   RAISE EXCEPTION 'Own canonical identity cannot receive a reviewed change' USING ERRCODE='42501';
 END IF;
END $$;
SET ROLE dlrbvp_owner;
REVOKE CREATE ON SCHEMA iam FROM dlrbvp_identity;
