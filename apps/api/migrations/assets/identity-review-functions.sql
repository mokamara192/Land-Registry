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
   SELECT code INTO role_code FROM iam.roles WHERE id=(p->>'roleId')::uuid AND revision=1;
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
CREATE OR REPLACE FUNCTION iam.identity_request_change(operation uuid,action_code text,target uuid,p jsonb,policy_id uuid,manifest uuid,correlation uuid)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE actor uuid; previous iam.access_change_requests%ROWTYPE;
BEGIN
 PERFORM iam.identity_require_assurance(); actor:=foundation.current_principal();
 PERFORM pg_advisory_xact_lock(hashtextextended('identity-request:'||operation::text,0));
 PERFORM id FROM iam.users WHERE id IN (actor,target) ORDER BY id FOR UPDATE;
 PERFORM iam.identity_require_assurance();
 SELECT * INTO previous FROM iam.access_change_requests WHERE id=operation;
 IF FOUND THEN
   IF previous.requester_id<>actor OR previous.action<>action_code OR previous.target_id<>target
      OR previous.payload<>p OR previous.policy_version_id<>policy_id OR previous.manifest_id<>manifest THEN
     RAISE EXCEPTION 'Operation content differs' USING ERRCODE='23505';
   END IF;
   -- Returning an existing request never reapplies its effect.
   PERFORM iam.identity_require_review_access(actor,previous);
   RETURN jsonb_build_object('requestId',operation,'status','RECORDED');
 END IF;
 PERFORM iam.identity_validate_change(actor,action_code,target,p,policy_id,manifest);
 INSERT INTO iam.access_change_requests(id,requester_id,action,target_id,payload,policy_version_id,manifest_id,correlation_id)
 VALUES(operation,actor,action_code,target,p,policy_id,manifest,correlation);
 RETURN jsonb_build_object('requestId',operation,'status','PENDING_REVIEW');
END $$;
CREATE OR REPLACE FUNCTION iam.identity_approve_change(operation uuid,correlation uuid) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE actor uuid; request iam.access_change_requests%ROWTYPE; actor_person uuid; requester_person uuid;
 result jsonb; permission uuid; grant_id uuid; version_id uuid; old_version iam.grant_versions%ROWTYPE;
 audit_id uuid; prior_digest bytea; next_sequence bigint; event_id uuid; job_id uuid;
BEGIN
 PERFORM iam.identity_require_assurance(); actor:=foundation.current_principal();
 PERFORM pg_advisory_xact_lock(hashtextextended('identity-request:'||operation::text,0));
 SELECT * INTO request FROM iam.access_change_requests WHERE id=operation;
 IF NOT FOUND THEN RAISE EXCEPTION 'Change not available' USING ERRCODE='42501'; END IF;
 PERFORM id FROM iam.users WHERE id IN (actor,request.requester_id,request.target_id) ORDER BY id FOR UPDATE;
 PERFORM iam.identity_require_assurance();
 SELECT person_id INTO actor_person FROM iam.users WHERE id=actor AND state='ACTIVE' AND principal_kind='HUMAN';
 SELECT person_id INTO requester_person FROM iam.users WHERE id=request.requester_id AND state='ACTIVE' AND principal_kind='HUMAN';
 IF actor_person IS NULL OR requester_person IS NULL OR actor_person=requester_person THEN
   RAISE EXCEPTION 'Independent active canonical reviewers required' USING ERRCODE='42501';
 END IF;
 SELECT d.result INTO result FROM iam.access_change_decisions d WHERE request_id=operation AND approver_id=actor;
 IF FOUND THEN
   PERFORM iam.identity_require_review_access(actor,request);
   RETURN result;
 END IF;
 IF EXISTS(SELECT 1 FROM iam.access_change_decisions WHERE request_id=operation)
    OR request.created_at<clock_timestamp()-interval '15 minutes' THEN
   RAISE EXCEPTION 'Change already decided or expired' USING ERRCODE='40001';
 END IF;
 PERFORM iam.identity_validate_change(request.requester_id,request.action,request.target_id,
   request.payload,request.policy_version_id,request.manifest_id);
 PERFORM iam.identity_validate_change(actor,request.action,request.target_id,
   request.payload,request.policy_version_id,request.manifest_id);
 IF request.action='PROVISION_USER' THEN
   INSERT INTO iam.users(id,issuer,subject,principal_kind,person_id,state,authorization_version)
   VALUES(request.target_id,request.payload->>'issuer',request.payload->>'subject','HUMAN',
     (request.payload->>'personId')::uuid,'ACTIVE',1);
 ELSIF request.action='GRANT_ROLE' THEN
   FOR permission IN SELECT permission_id FROM iam.role_permissions WHERE role_id=(request.payload->>'roleId')::uuid ORDER BY permission_id LOOP
     grant_id:=gen_random_uuid(); version_id:=gen_random_uuid();
     INSERT INTO iam.grants(id,user_id,lock_version) VALUES(grant_id,request.target_id,1);
     INSERT INTO iam.grant_versions(id,grant_id,revision,permission_id,source_role_id,scope_kind,jurisdiction_id,
       state,valid_from,valid_until,mandate_manifest_id,approved_by,policy_version_id)
     VALUES(version_id,grant_id,1,permission,(request.payload->>'roleId')::uuid,request.payload->>'scope',
       (request.payload->>'jurisdictionId')::uuid,'ACTIVE',clock_timestamp(),(request.payload->>'validUntil')::timestamptz,
       (request.payload->>'mandateManifestId')::uuid,actor,request.policy_version_id);
     UPDATE iam.grants SET current_version_id=version_id WHERE id=grant_id;
   END LOOP;
 ELSIF request.action='REVOKE_GRANT' THEN
   SELECT v.* INTO old_version FROM iam.grants g JOIN iam.grant_versions v ON v.id=g.current_version_id
    WHERE g.id=(request.payload->>'grantId')::uuid AND g.user_id=request.target_id;
   version_id:=gen_random_uuid();
   INSERT INTO iam.grant_versions(id,grant_id,revision,permission_id,source_role_id,scope_kind,jurisdiction_id,
     state,valid_from,valid_until,mandate_manifest_id,approved_by,policy_version_id)
   VALUES(version_id,old_version.grant_id,old_version.revision+1,old_version.permission_id,old_version.source_role_id,
     old_version.scope_kind,old_version.jurisdiction_id,'REVOKED',old_version.valid_from,old_version.valid_until,
     request.manifest_id,actor,request.policy_version_id);
   UPDATE iam.grants SET current_version_id=version_id,lock_version=lock_version+1 WHERE id=old_version.grant_id;
 ELSIF request.action IN ('DISABLE_USER','ENABLE_USER') THEN
   UPDATE iam.users SET session_cutoff_at=clock_timestamp(),state=CASE request.action WHEN 'DISABLE_USER' THEN 'DISABLED' ELSE 'ACTIVE' END WHERE id=request.target_id;
 END IF;
 IF request.action<>'PROVISION_USER' THEN
   UPDATE iam.users SET authorization_version=authorization_version+1,updated_at=clock_timestamp() WHERE id=request.target_id;
 END IF;
 result:=jsonb_build_object('requestId',operation,'targetId',request.target_id,'status','APPLIED',
   'authorizationVersion',(SELECT authorization_version::text FROM iam.users WHERE id=request.target_id));
 PERFORM pg_advisory_xact_lock(hashtextextended('audit:iam.access',0));
 SELECT sequence+1,entry_digest INTO next_sequence,prior_digest FROM ops.audit_entries
 WHERE stream_ref='iam.access' ORDER BY sequence DESC LIMIT 1;
 next_sequence:=COALESCE(next_sequence,1); audit_id:=gen_random_uuid();
 INSERT INTO ops.audit_entries(id,stream_ref,sequence,actor_id,action_code,resource_kind,resource_id,
 correlation_id,private_manifest_id,previous_digest,entry_digest)
 VALUES(audit_id,'iam.access',next_sequence,actor,request.action,'User',request.target_id,correlation,
 request.manifest_id,prior_digest,public.digest(convert_to(jsonb_build_object('request',to_jsonb(request),
 'result',result,'approver',actor,'sequence',next_sequence,'previous',encode(prior_digest,'hex'))::text,'UTF8'),'sha256'));
 INSERT INTO iam.access_change_decisions(request_id,approver_id,audit_entry_id,result) VALUES(operation,actor,audit_id,result);
 IF request.action='DISABLE_USER' THEN
   event_id:=gen_random_uuid();job_id:=gen_random_uuid();
   INSERT INTO ops.domain_events(id,event_name,event_version,aggregate_kind,aggregate_id,aggregate_version,
     actor_id,policy_version_id,manifest_id,correlation_id)
   VALUES(event_id,'IdentityAccessChanged',1,'User',request.target_id,(result->>'authorizationVersion')::bigint,
     actor,request.policy_version_id,request.manifest_id,correlation);
   INSERT INTO ops.jobs(id,domain_event_id,consumer_code,job_kind,state,next_attempt_at)
   VALUES(job_id,event_id,'keycloak-session-revoker','IAM_REVOKE_SESSIONS','PENDING',clock_timestamp());
 END IF;
 RETURN result;
END $$;
SET ROLE dlrbvp_guard;
CREATE OR REPLACE FUNCTION foundation.current_principal() RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE raw text; payload jsonb; provided text; keyrow foundation.context_keys%ROWTYPE;
        resolved uuid; now_epoch numeric;
BEGIN
  raw := current_setting('dlrbvp.context', true);
  provided := current_setting('dlrbvp.context_mac', true);
  IF raw IS NULL OR octet_length(raw)>4096 OR provided !~ '^[a-f0-9]{64}$' THEN RETURN NULL; END IF;
  payload := raw::jsonb;
  SELECT * INTO keyrow FROM foundation.context_keys WHERE key_id=payload->>'key_id' AND active;
  IF NOT FOUND OR encode(public.hmac(convert_to(raw,'UTF8'), keyrow.secret, 'sha256'),'hex')
    IS DISTINCT FROM provided THEN RETURN NULL; END IF;
  now_epoch := extract(epoch FROM clock_timestamp());
  IF (payload->>'pid')::integer IS DISTINCT FROM pg_backend_pid()
     OR payload->>'tx' IS DISTINCT FROM pg_current_xact_id()::text
     OR payload->>'database' IS DISTINCT FROM current_database()
     OR (payload->>'iat')::numeric IS NULL OR (payload->>'exp')::numeric IS NULL
     OR (payload->>'iat')::numeric > now_epoch
     OR (payload->>'exp')::numeric <= now_epoch
     OR (payload->>'exp')::numeric - (payload->>'iat')::numeric NOT BETWEEN 1 AND keyrow.max_lifetime_seconds
     THEN RETURN NULL; END IF;
  SELECT id INTO resolved FROM iam.users
    WHERE issuer=payload->>'issuer' AND subject=payload->>'subject' AND state='ACTIVE' AND (session_cutoff_at IS NULL OR
      (payload->>'auth_time')::numeric > extract(epoch FROM session_cutoff_at));
  RETURN resolved;
EXCEPTION WHEN data_exception THEN RETURN NULL;
END $$;
SET ROLE dlrbvp_owner;
REVOKE CREATE ON SCHEMA iam FROM dlrbvp_identity;
REVOKE CREATE ON SCHEMA foundation FROM dlrbvp_guard;
