CREATE FUNCTION field.mobile_actor() RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE actor uuid; BEGIN
 actor:=foundation.current_principal(); PERFORM iam.identity_require_assurance();
 IF actor IS NULL OR current_setting('transaction_isolation')<>'read committed' THEN
  RAISE EXCEPTION 'Current identity and fresh snapshots required' USING ERRCODE='42501'; END IF;
 RETURN actor;
END $$;

CREATE FUNCTION field.mobile_scope(target uuid,device uuid,assignment bigint) RETURNS field.surveys
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE actor uuid:=field.mobile_actor(); s field.surveys; c workflow.cases; r workflow.registration_cases;
 observed bigint; people uuid[]; BEGIN
 SELECT * INTO s FROM field.surveys WHERE id=target;
 SELECT * INTO c FROM workflow.cases WHERE id=s.case_id;
 SELECT * INTO r FROM workflow.registration_cases WHERE case_id=s.case_id;
 IF s.id IS NULL OR s.assigned_user_id<>actor OR r.survey_id IS DISTINCT FROM target
  OR NOT iam.identity_principal_can(actor,'survey.capture','JURISDICTION',c.jurisdiction_id) THEN
  RAISE EXCEPTION 'Assigned survey unavailable' USING ERRCODE='42501'; END IF;
 observed:=c.lock_version;
 SELECT array_agg(id ORDER BY id) INTO people FROM (
  SELECT unnest(ARRAY[actor,c.prepared_by,r.applicant_user_id,r.reviewer_id]) AS id
  UNION SELECT submitted_by FROM workflow.application_versions WHERE application_id=c.id
  UNION SELECT actor_id FROM workflow.registration_reviews WHERE case_id=c.id
  UNION SELECT assigned_user_id FROM field.surveys WHERE case_id=c.id
  UNION SELECT approver_id FROM workflow.decisions WHERE case_id=c.id
  UNION SELECT verified_by FROM workflow.external_checks WHERE case_id=c.id
 ) principals WHERE id IS NOT NULL;
 PERFORM id FROM iam.users WHERE id=ANY(people) ORDER BY id FOR UPDATE;
 PERFORM id FROM registry.parcels WHERE id=r.parcel_id FOR UPDATE;
 SELECT * INTO c FROM workflow.cases WHERE id=s.case_id FOR UPDATE;
 IF c.lock_version IS DISTINCT FROM observed THEN
  RAISE EXCEPTION 'Coordination participants changed' USING ERRCODE='40001'; END IF;
 PERFORM id FROM field.surveys WHERE case_id=c.id ORDER BY id FOR UPDATE;
 SELECT * INTO s FROM field.surveys WHERE id=target;
 SELECT * INTO r FROM workflow.registration_cases WHERE case_id=c.id;
 PERFORM iam.identity_require_assurance();
 IF s.assigned_user_id<>actor OR r.survey_id IS DISTINCT FROM target OR s.assignment_version<>assignment
  OR NOT r.active OR c.state_code IN ('SUSPENDED','REJECTED','CANCELLED','REGISTERED')
  OR NOT iam.identity_policy_valid(c.policy_version_id)
  OR NOT EXISTS(SELECT 1 FROM field.mobile_profiles WHERE policy_version_id=c.policy_version_id)
  OR NOT EXISTS(SELECT 1 FROM workflow.policy_versions WHERE id=c.policy_version_id AND validation_status='SYNTHETIC_ONLY')
  OR NOT iam.identity_principal_can(actor,'survey.capture','JURISDICTION',c.jurisdiction_id)
  OR (device IS NOT NULL AND NOT EXISTS(SELECT 1 FROM field.devices d JOIN field.mobile_keys k ON k.device_id=d.id
   WHERE d.id=device AND d.user_id=actor AND d.state='ACTIVE' AND d.key_version=1)) THEN
  RAISE EXCEPTION 'Current capture authority required' USING ERRCODE='42501'; END IF;
 RETURN s;
END $$;

CREATE FUNCTION field.mobile_observation(action text,raw text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE observed jsonb; BEGIN
 PERFORM field.mobile_actor();
 observed:=current_setting('dlrbvp.context',true)::jsonb->'fieldObservation';
 IF observed->>'action' IS DISTINCT FROM action OR observed->>'payloadSha256' IS DISTINCT FROM
  encode(public.digest(convert_to(raw,'UTF8'),'sha256'),'hex') THEN
  RAISE EXCEPTION 'Authenticated provider observation required' USING ERRCODE='42501'; END IF;
END $$;

CREATE FUNCTION field.mobile_document(info jsonb,actor uuid,parent uuid DEFAULT NULL) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE document uuid:=COALESCE(parent,gen_random_uuid()); version uuid:=gen_random_uuid(); kind text; BEGIN
 IF info-ARRAY['objectKey','objectVersion','bucket','sha256','byteLength','mediaType','checkedAt','checker']<>'{}'::jsonb
  OR NOT COALESCE(info->>'sha256' ~ '^[a-f0-9]{64}$',false)
  OR NOT COALESCE(info->>'objectKey' ~ '^field/[a-f0-9-]{36}$',false)
  OR NOT COALESCE(length(info->>'objectVersion') BETWEEN 1 AND 256,false)
  OR NOT COALESCE(length(info->>'bucket') BETWEEN 1 AND 128,false)
  OR NOT COALESCE((info->>'byteLength')::bigint BETWEEN 1 AND 10485760,false)
  OR NOT COALESCE((info->>'checkedAt')::timestamptz BETWEEN clock_timestamp()-interval '60 seconds' AND clock_timestamp(),false)
  OR NOT COALESCE(length(info->>'checker') BETWEEN 1 AND 200,false) THEN
  RAISE EXCEPTION 'Fresh bounded provider observation required' USING ERRCODE='23514'; END IF;
 IF parent IS NULL THEN INSERT INTO evidence.documents(id,classification,created_by) VALUES(document,'PRIVATE',actor);
 ELSIF NOT EXISTS(SELECT 1 FROM evidence.documents WHERE id=parent AND created_by=actor AND current_version_id IS NULL) THEN
  RAISE EXCEPTION 'Unused owned document required' USING ERRCODE='42501'; END IF;
 INSERT INTO evidence.document_versions(id,document_id,revision,provider_code,bucket_ref,object_key,object_version,byte_length,media_type,sha256,encryption_key_ref,finalized_by)
 VALUES(version,document,1,'FIELD_S3_DEV',info->>'bucket',info->>'objectKey',info->>'objectVersion',(info->>'byteLength')::bigint,
  info->>'mediaType',decode(info->>'sha256','hex'),'field-dev-envelope-v1',actor);
 FOREACH kind IN ARRAY ARRAY['MALWARE','TYPE','INTEGRITY','AVAILABILITY'] LOOP
  INSERT INTO evidence.document_checks(id,document_version_id,check_kind,outcome,tool_version,observed_at)
  VALUES(gen_random_uuid(),version,kind,'PASS',info->>'checker',(info->>'checkedAt')::timestamptz);
 END LOOP;
 UPDATE evidence.documents SET current_version_id=version WHERE id=document;
 RETURN version;
END $$;

CREATE FUNCTION field.mobile_manifest(document uuid,schema text,members jsonb DEFAULT '[]') RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE manifest uuid:=gen_random_uuid(); member jsonb; n integer:=1; BEGIN
 INSERT INTO evidence.manifests(id,manifest_document_version_id,schema_code,canonicalization_code,sha256,created_by)
 SELECT manifest,id,schema,'EXACT_UTF8_V1',sha256,finalized_by FROM evidence.document_versions WHERE id=document;
 INSERT INTO evidence.manifest_items(manifest_id,ordinal,document_version_id,purpose_code) VALUES(manifest,1,document,'SOURCE_MANIFEST');
 FOR member IN SELECT value FROM jsonb_array_elements(members) LOOP
  n:=n+1;
  INSERT INTO evidence.manifest_items(manifest_id,ordinal,document_version_id,purpose_code)
  VALUES(manifest,n,(member->>'documentVersionId')::uuid,member->>'purpose');
 END LOOP;
 PERFORM foundation.seal_collection('manifest_items',manifest);
 RETURN manifest;
END $$;

CREATE FUNCTION field.mobile_object(version uuid) RETURNS jsonb LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT jsonb_build_object('objectKey',object_key,'objectVersion',object_version,'bucket',bucket_ref,
 'sha256',encode(sha256,'hex'),'byteLength',byte_length::text,'mediaType',media_type)
 FROM evidence.document_versions WHERE id=version
$$;

CREATE FUNCTION field.mobile_upload_status(target uuid) RETURNS jsonb LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT jsonb_build_object('uploadId',id,'state',state,'completedLength',completed_length::text)
 FROM evidence.upload_sessions WHERE id=target
$$;

CREATE FUNCTION field.mobile_audit(actor uuid,action text,target uuid,manifest uuid,correlation uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE sequence_no bigint; previous bytea; BEGIN
 PERFORM pg_advisory_xact_lock(hashtextextended('audit:field',0));
 SELECT sequence+1,entry_digest INTO sequence_no,previous FROM ops.audit_entries WHERE stream_ref='field' ORDER BY sequence DESC LIMIT 1;
 INSERT INTO ops.audit_entries(id,stream_ref,sequence,actor_id,action_code,resource_kind,resource_id,correlation_id,private_manifest_id,previous_digest,entry_digest)
 VALUES(gen_random_uuid(),'field',COALESCE(sequence_no,1),actor,action,'Survey',target,correlation,manifest,previous,
 public.digest(convert_to(jsonb_build_object('actor',actor,'action',action,'target',target,'manifest',manifest,'previous',encode(previous,'hex'))::text,'UTF8'),'sha256'));
END $$;
