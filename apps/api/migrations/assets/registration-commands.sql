CREATE FUNCTION workflow.registration_mutate(operation uuid,action_code text,target uuid,p jsonb,manifest uuid,correlation uuid)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE actor uuid; c workflow.cases; r workflow.registration_cases; parcel registry.parcels; prior workflow.registration_commands;
 profile workflow.registration_profiles; version workflow.application_versions; scope_id uuid; policy uuid; target_parcel uuid;
 applicant uuid; reviewer uuid; person uuid; people uuid[]; permitted text[]; next_state text; next_version bigint;
 details jsonb; version_new uuid; event uuid; audit uuid:=gen_random_uuid(); sequence_no bigint; previous_digest bytea;
 result jsonb; decision uuid; survey uuid; survey_version uuid; proposal uuid; review_new uuid;
 notice uuid; objection uuid; obj workflow.objections; now_observed timestamptz; g public.geometry; observed_case_version bigint;
BEGIN
 actor:=foundation.current_principal(); PERFORM iam.identity_require_assurance();
 IF current_setting('transaction_isolation')<>'read committed' THEN RAISE EXCEPTION 'Fresh command snapshots required' USING ERRCODE='25000'; END IF;
 IF operation IS NULL OR target IS NULL OR manifest IS NULL OR correlation IS NULL OR action_code IS NULL
  OR jsonb_typeof(p) IS DISTINCT FROM 'object' OR octet_length(p::text)>16384
  OR jsonb_typeof(p->'expectedVersion') IS DISTINCT FROM 'string' OR (p->>'expectedVersion') !~ '^(0|[1-9][0-9]{0,18})$' THEN
  RAISE EXCEPTION 'Invalid application command' USING ERRCODE='22023'; END IF;
 permitted:=CASE action_code
  WHEN 'CREATE' THEN ARRAY['parcelId','applicantUserId','policyVersionId','expectedParcelVersion','details']
  WHEN 'REVISE' THEN ARRAY['details'] WHEN 'SUBMIT' THEN '{}'::text[]
  WHEN 'ASSIGN_REVIEWER' THEN ARRAY['reviewerId'] WHEN 'ASSIGN_SURVEY' THEN ARRAY['surveyorId']
  WHEN 'ACCEPT_SURVEY' THEN ARRAY['surveyVersionId','proposalId']
  WHEN 'VERIFY_DOCUMENTS' THEN '{}'::text[] WHEN 'PUBLISH_NOTICE' THEN ARRAY['documentVersionId']
  WHEN 'RECORD_OBJECTION' THEN ARRAY['partyId'] WHEN 'RESOLVE_OBJECTION' THEN ARRAY['objectionId','outcome']
  WHEN 'REQUEST_CORRECTION' THEN '{}'::text[] WHEN 'READY_FOR_APPROVAL' THEN '{}'::text[]
  WHEN 'APPROVE' THEN '{}'::text[] WHEN 'REGISTER' THEN '{}'::text[] WHEN 'REJECT' THEN '{}'::text[]
  WHEN 'WITHDRAW' THEN '{}'::text[] WHEN 'SUSPEND' THEN '{}'::text[] WHEN 'RESUME' THEN '{}'::text[] ELSE NULL END;
 IF permitted IS NULL OR p-(permitted||ARRAY['expectedVersion'])<>'{}'::jsonb THEN
  RAISE EXCEPTION 'Unknown action or fields' USING ERRCODE='22023'; END IF;
 -- Preflight authority before taking shared locks; repeat authorization after the locks.
 IF action_code='CREATE' THEN
  SELECT jurisdiction_id INTO scope_id FROM registry.parcels WHERE id=workflow.registration_uuid(p,'parcelId');
  IF scope_id IS NULL OR NOT iam.identity_principal_can(actor,'registration.intake','JURISDICTION',scope_id) THEN
   RAISE EXCEPTION 'Intake denied' USING ERRCODE='42501'; END IF;
 ELSE PERFORM workflow.registration_authorize(actor,target,action_code); END IF;
 IF action_code='REGISTER' THEN PERFORM pg_advisory_xact_lock(hashtextextended('dlrbvp:cadastral:accepted:v1',0)); END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('registration-command:'||actor::text||':'||operation::text,0));
 SELECT * INTO c FROM workflow.cases WHERE id=target;
 observed_case_version:=c.lock_version;
 SELECT * INTO r FROM workflow.registration_cases WHERE case_id=target;
 IF action_code='CREATE' THEN
  target_parcel:=workflow.registration_uuid(p,'parcelId'); applicant:=workflow.registration_uuid(p,'applicantUserId');
  policy:=workflow.registration_uuid(p,'policyVersionId');
 ELSE
  IF r.case_id IS NULL THEN RAISE EXCEPTION 'Application unavailable' USING ERRCODE='42501'; END IF;
  target_parcel:=r.parcel_id; applicant:=r.applicant_user_id; policy:=c.policy_version_id;
 END IF;
 IF action_code='ASSIGN_REVIEWER' THEN reviewer:=workflow.registration_uuid(p,'reviewerId');
 ELSIF action_code='ASSIGN_SURVEY' THEN reviewer:=workflow.registration_uuid(p,'surveyorId'); END IF;
 -- Discover the full principal set before parcel/case locks; all reassignment commands share this order.
 SELECT array_agg(id ORDER BY id) INTO people FROM (
  SELECT unnest(ARRAY[actor,applicant,reviewer,c.prepared_by,r.reviewer_id]) AS id
  UNION SELECT submitted_by FROM workflow.application_versions WHERE application_id=target
  UNION SELECT actor_id FROM workflow.registration_reviews WHERE case_id=target
  UNION SELECT assigned_user_id FROM field.surveys WHERE case_id=target
  UNION SELECT approver_id FROM workflow.decisions WHERE case_id=target
  UNION SELECT verified_by FROM workflow.external_checks WHERE case_id=target
 ) principals WHERE id IS NOT NULL;
 PERFORM id FROM iam.users WHERE id=ANY(people) ORDER BY id FOR UPDATE;
 SELECT * INTO parcel FROM registry.parcels WHERE id=target_parcel FOR UPDATE;
 IF parcel.id IS NULL THEN RAISE EXCEPTION 'Application unavailable' USING ERRCODE='42501'; END IF;
 scope_id:=parcel.jurisdiction_id;
 SELECT * INTO c FROM workflow.cases WHERE id=target FOR UPDATE;
 IF c.lock_version IS DISTINCT FROM observed_case_version THEN
  RAISE EXCEPTION 'Coordination participants changed; retry from a fresh snapshot' USING ERRCODE='40001'; END IF;
 SELECT * INTO r FROM workflow.registration_cases WHERE case_id=target;
 PERFORM id FROM field.surveys WHERE case_id=target ORDER BY id FOR UPDATE;
 PERFORM iam.identity_require_assurance();
 SELECT * INTO prior FROM workflow.registration_commands WHERE principal_id=actor AND operation_id=operation;
 IF FOUND THEN
  IF prior.case_id<>target OR prior.action<>action_code OR prior.payload<>p OR prior.manifest_id<>manifest THEN
   RAISE EXCEPTION 'Operation content differs' USING ERRCODE='23505'; END IF;
  PERFORM workflow.registration_authorize(actor,target,action_code);
  IF NOT iam.identity_policy_valid(c.policy_version_id) THEN RAISE EXCEPTION 'Policy inactive' USING ERRCODE='42501'; END IF;
  RETURN prior.result;
 END IF;
 IF NOT iam.identity_policy_valid(policy) OR NOT EXISTS(SELECT 1 FROM workflow.policy_versions WHERE id=policy
  AND (scope_jurisdiction_id IS NULL OR scope_jurisdiction_id=scope_id)) THEN
  RAISE EXCEPTION 'Current applicable policy required' USING ERRCODE='42501'; END IF;
 IF action_code='CREATE' THEN
  IF NOT iam.identity_principal_can(actor,'registration.intake','JURISDICTION',scope_id) THEN
   RAISE EXCEPTION 'Intake denied' USING ERRCODE='42501'; END IF;
 ELSE
  PERFORM workflow.registration_authorize(actor,target,action_code);
  IF c.lock_version<>(p->>'expectedVersion')::bigint OR c.jurisdiction_id<>scope_id
   OR c.state_code IN ('REGISTERED','REJECTED','CANCELLED') OR (c.state_code='SUSPENDED' AND action_code<>'RESUME') THEN
   RAISE EXCEPTION 'Application state or version changed' USING ERRCODE='40001'; END IF;
  SELECT * INTO version FROM workflow.application_versions WHERE id=(SELECT current_version_id FROM workflow.applications WHERE case_id=target);
 END IF;
 IF action_code NOT IN ('CREATE','REVISE','WITHDRAW') THEN profile:=workflow.registration_profile(policy,scope_id); END IF;
 PERFORM workflow.registration_manifest(manifest,profile.freshness_seconds);
 next_state:=c.state_code;

 IF action_code='CREATE' THEN
  IF p->>'expectedVersion'<>'0' OR jsonb_typeof(p->'expectedParcelVersion') IS DISTINCT FROM 'string'
   OR (p->>'expectedParcelVersion') !~ '^[1-9][0-9]{0,18}$' OR parcel.lock_version<>(p->>'expectedParcelVersion')::bigint
   OR parcel.record_state<>'PROVISIONAL' OR parcel.current_draft_id IS NULL OR parcel.current_boundary_id IS NOT NULL
   OR parcel.official_number IS NOT NULL OR parcel.registered_decision_id IS NOT NULL
   OR EXISTS(SELECT 1 FROM workflow.registration_cases WHERE parcel_id=parcel.id AND active)
   OR EXISTS(SELECT 1 FROM registry.land_rights WHERE parcel_id=parcel.id)
   OR EXISTS(SELECT 1 FROM registry.restrictions WHERE parcel_id=parcel.id)
   OR EXISTS(SELECT 1 FROM field.surveys WHERE parcel_id=parcel.id)
   OR EXISTS(SELECT 1 FROM registry.certificates WHERE parcel_id=parcel.id)
   OR EXISTS(SELECT 1 FROM gis.boundary_versions WHERE parcel_id=parcel.id) THEN
   RAISE EXCEPTION 'Parcel cannot enter this registration' USING ERRCODE='40001'; END IF;
  SELECT person_id INTO person FROM iam.users WHERE id=applicant AND state='ACTIVE' AND principal_kind='HUMAN';
  IF person IS NULL OR NOT EXISTS(SELECT 1 FROM party.persons WHERE party_id=person) THEN
   RAISE EXCEPTION 'Attributed applicant required' USING ERRCODE='23514'; END IF;
  details:=p->'details'; PERFORM workflow.registration_rights(details,profile,false);
  INSERT INTO workflow.cases(id,kind,jurisdiction_id,policy_version_id,state_code,lock_version,prepared_by)
   VALUES(target,'REGISTRATION',scope_id,policy,'DRAFT',1,actor);
  INSERT INTO workflow.applications(case_id,reference,applicant_party_id) VALUES(target,'APP-SYNTHETIC-'||target::text,person);
  INSERT INTO workflow.registration_cases(case_id,parcel_id,applicant_user_id,intake_draft_id) VALUES(target,parcel.id,applicant,parcel.current_draft_id);
  next_state:='DRAFT';
 ELSIF action_code IN ('REVISE','SUBMIT') THEN
  IF (action_code='REVISE' AND c.state_code NOT IN ('DRAFT','CORRECTION_REQUIRED')) OR (action_code='SUBMIT' AND c.state_code<>'DRAFT') THEN
   RAISE EXCEPTION 'Submission transition unavailable' USING ERRCODE='40001'; END IF;
  details:=CASE action_code WHEN 'REVISE' THEN p->'details' ELSE (SELECT s.details FROM workflow.registration_submissions s WHERE application_version_id=version.id) END;
  PERFORM workflow.registration_rights(details,profile,action_code='SUBMIT');
  next_state:=CASE action_code WHEN 'SUBMIT' THEN 'SUBMITTED' ELSE 'DRAFT' END;
  UPDATE workflow.registration_cases SET survey_id=NULL,survey_review_id=NULL,document_review_id=NULL,approval_id=NULL,approved_submission_id=NULL,notice_id=NULL WHERE case_id=target;
 ELSIF action_code='ASSIGN_REVIEWER' THEN
  IF c.state_code NOT IN ('SUBMITTED','UNDER_REVIEW','SURVEY_REQUIRED','SURVEY_COMPLETED','DOCUMENT_VERIFICATION','CORRECTION_REQUIRED')
   OR NOT iam.identity_principal_can(reviewer,'registration.review','JURISDICTION',scope_id) THEN
   RAISE EXCEPTION 'Reviewer assignment unavailable' USING ERRCODE='40001'; END IF;
  PERFORM workflow.registration_independent(reviewer,target,false);
  UPDATE workflow.tasks SET state='REASSIGNED',updated_at=clock_timestamp() WHERE case_id=target AND action_code='REGISTRATION_REVIEW' AND state='OPEN';
  INSERT INTO workflow.tasks(id,case_id,assigned_user_id,action_code,state,assignment_version) VALUES(gen_random_uuid(),target,reviewer,'REGISTRATION_REVIEW','OPEN',c.lock_version+1);
  UPDATE workflow.registration_cases SET reviewer_id=reviewer,document_review_id=NULL,approval_id=NULL,approved_submission_id=NULL,notice_id=NULL WHERE case_id=target;
  next_state:='UNDER_REVIEW';
 ELSIF action_code='ASSIGN_SURVEY' THEN
  IF c.state_code NOT IN ('UNDER_REVIEW','SURVEY_REQUIRED','SURVEY_COMPLETED','DOCUMENT_VERIFICATION')
   OR NOT iam.identity_principal_can(reviewer,'survey.capture','JURISDICTION',scope_id) THEN
   RAISE EXCEPTION 'Survey assignment unavailable' USING ERRCODE='40001'; END IF;
  survey:=gen_random_uuid();
  INSERT INTO field.surveys(id,case_id,parcel_id,assigned_user_id,assignment_version,state) VALUES(survey,target,parcel.id,reviewer,1,'ASSIGNED');
  UPDATE workflow.registration_cases SET survey_id=survey,survey_review_id=NULL,document_review_id=NULL,approval_id=NULL,approved_submission_id=NULL,notice_id=NULL WHERE case_id=target;
  next_state:='SURVEY_REQUIRED';
 ELSIF action_code='ACCEPT_SURVEY' THEN
  IF c.state_code<>'SURVEY_REQUIRED' THEN RAISE EXCEPTION 'Survey review unavailable' USING ERRCODE='40001'; END IF;
  PERFORM workflow.registration_independent(actor,target,false);
  survey_version:=workflow.registration_uuid(p,'surveyVersionId'); proposal:=workflow.registration_uuid(p,'proposalId');
  g:=workflow.registration_survey(target,survey_version,proposal,profile); review_new:=gen_random_uuid();
  INSERT INTO workflow.registration_reviews(id,case_id,application_version_id,kind,actor_id,manifest_id,survey_version_id,proposal_id)
   VALUES(review_new,target,version.id,'SURVEY',actor,manifest,survey_version,proposal);
  UPDATE field.surveys SET state='ACCEPTED',accepted_version_id=survey_version,updated_at=clock_timestamp() WHERE id=r.survey_id;
  UPDATE workflow.registration_cases SET survey_review_id=review_new WHERE case_id=target;
  next_state:='SURVEY_COMPLETED';
 ELSIF action_code='VERIFY_DOCUMENTS' THEN
  IF c.state_code NOT IN ('UNDER_REVIEW','SURVEY_COMPLETED','DOCUMENT_VERIFICATION') OR r.survey_review_id IS NULL THEN
   RAISE EXCEPTION 'Document review unavailable' USING ERRCODE='40001'; END IF;
  PERFORM workflow.registration_independent(actor,target,false);
  PERFORM workflow.registration_manifest(version.manifest_id,profile.freshness_seconds);
  PERFORM workflow.registration_rights((SELECT s.details FROM workflow.registration_submissions s WHERE application_version_id=version.id),profile,true);
  review_new:=gen_random_uuid();
  INSERT INTO workflow.registration_reviews(id,case_id,application_version_id,kind,actor_id,manifest_id) VALUES(review_new,target,version.id,'DOCUMENTS',actor,manifest);
  UPDATE workflow.registration_cases SET document_review_id=review_new WHERE case_id=target;
  next_state:='DOCUMENT_VERIFICATION';
 ELSIF action_code='PUBLISH_NOTICE' THEN
  IF c.state_code<>'DOCUMENT_VERIFICATION' OR profile.notice_seconds=0 THEN RAISE EXCEPTION 'Notice transition unavailable' USING ERRCODE='40001'; END IF;
  PERFORM workflow.registration_complete(target,false);
  IF NOT EXISTS(SELECT 1 FROM evidence.manifest_items WHERE manifest_id=manifest AND document_version_id=workflow.registration_uuid(p,'documentVersionId')) THEN
   RAISE EXCEPTION 'Published document not in evidence' USING ERRCODE='23514'; END IF;
  notice:=gen_random_uuid(); now_observed:=clock_timestamp();
  INSERT INTO workflow.public_notices(id,case_id,approved_document_version_id,publication_manifest_id,opens_at,closes_at,policy_version_id)
   VALUES(notice,target,(p->>'documentVersionId')::uuid,manifest,now_observed,now_observed+make_interval(secs=>profile.notice_seconds),policy);
  UPDATE workflow.registration_cases SET notice_id=notice WHERE case_id=target; next_state:='PUBLIC_NOTICE';
 ELSIF action_code='RECORD_OBJECTION' THEN
  IF c.state_code NOT IN ('PUBLIC_NOTICE','OBJECTION_RECEIVED','AWAITING_APPROVAL','APPROVED') THEN RAISE EXCEPTION 'Objection intake unavailable' USING ERRCODE='40001'; END IF;
  objection:=gen_random_uuid();
  INSERT INTO workflow.objections(id,case_id,notice_id,party_id,manifest_id,received_at,received_by,application_version_id)
   VALUES(objection,target,r.notice_id,workflow.registration_uuid(p,'partyId'),manifest,clock_timestamp(),actor,version.id);
  UPDATE workflow.registration_cases SET approval_id=NULL,approved_submission_id=NULL WHERE case_id=target;
  next_state:='OBJECTION_RECEIVED';
 ELSIF action_code='RESOLVE_OBJECTION' THEN
  objection:=workflow.registration_uuid(p,'objectionId'); SELECT * INTO obj FROM workflow.objections WHERE id=objection AND case_id=target;
  IF c.state_code<>'OBJECTION_RECEIVED' OR obj.id IS NULL OR COALESCE(p->>'outcome','') NOT IN ('CLEARED','CORRECTION_REQUIRED')
   OR EXISTS(SELECT 1 FROM workflow.registration_objection_resolutions WHERE objection_id=objection) THEN RAISE EXCEPTION 'Objection resolution unavailable' USING ERRCODE='40001'; END IF;
  decision:=workflow.registration_decision(target,actor,'REGISTRATION_OBJECTION',CASE p->>'outcome' WHEN 'CLEARED' THEN 'RELEASE' ELSE 'CORRECTION_REQUIRED' END,manifest);
  INSERT INTO workflow.registration_objection_resolutions(objection_id,case_id,application_version_id,decision_id,outcome) VALUES(objection,target,version.id,decision,p->>'outcome');
  next_state:=CASE WHEN p->>'outcome'='CORRECTION_REQUIRED' THEN 'CORRECTION_REQUIRED'
   WHEN EXISTS(SELECT 1 FROM workflow.objections o WHERE o.case_id=target AND NOT EXISTS(SELECT 1 FROM workflow.registration_objection_resolutions res WHERE res.objection_id=o.id)) THEN 'OBJECTION_RECEIVED'
   WHEN profile.notice_seconds>0 THEN 'PUBLIC_NOTICE' ELSE 'DOCUMENT_VERIFICATION' END;
 ELSIF action_code='REQUEST_CORRECTION' THEN
  IF c.state_code NOT IN ('UNDER_REVIEW','SURVEY_REQUIRED','SURVEY_COMPLETED','DOCUMENT_VERIFICATION','PUBLIC_NOTICE','AWAITING_APPROVAL','APPROVED') THEN
   RAISE EXCEPTION 'Correction unavailable' USING ERRCODE='40001'; END IF;
  UPDATE workflow.registration_cases SET approval_id=NULL,approved_submission_id=NULL WHERE case_id=target; next_state:='CORRECTION_REQUIRED';
 ELSIF action_code='READY_FOR_APPROVAL' THEN
  IF c.state_code NOT IN ('DOCUMENT_VERIFICATION','PUBLIC_NOTICE') THEN RAISE EXCEPTION 'Readiness transition unavailable' USING ERRCODE='40001'; END IF;
  PERFORM workflow.registration_complete(target,true); next_state:='AWAITING_APPROVAL';
 ELSIF action_code='APPROVE' THEN
  IF c.state_code<>'AWAITING_APPROVAL' THEN RAISE EXCEPTION 'Approval unavailable' USING ERRCODE='40001'; END IF;
  PERFORM workflow.registration_complete(target,true);
  decision:=workflow.registration_decision(target,actor,'REGISTRATION_APPROVAL','APPROVE',manifest);
  UPDATE workflow.registration_cases SET approval_id=decision,approved_submission_id=version.id WHERE case_id=target; next_state:='APPROVED';
 ELSIF action_code='REGISTER' THEN
  IF c.state_code<>'APPROVED' THEN RAISE EXCEPTION 'Registration unavailable' USING ERRCODE='40001'; END IF;
  PERFORM workflow.registration_record(target,actor,manifest,correlation); next_state:='REGISTERED';
 ELSIF action_code='REJECT' THEN
  IF c.state_code IN ('DRAFT','SUSPENDED') THEN RAISE EXCEPTION 'Rejection unavailable' USING ERRCODE='40001'; END IF;
  PERFORM workflow.registration_decision(target,actor,'REGISTRATION_REJECTION','REJECT',manifest); next_state:='REJECTED';
 ELSIF action_code='WITHDRAW' THEN
  IF c.state_code='APPROVED' THEN RAISE EXCEPTION 'Approved case requires independent review' USING ERRCODE='40001'; END IF;
  next_state:='CANCELLED';
 ELSIF action_code='SUSPEND' THEN
  UPDATE workflow.registration_cases SET suspended_state=c.state_code,approval_id=NULL,approved_submission_id=NULL WHERE case_id=target; next_state:='SUSPENDED';
 ELSIF action_code='RESUME' THEN
  IF c.state_code<>'SUSPENDED' OR r.suspended_state IS NULL THEN RAISE EXCEPTION 'Resumption unavailable' USING ERRCODE='40001'; END IF;
  next_state:=CASE WHEN r.suspended_state IN ('DRAFT','SUBMITTED','CORRECTION_REQUIRED') THEN r.suspended_state ELSE 'UNDER_REVIEW' END;
  UPDATE workflow.registration_cases SET suspended_state=NULL,document_review_id=NULL,notice_id=NULL WHERE case_id=target;
 END IF;
 IF action_code IN ('CREATE','REVISE','SUBMIT') THEN
  version_new:=gen_random_uuid();
  INSERT INTO workflow.application_versions(id,application_id,revision,manifest_id,submitted_by,submitted_at,requested_tenure_type_id)
   VALUES(version_new,target,COALESCE(version.revision,0)+1,manifest,actor,CASE WHEN action_code='SUBMIT' THEN clock_timestamp() END,(details->'rights'->0->>'tenureTypeId')::uuid);
  INSERT INTO workflow.registration_submissions(application_version_id,case_id,details) VALUES(version_new,target,details);
  UPDATE workflow.applications SET current_version_id=version_new WHERE case_id=target;
 END IF;
 next_version:=CASE WHEN action_code='CREATE' THEN 1 ELSE c.lock_version+1 END;
 UPDATE workflow.cases SET state_code=next_state,lock_version=next_version,updated_at=clock_timestamp() WHERE id=target;
 IF next_state IN ('REGISTERED','REJECTED','CANCELLED') THEN
  UPDATE workflow.registration_cases SET active=false WHERE case_id=target;
  UPDATE workflow.tasks SET state=CASE WHEN next_state='REGISTERED' THEN 'COMPLETED' ELSE 'CANCELLED' END,updated_at=clock_timestamp() WHERE case_id=target AND state='OPEN';
 END IF;
 INSERT INTO workflow.case_events(id,case_id,sequence,from_state,to_state,action_code,actor_id,manifest_id,policy_version_id)
  VALUES(gen_random_uuid(),target,next_version,c.state_code,next_state,action_code,actor,manifest,policy);
 event:=workflow.registration_emit(CASE action_code WHEN 'SUBMIT' THEN 'ApplicationSubmitted' WHEN 'APPROVE' THEN 'ApplicationApproved' ELSE 'RegistrationCaseChanged' END,
  'Registration',target,next_version,actor,policy,manifest,correlation);
 result:=workflow.registration_summary(target);
 IF objection IS NOT NULL THEN result:=result||jsonb_build_object('objectionId',objection); END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('audit:registration',0));
 SELECT sequence+1,entry_digest INTO sequence_no,previous_digest FROM ops.audit_entries WHERE stream_ref='registration' ORDER BY sequence DESC LIMIT 1;
 INSERT INTO ops.audit_entries(id,stream_ref,sequence,actor_id,action_code,resource_kind,resource_id,correlation_id,private_manifest_id,previous_digest,entry_digest)
 VALUES(audit,'registration',COALESCE(sequence_no,1),actor,action_code,'Registration',target,correlation,manifest,previous_digest,
  public.digest(convert_to(jsonb_build_object('actor',actor,'operation',operation,'case',target,'action',action_code,'payload',p,
   'manifest',manifest,'result',result,'previous',encode(previous_digest,'hex'))::text,'UTF8'),'sha256'));
 INSERT INTO workflow.registration_commands(principal_id,operation_id,case_id,action,payload,manifest_id,result,audit_entry_id,event_id)
  VALUES(actor,operation,target,action_code,p,manifest,result,audit,event);
 RETURN result;
END $$;
