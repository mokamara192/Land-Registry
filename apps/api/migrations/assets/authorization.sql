-- Only the guard role can read authentication material across row boundaries.
GRANT USAGE ON SCHEMA foundation, iam, workflow TO dlrbvp_guard;
GRANT SELECT ON foundation.context_keys, iam.users, iam.grants, iam.grant_versions,
  iam.permissions, workflow.policy_versions, workflow.policy_activations TO dlrbvp_guard;
CREATE POLICY guard_context ON foundation.context_keys FOR SELECT TO dlrbvp_guard USING (true);
CREATE POLICY guard_users ON iam.users FOR SELECT TO dlrbvp_guard USING (true);
CREATE POLICY guard_grants ON iam.grants FOR SELECT TO dlrbvp_guard USING (true);
CREATE POLICY guard_grant_versions ON iam.grant_versions FOR SELECT TO dlrbvp_guard USING (true);
CREATE POLICY guard_permissions ON iam.permissions FOR SELECT TO dlrbvp_guard USING (true);
CREATE POLICY guard_policies ON workflow.policy_versions FOR SELECT TO dlrbvp_guard USING (true);
CREATE POLICY guard_activations ON workflow.policy_activations FOR SELECT TO dlrbvp_guard USING (true);

CREATE FUNCTION foundation.current_principal() RETURNS uuid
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
    WHERE issuer=payload->>'issuer' AND subject=payload->>'subject' AND state='ACTIVE';
  RETURN resolved;
EXCEPTION WHEN data_exception THEN RETURN NULL;
END $$;

CREATE FUNCTION foundation.bind_context(payload text, mac text) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE principal uuid;
BEGIN
  PERFORM set_config('dlrbvp.context',payload,true);
  PERFORM set_config('dlrbvp.context_mac',mac,true);
  principal := foundation.current_principal();
  IF principal IS NULL THEN RAISE EXCEPTION 'Inactive or invalid principal context' USING ERRCODE='28000'; END IF;
  RETURN principal;
END $$;

CREATE FUNCTION foundation.has_permission(action text, scope text, target uuid DEFAULT NULL)
RETURNS boolean LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
  SELECT EXISTS (
    SELECT 1 FROM iam.grants g
    JOIN iam.grant_versions v ON v.id=g.current_version_id AND v.grant_id=g.id
    JOIN iam.permissions p ON p.id=v.permission_id
    JOIN workflow.policy_versions policy ON policy.id=v.policy_version_id
    JOIN LATERAL (SELECT state FROM workflow.policy_activations a
      WHERE a.policy_version_id=policy.id AND a.effective_at<=clock_timestamp()
      ORDER BY a.sequence DESC LIMIT 1) activation ON activation.state='ENABLED'
    WHERE g.user_id=foundation.current_principal() AND p.code=action AND v.state='ACTIVE'
      AND v.valid_from<=clock_timestamp() AND v.valid_until>clock_timestamp()
      AND v.scope_kind=scope AND CASE scope
        WHEN 'ADMINISTRATION' THEN target IS NULL
        WHEN 'JURISDICTION' THEN v.jurisdiction_id=target
        WHEN 'PARCEL' THEN v.parcel_id=target
        WHEN 'CASE' THEN v.case_id=target
        WHEN 'PARTY' THEN v.party_id=target ELSE false END
      AND (policy.validation_status='VALIDATED' OR
        (policy.validation_status='SYNTHETIC_ONLY' AND EXISTS (
          SELECT 1 FROM foundation.context_keys k WHERE k.active
          AND k.key_id=current_setting('dlrbvp.context',true)::jsonb->>'key_id'
          AND k.environment_code IN ('development','test'))))
  )
$$;

REVOKE ALL ON FUNCTION foundation.current_principal(), foundation.bind_context(text,text),
  foundation.has_permission(text,text,uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION foundation.current_principal(), foundation.bind_context(text,text),
  foundation.has_permission(text,text,uuid) TO dlrbvp_api;
CREATE POLICY own_active_identity ON iam.users FOR SELECT TO dlrbvp_api
  USING (id=foundation.current_principal());
GRANT SELECT(id, issuer, subject, principal_kind, authorization_version) ON iam.users TO dlrbvp_api;
GRANT CREATE ON SCHEMA foundation TO dlrbvp_guard;
ALTER FUNCTION foundation.current_principal() OWNER TO dlrbvp_guard;
ALTER FUNCTION foundation.bind_context(text,text) OWNER TO dlrbvp_guard;
ALTER FUNCTION foundation.has_permission(text,text,uuid) OWNER TO dlrbvp_guard;
REVOKE CREATE ON SCHEMA foundation FROM dlrbvp_guard;

