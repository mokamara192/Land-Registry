SET ROLE dlrbvp_guard;
GRANT EXECUTE ON FUNCTION foundation.current_principal() TO dlrbvp_identity,dlrbvp_owner;
SET ROLE dlrbvp_owner;
GRANT USAGE ON SCHEMA iam,foundation,workflow,party,evidence,ops,ref,public TO dlrbvp_identity;
GRANT SELECT ON iam.users,iam.grants,iam.grant_versions,iam.permissions,iam.roles,iam.role_permissions,
 workflow.policy_versions,workflow.policy_activations,party.persons,evidence.manifests,
 foundation.collection_seals,ref.administrative_units,iam.access_change_requests,
 iam.access_change_decisions TO dlrbvp_identity;
GRANT SELECT(key_id,environment_code,active) ON foundation.context_keys TO dlrbvp_identity;
GRANT INSERT ON iam.users,iam.grants,iam.grant_versions,iam.access_change_requests,
 iam.access_change_decisions,ops.audit_entries,ops.domain_events,ops.jobs TO dlrbvp_identity;
GRANT UPDATE(state,authorization_version,updated_at) ON iam.users TO dlrbvp_identity;
GRANT UPDATE(current_version_id,lock_version) ON iam.grants TO dlrbvp_identity;
GRANT SELECT ON ops.audit_entries,ops.domain_events,ops.jobs TO dlrbvp_identity;
GRANT UPDATE(state,lease_owner_ref,lease_generation,lease_until,attempt_count,next_attempt_at,
 safe_error_code,updated_at) ON ops.jobs TO dlrbvp_identity;
DO $$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['iam.users','iam.grants','iam.grant_versions','iam.permissions','iam.roles',
 'iam.role_permissions','workflow.policy_versions','workflow.policy_activations','party.persons',
 'evidence.manifests','foundation.collection_seals','foundation.context_keys','ref.administrative_units',
 'iam.access_change_requests','iam.access_change_decisions'] LOOP
   EXECUTE format('CREATE POLICY identity_read ON %s FOR SELECT TO dlrbvp_identity USING(true)',t);
 END LOOP;
 FOREACH t IN ARRAY ARRAY['iam.users','iam.grants','iam.grant_versions','iam.access_change_requests',
 'iam.access_change_decisions'] LOOP
   EXECUTE format('CREATE POLICY identity_insert ON %s FOR INSERT TO dlrbvp_identity WITH CHECK(true)',t);
 END LOOP;
END $$;
CREATE POLICY identity_update ON iam.users FOR UPDATE TO dlrbvp_identity USING(true) WITH CHECK(true);
CREATE POLICY identity_update ON iam.grants FOR UPDATE TO dlrbvp_identity USING(true) WITH CHECK(true);
CREATE POLICY identity_audit_read ON ops.audit_entries FOR SELECT TO dlrbvp_identity USING(stream_ref='iam.access');
CREATE POLICY identity_audit_insert ON ops.audit_entries FOR INSERT TO dlrbvp_identity WITH CHECK(stream_ref='iam.access');
CREATE POLICY identity_event_read ON ops.domain_events FOR SELECT TO dlrbvp_identity USING(event_name='IdentityAccessChanged');
CREATE POLICY identity_event_insert ON ops.domain_events FOR INSERT TO dlrbvp_identity WITH CHECK(event_name='IdentityAccessChanged');
CREATE POLICY identity_job ON ops.jobs TO dlrbvp_identity
 USING(consumer_code='keycloak-session-revoker' AND job_kind='IAM_REVOKE_SESSIONS')
 WITH CHECK(consumer_code='keycloak-session-revoker' AND job_kind='IAM_REVOKE_SESSIONS');

CREATE FUNCTION iam.identity_context() RETURNS jsonb LANGUAGE plpgsql
SECURITY DEFINER SET search_path=pg_catalog AS $$ BEGIN
 IF foundation.current_principal() IS NULL THEN
   RAISE EXCEPTION 'No active principal' USING ERRCODE='42501';
 END IF;
 RETURN current_setting('dlrbvp.context',true)::jsonb;
END $$;

CREATE FUNCTION iam.identity_require_assurance() RETURNS void LANGUAGE plpgsql
SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE c jsonb; now_epoch numeric; BEGIN
 c:=iam.identity_context(); now_epoch:=extract(epoch FROM clock_timestamp());
 IF NOT EXISTS(SELECT 1 FROM foundation.context_keys WHERE active AND key_id=c->>'key_id'
   AND environment_code IN ('development','test')) THEN
   RAISE EXCEPTION 'Live identity evidence acceptance remains gated' USING ERRCODE='42501';
 END IF;
 IF NOT COALESCE(c->'methods' ? 'otp',false) OR COALESCE(c->>'session_id','')=''
    OR NOT COALESCE(now_epoch-(c->>'assurance_at')::numeric BETWEEN 0 AND 60,false)
    OR NOT COALESCE(now_epoch-(c->>'auth_time')::numeric BETWEEN 0 AND 300,false) THEN
   RAISE EXCEPTION 'Fresh MFA assurance required' USING ERRCODE='42501';
 END IF;
END $$;

CREATE FUNCTION iam.identity_policy_valid(policy_id uuid) RETURNS boolean LANGUAGE sql
SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT EXISTS(SELECT 1 FROM workflow.policy_versions p JOIN LATERAL
  (SELECT state,approval_manifest_id FROM workflow.policy_activations a
   WHERE a.policy_version_id=p.id AND effective_at<=clock_timestamp()
   ORDER BY sequence DESC LIMIT 1) active ON active.state='ENABLED'
  WHERE p.id=policy_id AND (p.validation_status='VALIDATED' OR
   (p.validation_status='SYNTHETIC_ONLY' AND EXISTS(SELECT 1 FROM foundation.context_keys k
    WHERE k.key_id=iam.identity_context()->>'key_id' AND k.active AND k.environment_code IN ('development','test'))))
  AND EXISTS(SELECT 1 FROM foundation.collection_seals WHERE collection_code='manifest_items' AND parent_id=p.private_manifest_id)
  AND EXISTS(SELECT 1 FROM foundation.collection_seals WHERE collection_code='manifest_items' AND parent_id=active.approval_manifest_id))
$$;

CREATE FUNCTION iam.identity_principal_can(principal uuid,action_code text,scope_code text,scope_id uuid)
RETURNS boolean LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT EXISTS(SELECT 1 FROM iam.users u JOIN iam.grants g ON g.user_id=u.id
 JOIN iam.grant_versions v ON v.id=g.current_version_id AND v.grant_id=g.id
 JOIN iam.permissions p ON p.id=v.permission_id
 JOIN workflow.policy_versions policy ON policy.id=v.policy_version_id
 WHERE u.id=principal AND u.state='ACTIVE' AND u.principal_kind='HUMAN' AND u.person_id IS NOT NULL
 AND p.code=action_code AND v.state='ACTIVE' AND v.valid_from<=clock_timestamp()
 AND v.valid_until>clock_timestamp() AND iam.identity_policy_valid(v.policy_version_id)
 AND ((v.scope_kind='ADMINISTRATION' AND policy.scope_jurisdiction_id IS NULL) OR
  (scope_code='JURISDICTION' AND v.scope_kind='JURISDICTION' AND v.jurisdiction_id=scope_id
   AND (policy.scope_jurisdiction_id IS NULL OR policy.scope_jurisdiction_id=scope_id))))
$$;

CREATE FUNCTION iam.identity_validate_change(actor uuid,action_code text,target uuid,p jsonb,policy_id uuid,manifest uuid)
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
 IF action_code='ENABLE_USER' AND EXISTS(SELECT 1 FROM ops.jobs j JOIN ops.domain_events e ON e.id=j.domain_event_id
    WHERE e.aggregate_id=target AND j.consumer_code='keycloak-session-revoker' AND j.state<>'SUCCEEDED') THEN
   RAISE EXCEPTION 'Session revocation must reconcile before reactivation' USING ERRCODE='40001';
 END IF;
 IF actor_person IS NULL OR actor_person=target_person THEN
   RAISE EXCEPTION 'Own canonical identity cannot receive a reviewed change' USING ERRCODE='42501';
 END IF;
END $$;

CREATE FUNCTION iam.identity_request_change(operation uuid,action_code text,target uuid,p jsonb,policy_id uuid,manifest uuid,correlation uuid)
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
   IF NOT iam.identity_principal_can(actor,'iam.users.manage','ADMINISTRATION',NULL)
      AND NOT iam.identity_principal_can(actor,'iam.grants.manage','JURISDICTION',(p->>'jurisdictionId')::uuid) THEN
     RAISE EXCEPTION 'Current request access denied' USING ERRCODE='42501';
   END IF;
   RETURN jsonb_build_object('requestId',operation,'status','RECORDED');
 END IF;
 PERFORM iam.identity_validate_change(actor,action_code,target,p,policy_id,manifest);
 INSERT INTO iam.access_change_requests(id,requester_id,action,target_id,payload,policy_version_id,manifest_id,correlation_id)
 VALUES(operation,actor,action_code,target,p,policy_id,manifest,correlation);
 RETURN jsonb_build_object('requestId',operation,'status','PENDING_REVIEW');
END $$;

CREATE FUNCTION iam.identity_approve_change(operation uuid,correlation uuid) RETURNS jsonb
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
   IF NOT iam.identity_principal_can(actor,'iam.grants.manage','JURISDICTION',(request.payload->>'jurisdictionId')::uuid)
      AND NOT iam.identity_principal_can(actor,'iam.users.manage','ADMINISTRATION',NULL) THEN
     RAISE EXCEPTION 'Current result access denied' USING ERRCODE='42501';
   END IF;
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
   UPDATE iam.users SET state=CASE request.action WHEN 'DISABLE_USER' THEN 'DISABLED' ELSE 'ACTIVE' END WHERE id=request.target_id;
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

CREATE FUNCTION iam.identity_capabilities() RETURNS jsonb LANGUAGE sql
SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT COALESCE(jsonb_agg(jsonb_build_object('grantId',g.id,'permission',p.code,'scope',v.scope_kind,
   'jurisdictionId',v.jurisdiction_id,'expiresAt',v.valid_until) ORDER BY p.code,g.id),'[]'::jsonb)
 FROM iam.grants g JOIN iam.grant_versions v ON v.id=g.current_version_id AND v.grant_id=g.id
 JOIN iam.permissions p ON p.id=v.permission_id
 WHERE g.user_id=foundation.current_principal() AND v.state='ACTIVE'
 AND v.valid_from<=clock_timestamp() AND v.valid_until>clock_timestamp()
 AND iam.identity_policy_valid(v.policy_version_id)
$$;

CREATE FUNCTION iam.identity_claim_revocation(worker uuid) RETURNS jsonb LANGUAGE plpgsql
SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE job ops.jobs%ROWTYPE; target uuid; issuer text; subject text;
BEGIN
 SELECT * INTO job FROM ops.jobs WHERE consumer_code='keycloak-session-revoker'
 AND job_kind='IAM_REVOKE_SESSIONS' AND next_attempt_at<=clock_timestamp()
 AND (state IN ('PENDING','RETRY_REQUIRED') OR (state='LEASED' AND lease_until<clock_timestamp()))
 ORDER BY next_attempt_at,id LIMIT 1 FOR UPDATE SKIP LOCKED;
 IF NOT FOUND THEN RETURN NULL; END IF;
 UPDATE ops.jobs SET state='LEASED',lease_owner_ref=worker::text,lease_generation=lease_generation+1,
 lease_until=clock_timestamp()+interval '30 seconds',attempt_count=attempt_count+1,updated_at=clock_timestamp()
 WHERE id=job.id RETURNING * INTO job;
 SELECT aggregate_id INTO target FROM ops.domain_events WHERE id=job.domain_event_id;
 SELECT u.issuer,u.subject INTO issuer,subject FROM iam.users u WHERE id=target;
 RETURN jsonb_build_object('jobId',job.id,'generation',job.lease_generation::text,
   'issuer',issuer,'subject',subject);
END $$;

CREATE FUNCTION iam.identity_finish_revocation(job_id uuid,generation bigint,worker uuid,outcome text)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 IF outcome NOT IN ('SUCCEEDED','RETRY_REQUIRED','RECONCILIATION_REQUIRED') THEN
   RAISE EXCEPTION 'Invalid reconciliation outcome' USING ERRCODE='22023';
 END IF;
 UPDATE ops.jobs SET state=outcome,lease_owner_ref=NULL,lease_until=NULL,
 next_attempt_at=clock_timestamp()+interval '60 seconds',
 safe_error_code=CASE outcome WHEN 'SUCCEEDED' THEN NULL ELSE 'IAM_SESSION_REVOCATION_PENDING' END,
 updated_at=clock_timestamp()
 WHERE id=job_id AND consumer_code='keycloak-session-revoker' AND state='LEASED'
 AND lease_generation=generation AND lease_owner_ref=worker::text AND lease_until>clock_timestamp();
 RETURN FOUND;
END $$;

-- Transfer only these new helpers to the narrowly privileged NOLOGIN role.
DO $$ DECLARE f record; BEGIN
 FOR f IN SELECT p.oid::regprocedure AS signature FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
 WHERE n.nspname='iam' AND p.proname LIKE 'identity_%' LOOP
   EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC',f.signature);
 END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION iam.identity_request_change(uuid,text,uuid,jsonb,uuid,uuid,uuid),
 iam.identity_approve_change(uuid,uuid),iam.identity_capabilities() TO dlrbvp_api;
GRANT USAGE ON SCHEMA iam TO dlrbvp_worker;
GRANT EXECUTE ON FUNCTION iam.identity_claim_revocation(uuid),
 iam.identity_finish_revocation(uuid,bigint,uuid,text) TO dlrbvp_worker;
GRANT CREATE ON SCHEMA iam TO dlrbvp_identity;
DO $$ DECLARE f record; BEGIN
 FOR f IN SELECT p.oid::regprocedure AS signature FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
 WHERE n.nspname='iam' AND p.proname LIKE 'identity_%' LOOP
   EXECUTE format('ALTER FUNCTION %s OWNER TO dlrbvp_identity',f.signature);
 END LOOP;
END $$;
REVOKE CREATE ON SCHEMA iam FROM dlrbvp_identity;
