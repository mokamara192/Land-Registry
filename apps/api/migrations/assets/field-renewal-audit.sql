GRANT UPDATE(expires_at) ON evidence.upload_sessions TO dlrbvp_field;
GRANT CREATE ON SCHEMA field TO dlrbvp_field;
SET ROLE dlrbvp_field;
CREATE OR REPLACE FUNCTION field.mobile(action text,raw text) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE actor uuid:=field.mobile_actor(); p jsonb:=raw::jsonb; s field.surveys; u evidence.upload_sessions;
 upload field.mobile_uploads; challenge field.mobile_challenges; profile field.mobile_profiles;
 device uuid; document uuid; manifest uuid; target uuid; policy uuid; info jsonb; previous jsonb;
 claims jsonb; key_bytes bytea; digest bytea; offset_no bigint; length_no bigint; allowed text[];
 result jsonb; c workflow.cases; BEGIN
 allowed:=CASE action
 WHEN 'ASSIGNMENTS' THEN ARRAY['after']::text[] WHEN 'CHALLENGE' THEN ARRAY['publicKey']
 WHEN 'CHALLENGE_READ' THEN ARRAY['challengeId']
 WHEN 'ENROLL' THEN ARRAY['challengeId','publicKey','object','correlationId']
 WHEN 'PREPARE' THEN ARRAY['surveyId','deviceId','assignmentVersion']
 WHEN 'GRANT' THEN ARRAY['surveyId','deviceId','assignmentVersion','claims','object','correlationId']
 WHEN 'UPLOAD_START' THEN ARRAY['fileId','sha256','byteLength','mediaType','purpose','deviceId','surveyId','assignmentVersion']
 WHEN 'UPLOAD_READ' THEN ARRAY['uploadId'] WHEN 'CHUNK' THEN ARRAY['uploadId','offset','object']
 WHEN 'UPLOAD_COMPLETE' THEN ARRAY['uploadId','object','correlationId']
 WHEN 'RECEIPT' THEN ARRAY['operationId']
 WHEN 'SUBMIT_PREPARE' THEN ARRAY['manifest','signatureSha256']
 WHEN 'SUBMIT' THEN ARRAY['manifest','signatureSha256','keySha256','objects','attachments','receiptBytes','receipt','correlationId']
 WHEN 'DELTA' THEN ARRAY['surveyId','deviceId','assignmentVersion','cursor'] ELSE NULL END;
 IF allowed IS NULL OR jsonb_typeof(p) IS DISTINCT FROM 'object' OR p-allowed<>'{}'::jsonb OR octet_length(raw)>2097152 THEN
  RAISE EXCEPTION 'Invalid field command' USING ERRCODE='22023'; END IF;
 IF action IN ('ENROLL','GRANT','CHUNK','UPLOAD_COMPLETE','SUBMIT') THEN PERFORM field.mobile_observation(action,raw); END IF;
 IF action='ASSIGNMENTS' THEN
  SELECT COALESCE(jsonb_agg(item ORDER BY item->>'surveyId'),'[]') INTO result FROM (
   SELECT jsonb_build_object('surveyId',survey_view.id,'caseId',survey_view.case_id,'parcelId',registration_view.parcel_id,'reference',a.reference,
   'assignmentVersion',survey_view.assignment_version::text,'policyVersionId',case_view.policy_version_id,'submittedVersionId',survey_view.submitted_version_id,
   'acceptedVersionId',survey_view.accepted_version_id,'state',survey_view.state,'version',case_view.lock_version::text) AS item
   FROM field.surveys survey_view JOIN workflow.cases case_view ON case_view.id=survey_view.case_id JOIN workflow.applications a ON a.case_id=case_view.id
   JOIN workflow.registration_cases registration_view ON registration_view.survey_id=survey_view.id AND registration_view.case_id=case_view.id JOIN field.mobile_profiles mp ON mp.policy_version_id=case_view.policy_version_id
   WHERE survey_view.assigned_user_id=actor AND ((p->>'after') IS NULL OR survey_view.id>(p->>'after')::uuid) AND registration_view.active AND case_view.state_code NOT IN ('REGISTERED','REJECTED','CANCELLED','SUSPENDED')
    AND iam.identity_policy_valid(case_view.policy_version_id) AND iam.identity_principal_can(actor,'survey.capture','JURISDICTION',case_view.jurisdiction_id)
   ORDER BY survey_view.id LIMIT 200) assigned;
  RETURN jsonb_build_object('assignments',result,'nextSurveyId',CASE WHEN jsonb_array_length(result)=200 THEN result->199->>'surveyId' ELSE NULL END);
 ELSIF action IN ('CHALLENGE','CHALLENGE_READ','ENROLL') THEN
  PERFORM id FROM iam.users WHERE id=actor FOR UPDATE;
  IF NOT EXISTS(SELECT 1 FROM field.surveys survey_view JOIN workflow.cases case_view ON case_view.id=survey_view.case_id
   JOIN workflow.registration_cases registration_view ON registration_view.survey_id=survey_view.id AND registration_view.active JOIN field.mobile_profiles mp ON mp.policy_version_id=case_view.policy_version_id
   WHERE survey_view.assigned_user_id=actor AND case_view.state_code NOT IN ('REGISTERED','REJECTED','CANCELLED','SUSPENDED')
   AND iam.identity_policy_valid(case_view.policy_version_id) AND iam.identity_principal_can(actor,'survey.capture','JURISDICTION',case_view.jurisdiction_id)) THEN
   RAISE EXCEPTION 'Assigned survey authority required' USING ERRCODE='42501'; END IF;
  IF action='CHALLENGE' THEN
   key_bytes:=decode(p->>'publicKey','base64');
   IF octet_length(key_bytes)<>32 THEN RAISE EXCEPTION 'Invalid public key' USING ERRCODE='22023'; END IF;
   IF (SELECT count(*) FROM field.mobile_challenges WHERE user_id=actor AND expires_at>clock_timestamp())>=10 THEN
    RAISE EXCEPTION 'Challenge capacity exceeded' USING ERRCODE='23514'; END IF;
   target:=gen_random_uuid();
   INSERT INTO field.mobile_challenges(id,user_id,public_key,challenge,expires_at)
   VALUES(target,actor,key_bytes,'SL-DLRBVP:ENROLL:v1:'||actor::text||':'||target::text||':'||encode(public.gen_random_bytes(32),'hex'),clock_timestamp()+interval '5 minutes') RETURNING * INTO challenge;
  ELSE
   SELECT * INTO challenge FROM field.mobile_challenges WHERE id=(p->>'challengeId')::uuid AND user_id=actor;
   IF NOT FOUND THEN RAISE EXCEPTION 'Challenge unavailable' USING ERRCODE='42501'; END IF;
  END IF;
  IF action='ENROLL' THEN
   IF challenge.public_key IS DISTINCT FROM decode(p->>'publicKey','base64') THEN RAISE EXCEPTION 'Key differs' USING ERRCODE='42501'; END IF;
   SELECT device_id INTO device FROM field.mobile_keys WHERE challenge_id=challenge.id;
   IF device IS NULL THEN
    IF challenge.expires_at<=clock_timestamp() THEN RAISE EXCEPTION 'Challenge expired' USING ERRCODE='42501'; END IF;
    document:=field.mobile_document(p->'object',actor); device:=challenge.id;
    INSERT INTO field.devices(id,user_id,public_key_evidence_id,state,key_version) VALUES(device,actor,document,'ACTIVE',1);
    INSERT INTO field.mobile_keys(device_id,challenge_id,public_key) VALUES(device,challenge.id,challenge.public_key);
    manifest:=field.mobile_manifest(document,'SL-DLRBVP_DEVICE_ENROLLMENT_V1');
    PERFORM field.mobile_audit(actor,action,device,manifest,(p->>'correlationId')::uuid);
   ELSIF NOT EXISTS(SELECT 1 FROM field.devices WHERE id=device AND user_id=actor AND state='ACTIVE') THEN
    RAISE EXCEPTION 'Device unavailable' USING ERRCODE='42501'; END IF;
   RETURN jsonb_build_object('deviceId',device,'keyVersion','1');
  END IF;
  RETURN jsonb_build_object('challengeId',challenge.id,'bytes',challenge.challenge,'expiresAt',challenge.expires_at,
    'publicKey',encode(challenge.public_key,'base64'));
 ELSIF action IN ('PREPARE','GRANT','UPLOAD_START','DELTA') THEN
  s:=field.mobile_scope((p->>'surveyId')::uuid,(p->>'deviceId')::uuid,(p->>'assignmentVersion')::bigint);
  SELECT * INTO c FROM workflow.cases WHERE id=s.case_id; policy:=c.policy_version_id;
  SELECT * INTO profile FROM field.mobile_profiles WHERE policy_version_id=policy;
  IF action='PREPARE' THEN
   RETURN jsonb_build_object('principalId',actor,'policyVersionId',policy,'offlineSeconds',profile.offline_seconds,
   'issuedAt',floor(extract(epoch FROM clock_timestamp()))::bigint,'submittedVersionId',s.submitted_version_id,
   'sequence',s.sync_sequence::text,'state',s.state,'publicKey',(SELECT encode(public_key,'base64') FROM field.mobile_keys WHERE device_id=(p->>'deviceId')::uuid));
  ELSIF action='GRANT' THEN
   claims:=p->'claims';
   IF claims->>'iss'<>'sl-dlrbvp-offline' OR claims->>'aud'<>'sl-dlrbvp-mobile-offline' OR (claims->>'sub')::uuid<>actor
    OR (claims->>'deviceId')::uuid<>(p->>'deviceId')::uuid OR (claims->>'surveyId')::uuid<>s.id
    OR (claims->>'assignmentVersion')::bigint<>s.assignment_version OR (claims->>'policyVersionId')::uuid<>policy
    OR NOT COALESCE(extract(epoch FROM clock_timestamp())-(claims->>'iat')::bigint BETWEEN 0 AND 60,false)
    OR (claims->>'exp')::bigint-(claims->>'iat')::bigint<>profile.offline_seconds THEN
    RAISE EXCEPTION 'Grant scope differs' USING ERRCODE='42501'; END IF;
   document:=field.mobile_document(p->'object',actor); manifest:=field.mobile_manifest(document,'SL-DLRBVP_OFFLINE_GRANT_V1');
   INSERT INTO field.offline_grants(id,device_id,user_id,survey_id,assignment_version,policy_version_id,issued_at,expires_at,signed_manifest_id)
   VALUES((claims->>'jti')::uuid,(p->>'deviceId')::uuid,actor,s.id,s.assignment_version,policy,to_timestamp((claims->>'iat')::bigint),to_timestamp((claims->>'exp')::bigint),manifest);
   PERFORM field.mobile_audit(actor,action,s.id,manifest,(p->>'correlationId')::uuid);
   RETURN jsonb_build_object('grantId',claims->>'jti');
  ELSIF action='DELTA' THEN
   RETURN field.mobile_delta(s,(p->>'deviceId')::uuid,(p->>'cursor')::uuid);
  END IF;
  IF p->>'mediaType' NOT IN ('image/jpeg','image/png','application/pdf') OR p->>'purpose' NOT IN ('PHOTO','SURVEY_PLAN')
   OR NOT COALESCE((p->>'byteLength')::bigint BETWEEN 1 AND 10485760,false) OR NOT COALESCE(p->>'sha256' ~ '^[a-f0-9]{64}$',false) THEN
   RAISE EXCEPTION 'Invalid upload' USING ERRCODE='22023'; END IF;
  SELECT * INTO upload FROM field.mobile_uploads WHERE principal_id=actor AND device_id=(p->>'deviceId')::uuid AND survey_id=s.id AND file_id=(p->>'fileId')::uuid;
  IF FOUND THEN
   SELECT * INTO u FROM evidence.upload_sessions WHERE id=upload.upload_id;
   IF u.expected_length<>(p->>'byteLength')::bigint OR u.expected_sha256<>decode(p->>'sha256','hex') OR upload.media_type<>p->>'mediaType'
    OR upload.purpose<>p->>'purpose' OR upload.assignment_version<>s.assignment_version THEN RAISE EXCEPTION 'Upload content differs' USING ERRCODE='23505'; END IF;
   IF u.expires_at<=clock_timestamp() AND u.state IN ('UPLOADING','QUARANTINED','VALIDATING') THEN
    UPDATE evidence.upload_sessions SET expires_at=clock_timestamp()+interval '7 days',updated_at=clock_timestamp() WHERE id=u.id;
    SELECT em.id INTO manifest FROM evidence.manifests em JOIN field.devices enrolled ON enrolled.public_key_evidence_id=em.manifest_document_version_id WHERE enrolled.id=upload.device_id AND em.schema_code='SL-DLRBVP_DEVICE_ENROLLMENT_V1';
    PERFORM field.mobile_audit(actor,'UPLOAD_LEASE_RENEWED',s.id,manifest,gen_random_uuid());
   END IF;
   RETURN field.mobile_upload_status(u.id);
  END IF;
  IF (SELECT count(*) FROM field.mobile_uploads m JOIN evidence.upload_sessions e ON e.id=m.upload_id
   WHERE m.survey_id=s.id AND e.state<>'FINALIZED')>=40 THEN RAISE EXCEPTION 'Upload capacity exceeded' USING ERRCODE='23514'; END IF;
  target:=gen_random_uuid(); document:=gen_random_uuid();
  INSERT INTO evidence.documents(id,classification,created_by) VALUES(document,'PRIVATE',actor);
  INSERT INTO evidence.upload_sessions(id,document_id,principal_id,client_operation_id,staging_locator_ref,state,expected_length,expected_sha256,expires_at)
  VALUES(target,document,actor,(p->>'fileId')::uuid,'field:'||target::text,'UPLOADING',(p->>'byteLength')::bigint,decode(p->>'sha256','hex'),clock_timestamp()+interval '7 days');
  INSERT INTO field.mobile_uploads(upload_id,principal_id,device_id,survey_id,assignment_version,policy_version_id,file_id,media_type,purpose)
  VALUES(target,actor,(p->>'deviceId')::uuid,s.id,s.assignment_version,policy,(p->>'fileId')::uuid,p->>'mediaType',p->>'purpose');
  RETURN field.mobile_upload_status(target);
 ELSIF action IN ('UPLOAD_READ','CHUNK','UPLOAD_COMPLETE') THEN
  SELECT * INTO upload FROM field.mobile_uploads WHERE upload_id=(p->>'uploadId')::uuid AND principal_id=actor;
  IF NOT FOUND THEN RAISE EXCEPTION 'Upload unavailable' USING ERRCODE='42501'; END IF;
  s:=field.mobile_scope(upload.survey_id,upload.device_id,upload.assignment_version);
  SELECT * INTO u FROM evidence.upload_sessions WHERE id=upload.upload_id FOR UPDATE;
  IF upload.policy_version_id IS DISTINCT FROM (SELECT policy_version_id FROM workflow.cases WHERE id=s.case_id) THEN RAISE EXCEPTION 'Policy changed' USING ERRCODE='42501'; END IF;
  IF action='UPLOAD_READ' THEN
   RETURN field.mobile_upload_status(u.id)||jsonb_build_object('sha256',encode(u.expected_sha256,'hex'),'byteLength',u.expected_length::text,'mediaType',upload.media_type,
    'object',field.mobile_object(u.final_version_id),'chunks',COALESCE((SELECT jsonb_agg(jsonb_build_object('offset',offset_bytes::text,'object',object_info) ORDER BY offset_bytes)
     FROM field.mobile_chunks WHERE upload_id=u.id),'[]'));
  END IF;
  IF action='UPLOAD_COMPLETE' AND u.state='FINALIZED' THEN RETURN field.mobile_upload_status(u.id); END IF;
  IF u.expires_at<=clock_timestamp() OR u.state NOT IN ('UPLOADING','QUARANTINED','VALIDATING') THEN RAISE EXCEPTION 'Upload lease unavailable' USING ERRCODE='23514'; END IF;
  info:=p->'object';
  IF action='CHUNK' THEN
   offset_no:=(p->>'offset')::bigint; length_no:=(info->>'byteLength')::bigint;
   SELECT object_info INTO previous FROM field.mobile_chunks WHERE upload_id=u.id AND offset_bytes=offset_no;
   IF FOUND THEN
    IF previous->>'sha256' IS DISTINCT FROM info->>'sha256' OR previous->>'byteLength' IS DISTINCT FROM info->>'byteLength' THEN RAISE EXCEPTION 'Chunk differs' USING ERRCODE='23505'; END IF;
    RETURN jsonb_build_object('completedLength',(offset_no+length_no)::text);
   END IF;
   IF offset_no<>u.completed_length OR length_no NOT BETWEEN 1 AND 262144 OR offset_no+length_no>u.expected_length THEN
    RAISE EXCEPTION 'Chunk offset differs' USING ERRCODE='40001'; END IF;
   INSERT INTO field.mobile_chunks(upload_id,offset_bytes,length_bytes,object_info) VALUES(u.id,offset_no,length_no,info);
   UPDATE evidence.upload_sessions SET completed_length=offset_no+length_no,state='QUARANTINED',updated_at=clock_timestamp() WHERE id=u.id;
   RETURN jsonb_build_object('completedLength',(offset_no+length_no)::text);
  END IF;
  IF u.completed_length<>u.expected_length OR decode(info->>'sha256','hex')<>u.expected_sha256
   OR (info->>'byteLength')::bigint<>u.expected_length OR info->>'mediaType'<>upload.media_type THEN RAISE EXCEPTION 'Evidence differs' USING ERRCODE='23514'; END IF;
  document:=field.mobile_document(info,actor,u.document_id);
  UPDATE evidence.upload_sessions SET state='FINALIZED',final_version_id=document,updated_at=clock_timestamp() WHERE id=u.id;
  manifest:=field.mobile_manifest(document,'SL-DLRBVP_UPLOAD_V1');
  PERFORM field.mobile_audit(actor,action,s.id,manifest,(p->>'correlationId')::uuid);
  RETURN field.mobile_upload_status(u.id);
 ELSIF action='RECEIPT' THEN
  SELECT * INTO s FROM field.surveys WHERE id=(SELECT survey_id FROM field.sync_operations WHERE principal_id=actor AND client_operation_id=(p->>'operationId')::uuid);
  IF NOT FOUND THEN RETURN NULL; END IF;
  device:=(SELECT device_id FROM field.sync_operations WHERE principal_id=actor AND client_operation_id=(p->>'operationId')::uuid);
  PERFORM field.mobile_scope(s.id,device,s.assignment_version);
  RETURN (SELECT mr.receipt FROM field.mobile_receipts mr JOIN field.sync_operations op ON op.id=mr.operation_id WHERE op.principal_id=actor AND op.client_operation_id=(p->>'operationId')::uuid);
 ELSIF action IN ('SUBMIT_PREPARE','SUBMIT') THEN RETURN field.mobile_submit(action,p);
 END IF;
 RAISE EXCEPTION 'Unsupported command' USING ERRCODE='22023';
END $$;

SET ROLE dlrbvp_owner;
REVOKE CREATE ON SCHEMA field FROM dlrbvp_field;
