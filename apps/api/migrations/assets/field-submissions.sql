CREATE FUNCTION field.mobile_submit(action text,p jsonb) RETURNS jsonb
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
 FOR point IN SELECT value FROM jsonb_array_elements(m->'points') UNION ALL SELECT jsonb_build_object('observedAt',m->>'capturedFrom') LOOP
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
  SELECT check_kind,outcome INTO checked FROM evidence.document_checks WHERE document_version_id=attachment.final_version_id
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

CREATE FUNCTION field.mobile_delta(s field.surveys,device uuid,cursor_id uuid) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE actor uuid:=field.mobile_actor(); previous field.sync_cursors; next_id uuid:=gen_random_uuid(); policy uuid;
 watermark bigint:=0; changes jsonb; snapshot boolean:=cursor_id IS NULL; BEGIN
 policy:=(SELECT policy_version_id FROM workflow.cases WHERE id=s.case_id);
 IF cursor_id IS NOT NULL THEN
  SELECT * INTO previous FROM field.sync_cursors WHERE id=cursor_id AND user_id=actor AND device_id=device AND survey_id=s.id;
  IF NOT FOUND THEN RAISE EXCEPTION 'Cursor unavailable' USING ERRCODE='42501'; END IF;
  IF previous.assignment_version<>s.assignment_version OR previous.policy_version_id<>policy OR previous.expires_at<=clock_timestamp() THEN snapshot:=true;
  ELSE watermark:=previous.watermark; END IF;
 END IF;
 SELECT COALESCE(jsonb_agg(jsonb_build_object('sequence',change.sequence::text,'kind',change.change_kind,'receipt',mr.receipt) ORDER BY change.sequence),'[]') INTO changes
 FROM field.sync_changes change LEFT JOIN field.sync_operations op ON op.receipt_manifest_id=change.manifest_id AND op.principal_id=actor
 LEFT JOIN field.mobile_receipts mr ON mr.operation_id=op.id WHERE change.survey_id=s.id AND change.sequence>watermark AND change.sequence<=s.sync_sequence;
 INSERT INTO field.sync_cursors(id,user_id,device_id,survey_id,assignment_version,policy_version_id,watermark,expires_at)
 VALUES(next_id,actor,device,s.id,s.assignment_version,policy,s.sync_sequence,clock_timestamp()+interval '1 day');
 RETURN jsonb_build_object('cursor',next_id,'snapshotRequired',snapshot,'sequence',s.sync_sequence::text,'changes',changes,
  'submittedVersionId',s.submitted_version_id,'acceptedVersionId',s.accepted_version_id,'state',s.state);
END $$;

DO $$ DECLARE f record; BEGIN
 FOR f IN SELECT p.oid::regprocedure signature FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
 WHERE n.nspname='field' AND p.proname LIKE 'mobile%' LOOP EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC',f.signature); END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION field.mobile(text,text) TO dlrbvp_api;
SET ROLE dlrbvp_owner;
GRANT USAGE ON SCHEMA field TO dlrbvp_api;
REVOKE CREATE ON SCHEMA field FROM dlrbvp_field;
