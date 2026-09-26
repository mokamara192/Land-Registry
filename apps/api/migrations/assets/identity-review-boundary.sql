ALTER TABLE iam.users ADD COLUMN session_cutoff_at timestamptz;
GRANT UPDATE(session_cutoff_at) ON iam.users TO dlrbvp_identity;
GRANT CREATE ON SCHEMA iam TO dlrbvp_identity;
GRANT CREATE ON SCHEMA foundation TO dlrbvp_guard;
SET ROLE dlrbvp_identity;

CREATE FUNCTION iam.identity_require_review_access(actor uuid,r iam.access_change_requests)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE capability text; scope_code text; jurisdiction uuid;
BEGIN
 capability:=CASE WHEN r.action IN ('GRANT_ROLE','REVOKE_GRANT')
   THEN 'iam.grants.manage' ELSE 'iam.users.manage' END;
 scope_code:='ADMINISTRATION'; jurisdiction:=NULL;
 IF r.action='GRANT_ROLE' THEN
   scope_code:=r.payload->>'scope'; jurisdiction:=(r.payload->>'jurisdictionId')::uuid;
 ELSIF r.action='REVOKE_GRANT' THEN
   SELECT v.scope_kind,v.jurisdiction_id INTO scope_code,jurisdiction
   FROM iam.grants g JOIN iam.grant_versions v ON v.id=g.current_version_id AND v.grant_id=g.id
   WHERE g.id=(r.payload->>'grantId')::uuid AND g.user_id=r.target_id;
 END IF;
 IF NOT iam.identity_principal_can(actor,capability,scope_code,jurisdiction)
    OR NOT iam.identity_policy_valid(r.policy_version_id) THEN
   RAISE EXCEPTION 'Current review access denied' USING ERRCODE='42501';
 END IF;
END $$;

CREATE FUNCTION iam.identity_review_change(operation uuid) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE actor uuid; r iam.access_change_requests%ROWTYPE; decision jsonb;
BEGIN
 PERFORM iam.identity_require_assurance(); actor:=foundation.current_principal();
 PERFORM id FROM iam.users WHERE id=actor FOR UPDATE;
 PERFORM iam.identity_require_assurance();
 SELECT * INTO r FROM iam.access_change_requests WHERE id=operation;
 IF NOT FOUND THEN RAISE EXCEPTION 'Change not available' USING ERRCODE='42501'; END IF;
 PERFORM iam.identity_require_review_access(actor,r);
 SELECT result INTO decision FROM iam.access_change_decisions WHERE request_id=operation;
 RETURN jsonb_build_object('requestId',r.id,'requesterId',r.requester_id,'action',r.action,
   'targetId',r.target_id,'payload',r.payload,'policyVersionId',r.policy_version_id,
   'manifestId',r.manifest_id,'createdAt',r.created_at,'expiresAt',r.created_at+interval '15 minutes',
   'result',decision);
END $$;
REVOKE ALL ON FUNCTION iam.identity_require_review_access(uuid,iam.access_change_requests),
 iam.identity_review_change(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION iam.identity_review_change(uuid) TO dlrbvp_api;
SET ROLE dlrbvp_owner;
