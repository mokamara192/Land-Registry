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
    PERFORM field.mobile_audit(actor,'UPLOAD_LEASE_RENEWED',s.id,NULL,gen_random_uuid());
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

GRANT CREATE ON SCHEMA field TO dlrbvp_field;
SET ROLE dlrbvp_field;
CREATE OR REPLACE FUNCTION field.mobile_submit(action text,p jsonb) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE actor uuid:=field.mobile_actor(); m jsonb:=(p->>'manifest')::jsonb; s field.surveys; c workflow.cases;
 operation field.sync_operations; operation_new uuid:=gen_random_uuid(); payload_digest bytea; manifest_digest bytea;
 a jsonb; point jsonb; attachment record; members jsonb:='[]'; docs jsonb:='[]'; grant_id uuid; grant_row field.offline_grants;
 document uuid; signature_document uuid; receipt_document uuid; manifest uuid; receipt_manifest uuid; signature_id uuid:=gen_random_uuid();
 version_id uuid; proposed uuid; expected jsonb; outcome text; reason text; revision_no integer; ordinal_no integer:=0;
 first_point jsonb; geom public.geometry; info jsonb; current_manifest uuid; checked record; kind text; BEGIN
 s:=field.mobile_scope((m->>'surveyId')::uuid,(m->>'deviceId')::uuid,(m->>'assignmentVersion')::bigint);
 SELECT * INTO c FROM workflow.cases WHERE id=s.case_id;
 IF (m->>'principalId')::uuid IS DISTINCT FROM actor OR (m->>'policyVersionId')::uuid IS DISTINCT FROM c.policy_version_id
  OR m->>'keyVersion' IS DISTINCT FROM '1' OR m->>'schema' IS DISTINCT FROM 'SL-DLRBVP_SURVEY_V1'
  OR NOT COALESCE(p->>'signatureSha256' ~ '^[a-f0-9]{64}$',false) THEN RAISE EXCEPTION 'Submission binding differs' USING ERRCODE='42501'; END IF;
 manifest_digest:=public.digest(convert_to(p->>'manifest','UTF8'),'sha256');
 payload_digest:=public.digest(manifest_digest||decode(p->>'signatureSha256','hex'),'sha256');
 SELECT * INTO operation FROM field.sync_operations WHERE principal_id=actor AND client_operation_id=(m->>'operationId')::uuid;
 IF FOUND THEN
  IF operation.payload_sha256<>payload_digest OR operation.survey_id<>s.id OR operation.device_id<>(m->>'deviceId')::uuid THEN
   RAISE EXCEPTION 'Operation content differs' USING ERRCODE='23505'; END IF;
  RETURN jsonb_build_object('receipt',(SELECT receipt FROM field.mobile_receipts WHERE operation_id=operation.id));
 END IF;
 IF (m->>'baseVersionId')::uuid IS NOT NULL AND NOT EXISTS(SELECT 1 FROM field.survey_versions WHERE survey_id=s.id AND id=(m->>'baseVersionId')::uuid) THEN
  RAISE EXCEPTION 'Unknown base version' USING ERRCODE='22023'; END IF;
 IF jsonb_array_length(m->'offlineGrantIds') NOT BETWEEN 1 AND 64 OR jsonb_array_length(m->'points') NOT BETWEEN 4 AND 1000
  OR jsonb_array_length(m->'attachments')>20 OR (m->>'capturedUntil')::timestamptz>clock_timestamp()+interval '5 seconds' THEN
  RAISE EXCEPTION 'Capture bounds differ' USING ERRCODE='22023'; END IF;
 FOR grant_id IN SELECT value::uuid FROM jsonb_array_elements_text(m->'offlineGrantIds') LOOP
  SELECT * INTO grant_row FROM field.offline_grants WHERE id=grant_id AND user_id=actor AND device_id=(m->>'deviceId')::uuid
   AND survey_id=s.id AND assignment_version=s.assignment_version AND policy_version_id=c.policy_version_id;
  IF NOT FOUND THEN RAISE EXCEPTION 'Capture grant unavailable' USING ERRCODE='42501'; END IF;
 END LOOP;
 FOR point IN SELECT value FROM jsonb_array_elements(m->'points') UNION ALL SELECT jsonb_build_object('observedAt',m->>'capturedFrom') UNION ALL SELECT jsonb_build_object('observedAt',m->>'capturedUntil') LOOP
  IF NOT EXISTS(SELECT 1 FROM field.offline_grants g WHERE g.id IN (SELECT value::uuid FROM jsonb_array_elements_text(m->'offlineGrantIds'))
    AND (point->>'observedAt')::timestamptz>=g.issued_at AND (point->>'observedAt')::timestamptz<g.expires_at) THEN
   RAISE EXCEPTION 'Capture outside authorization interval' USING ERRCODE='42501'; END IF;
 END LOOP;
 FOR a IN SELECT value FROM jsonb_array_elements(m->'attachments') LOOP
  SELECT u.final_version_id,d.sha256,d.byte_length,mu.media_type,mu.purpose INTO attachment
  FROM field.mobile_uploads mu JOIN evidence.upload_sessions u ON u.id=mu.upload_id
  JOIN evidence.document_versions d ON d.id=u.final_version_id
  WHERE mu.principal_id=actor AND mu.device_id=(m->>'deviceId')::uuid AND mu.survey_id=s.id
   AND mu.assignment_version=s.assignment_version AND mu.policy_version_id=c.policy_version_id
   AND mu.file_id=(a->>'fileId')::uuid AND u.state='FINALIZED';
  IF NOT FOUND OR attachment.sha256<>decode(a->>'sha256','hex') OR attachment.byte_length<>(a->>'byteLength')::bigint
   OR attachment.media_type<>a->>'mediaType' OR attachment.purpose<>a->>'purpose' THEN RAISE EXCEPTION 'Finalized attachment required' USING ERRCODE='23514'; END IF;
  SELECT check_row.check_kind,check_row.outcome INTO checked FROM evidence.document_checks check_row WHERE document_version_id=attachment.final_version_id
   AND check_kind IN ('INCIDENT_HOLD','HOLD_RELEASE') ORDER BY observed_at DESC,created_at DESC,id DESC LIMIT 1;
  IF FOUND AND (checked.check_kind<>'HOLD_RELEASE' OR checked.outcome<>'RELEASED') THEN RAISE EXCEPTION 'Evidence held' USING ERRCODE='23514'; END IF;
  members:=members||jsonb_build_array(jsonb_build_object('documentVersionId',attachment.final_version_id,'purpose',attachment.purpose));
  docs:=docs||jsonb_build_array(jsonb_build_object('documentVersionId',attachment.final_version_id,'object',field.mobile_object(attachment.final_version_id)));
 END LOOP;
 outcome:='ACCEPTED';
 IF (m->>'baseVersionId')::uuid IS DISTINCT FROM s.submitted_version_id THEN outcome:='CONFLICT'; reason:='BASE_CHANGED';
 ELSIF s.state NOT IN ('ASSIGNED','IN_PROGRESS','CORRECTION_REQUIRED') THEN outcome:='CONFLICT'; reason:='REVIEW_STATE_CHANGED'; END IF;
 IF action='SUBMIT_PREPARE' THEN RETURN jsonb_build_object('receipt',NULL,'state',outcome,'reason',reason,'sequence',(s.sync_sequence+1)::text,
  'serverVersionId',s.submitted_version_id,'attachments',docs,'publicKey',(SELECT encode(public_key,'base64') FROM field.mobile_keys WHERE device_id=(m->>'deviceId')::uuid)); END IF;
 IF p->>'keySha256' IS DISTINCT FROM (SELECT encode(public.digest(public_key,'sha256'),'hex') FROM field.mobile_keys WHERE device_id=(m->>'deviceId')::uuid)
  OR decode(p->'objects'->'manifest'->>'sha256','hex') IS DISTINCT FROM manifest_digest
  OR (p->'receipt'->>'sequence')::bigint<>s.sync_sequence+1 THEN RAISE EXCEPTION 'Observed state changed' USING ERRCODE='40001'; END IF;
 version_id:=(p->'receipt'->>'versionId')::uuid;
 IF (outcome='ACCEPTED') IS DISTINCT FROM (version_id IS NOT NULL) THEN RAISE EXCEPTION 'Receipt outcome changed' USING ERRCODE='40001'; END IF;
 expected:=jsonb_build_object('operationId',m->>'operationId','surveyId',s.id,'state',outcome,'versionId',version_id,
  'serverVersionId',CASE WHEN outcome='ACCEPTED' THEN version_id ELSE s.submitted_version_id END,
  'sequence',(s.sync_sequence+1)::text,'reason',reason);
 IF expected IS DISTINCT FROM p->'receipt' OR expected IS DISTINCT FROM (p->>'receiptBytes')::jsonb
  OR encode(public.digest(convert_to(p->>'receiptBytes','UTF8'),'sha256'),'hex') IS DISTINCT FROM p->'objects'->'receipt'->>'sha256' THEN
  RAISE EXCEPTION 'Receipt differs from committed state' USING ERRCODE='40001'; END IF;
 IF jsonb_array_length(p->'attachments')<>jsonb_array_length(docs) THEN RAISE EXCEPTION 'Attachment observation set differs' USING ERRCODE='23514'; END IF;
 FOR a IN SELECT value FROM jsonb_array_elements(docs) LOOP
  SELECT value INTO info FROM jsonb_array_elements(p->'attachments') WHERE value->>'documentVersionId'=a->>'documentVersionId';
  IF info IS NULL OR info->>'sha256' IS DISTINCT FROM a->'object'->>'sha256'
   OR NOT COALESCE((info->>'checkedAt')::timestamptz BETWEEN clock_timestamp()-interval '60 seconds' AND clock_timestamp(),false) THEN
   RAISE EXCEPTION 'Current actual byte observation required' USING ERRCODE='23514'; END IF;
  FOREACH kind IN ARRAY ARRAY['MALWARE','TYPE','INTEGRITY','AVAILABILITY'] LOOP
   INSERT INTO evidence.document_checks(id,document_version_id,check_kind,outcome,tool_version,observed_at)
   VALUES(gen_random_uuid(),(a->>'documentVersionId')::uuid,kind,'PASS',info->>'checker',(info->>'checkedAt')::timestamptz);
  END LOOP;
 END LOOP;
 document:=field.mobile_document(p->'objects'->'manifest',actor);
 signature_document:=field.mobile_document(p->'objects'->'signature',actor);
 receipt_document:=field.mobile_document(p->'objects'->'receipt',actor);
 manifest:=field.mobile_manifest(document,'SL-DLRBVP_SURVEY_V1',members);
 receipt_manifest:=field.mobile_manifest(receipt_document,'SL-DLRBVP_SYNC_RECEIPT_V1');
 INSERT INTO evidence.signatures(id,manifest_id,signed_document_version_id,signature_evidence_version_id,signer_user_id,key_ref,algorithm_code,input_sha256,policy_version_id,claimed_signed_at,verified_at)
 VALUES(signature_id,manifest,document,signature_document,actor,(m->>'deviceId')||':1','Ed25519',manifest_digest,c.policy_version_id,(m->>'capturedUntil')::timestamptz,clock_timestamp());
 IF outcome='ACCEPTED' THEN
  SELECT COALESCE(max(revision),0)+1 INTO revision_no FROM field.survey_versions WHERE survey_id=s.id;
  INSERT INTO field.survey_versions(id,survey_id,revision,base_version_id,device_id,surveyed_by,assignment_version,manifest_id,signature_id,capture_started_at,capture_ended_at)
  VALUES(version_id,s.id,revision_no,(m->>'baseVersionId')::uuid,(m->>'deviceId')::uuid,actor,s.assignment_version,manifest,signature_id,(m->>'capturedFrom')::timestamptz,(m->>'capturedUntil')::timestamptz);
  FOR point IN SELECT value FROM jsonb_array_elements(m->'points') LOOP
   ordinal_no:=ordinal_no+1;
   INSERT INTO field.survey_points(id,survey_version_id,ordinal,source_x,source_y,source_z,source_crs_description,source_srid,axis_order,unit_code,vertical_datum,observed_at,horizontal_accuracy_m,instrument_method,source_manifest_id)
   VALUES(gen_random_uuid(),version_id,ordinal_no,(point->>'x')::numeric,(point->>'y')::numeric,(point->>'z')::numeric,point->>'sourceCrs',(point->>'sourceSrid')::integer,
    point->>'axes',point->>'unit',point->>'verticalDatum',(point->>'observedAt')::timestamptz,(point->>'accuracyM')::numeric,point->>'method',manifest);
  END LOOP;
  INSERT INTO field.survey_documents(survey_version_id,document_version_id,purpose_code)
   SELECT version_id,document_version_id,purpose_code FROM evidence.manifest_items WHERE manifest_id=manifest;
  PERFORM foundation.seal_collection('survey_points',version_id); PERFORM foundation.seal_collection('survey_documents',version_id);
  first_point:=m->'points'->0;
  IF first_point->>'sourceSrid' IS NOT NULL THEN
   SELECT public.ST_SetSRID(public.ST_MakePolygon(public.ST_MakeLine(array_agg(public.ST_MakePoint(source_x::double precision,source_y::double precision) ORDER BY ordinal))),
    (first_point->>'sourceSrid')::integer) INTO geom FROM field.survey_points WHERE survey_version_id=version_id;
  END IF;
  proposed:=gen_random_uuid();
  INSERT INTO gis.proposed_geometries(id,survey_version_id,source_geom,source_srid,validation_manifest_id)
  VALUES(proposed,version_id,geom,(first_point->>'sourceSrid')::integer,manifest);
  UPDATE field.surveys SET submitted_version_id=version_id,state='SUBMITTED',updated_at=clock_timestamp() WHERE id=s.id;
 END IF;
 INSERT INTO field.sync_operations(id,principal_id,client_operation_id,device_id,survey_id,payload_sha256,base_version_id,submitted_manifest_id,state,accepted_version_id,receipt_manifest_id)
 VALUES(operation_new,actor,(m->>'operationId')::uuid,(m->>'deviceId')::uuid,s.id,payload_digest,(m->>'baseVersionId')::uuid,manifest,outcome,version_id,receipt_manifest);
 IF outcome='CONFLICT' THEN
  SELECT manifest_id INTO current_manifest FROM field.survey_versions WHERE id=COALESCE(s.submitted_version_id,s.accepted_version_id);
  INSERT INTO field.sync_conflicts(id,operation_id,base_manifest_id,submitted_manifest_id,server_manifest_id)
  VALUES(gen_random_uuid(),operation_new,(SELECT manifest_id FROM field.survey_versions WHERE id=(m->>'baseVersionId')::uuid),manifest,COALESCE(current_manifest,receipt_manifest));
 END IF;
 INSERT INTO field.mobile_receipts(operation_id,receipt) VALUES(operation_new,expected);
 UPDATE field.surveys SET sync_sequence=sync_sequence+1,updated_at=clock_timestamp() WHERE id=s.id;
 INSERT INTO field.sync_changes(survey_id,sequence,change_kind,manifest_id) VALUES(s.id,s.sync_sequence+1,CASE WHEN outcome='CONFLICT' THEN 'CONFLICT' ELSE 'RECEIPT' END,receipt_manifest);
 PERFORM field.mobile_audit(actor,'SURVEY_'||outcome,s.id,manifest,(p->>'correlationId')::uuid);
 RETURN jsonb_build_object('receipt',expected);
END $$;

CREATE OR REPLACE FUNCTION field.mobile_delta(s field.surveys,device uuid,cursor_id uuid) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE actor uuid:=field.mobile_actor(); previous field.sync_cursors; next_id uuid:=gen_random_uuid(); policy uuid;
 watermark bigint:=0; page_end bigint; changes jsonb; snapshot boolean:=cursor_id IS NULL; BEGIN
 policy:=(SELECT policy_version_id FROM workflow.cases WHERE id=s.case_id);
 IF cursor_id IS NOT NULL THEN
  SELECT * INTO previous FROM field.sync_cursors WHERE id=cursor_id AND user_id=actor AND device_id=device AND survey_id=s.id;
  IF NOT FOUND THEN RAISE EXCEPTION 'Cursor unavailable' USING ERRCODE='42501'; END IF;
  IF previous.assignment_version<>s.assignment_version OR previous.policy_version_id<>policy OR previous.expires_at<=clock_timestamp() THEN snapshot:=true;
  ELSE watermark:=previous.watermark; END IF;
 END IF;
 page_end:=LEAST(s.sync_sequence,watermark+100);
 SELECT COALESCE(jsonb_agg(jsonb_build_object('sequence',change.sequence::text,'kind',change.change_kind,'receipt',mr.receipt) ORDER BY change.sequence),'[]') INTO changes
 FROM field.sync_changes change LEFT JOIN field.sync_operations op ON op.receipt_manifest_id=change.manifest_id AND op.principal_id=actor
 LEFT JOIN field.mobile_receipts mr ON mr.operation_id=op.id WHERE change.survey_id=s.id AND change.sequence>watermark AND change.sequence<=page_end;
 INSERT INTO field.sync_cursors(id,user_id,device_id,survey_id,assignment_version,policy_version_id,watermark,expires_at)
 VALUES(next_id,actor,device,s.id,s.assignment_version,policy,page_end,clock_timestamp()+interval '1 day');
 RETURN jsonb_build_object('cursor',next_id,'snapshotRequired',snapshot,'sequence',page_end::text,'hasMore',page_end<s.sync_sequence,'changes',changes,
  'submittedVersionId',s.submitted_version_id,'acceptedVersionId',s.accepted_version_id,'state',s.state);
END $$;

SET ROLE dlrbvp_owner;
REVOKE CREATE ON SCHEMA field FROM dlrbvp_field;
