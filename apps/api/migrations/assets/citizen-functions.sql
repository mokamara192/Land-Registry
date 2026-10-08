-- Created as dlrbvp_citizen (SET ROLE in citizen-security.sql); every function is
-- self-scoped to the authenticated principal and discloses nothing about other parties.
CREATE FUNCTION citizen.applications(after_id uuid,page_size integer) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE actor uuid; rows jsonb; BEGIN
 IF page_size IS NULL OR page_size NOT BETWEEN 1 AND 50 THEN RAISE EXCEPTION 'Invalid page' USING ERRCODE='22023'; END IF;
 actor:=foundation.current_principal();
 IF actor IS NULL OR NOT EXISTS(SELECT 1 FROM iam.users u
  WHERE u.id=actor AND u.principal_kind='HUMAN' AND u.state='ACTIVE') THEN
  RAISE EXCEPTION 'Citizen access denied' USING ERRCODE='42501'; END IF;
 SELECT COALESCE(jsonb_agg(workflow.registration_summary(id) ORDER BY id),'[]') INTO rows FROM
  (SELECT c.id FROM workflow.cases c
   JOIN workflow.registration_cases r ON r.case_id=c.id
   JOIN workflow.applications a ON a.case_id=c.id
   WHERE EXISTS(SELECT 1 FROM iam.users u WHERE u.id=actor AND u.id=r.applicant_user_id
     AND u.person_id=a.applicant_party_id AND u.principal_kind='HUMAN' AND u.state='ACTIVE')
   AND (after_id IS NULL OR c.id>after_id) ORDER BY c.id LIMIT page_size+1) selected;
 RETURN jsonb_build_object('items',CASE WHEN jsonb_array_length(rows)>page_size THEN rows-page_size ELSE rows END,
  'hasMore',jsonb_array_length(rows)>page_size,
  'nextCursor',CASE WHEN jsonb_array_length(rows)>page_size THEN rows->(page_size-1)->>'caseId' END);
END $$;

CREATE FUNCTION citizen.properties(after_id uuid,page_size integer) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE actor uuid; person uuid; rows jsonb; BEGIN
 IF page_size IS NULL OR page_size NOT BETWEEN 1 AND 50 THEN RAISE EXCEPTION 'Invalid page' USING ERRCODE='22023'; END IF;
 actor:=foundation.current_principal();
 SELECT person_id INTO person FROM iam.users
  WHERE id=actor AND principal_kind='HUMAN' AND state='ACTIVE';
 IF person IS NULL THEN RAISE EXCEPTION 'Citizen access denied' USING ERRCODE='42501'; END IF;
 SELECT COALESCE(jsonb_agg(item ORDER BY entry),'[]') INTO rows FROM
  (SELECT oi.id AS entry, jsonb_build_object('entryId',oi.id,'parcelId',p.id,
    'officialNumber',p.official_number,'recordState',p.record_state,'rightId',lr.id,
    'rightKind',lr.right_kind,'interestModel',rv.interest_model,'tenureTypeId',rv.tenure_type_id,
    'tenureTypeLabel',rt.label,'capacityCode',oi.capacity_code,
    'fractionNumerator',oi.fraction_numerator::text,'fractionDenominator',oi.fraction_denominator::text,
    'legalEffect',CASE WHEN lr.operative_version_id IS NOT NULL THEN 'OPERATIVE' ELSE 'PENDING_EFFECT' END) AS item
   FROM registry.ownership_interests oi
   JOIN registry.right_versions rv ON rv.id=oi.right_version_id
   JOIN registry.land_rights lr ON lr.id=rv.right_id AND lr.record_head_id=rv.id
   JOIN registry.parcels p ON p.id=lr.parcel_id
   JOIN ref.tenure_types rt ON rt.id=rv.tenure_type_id
   WHERE oi.party_id=person AND (after_id IS NULL OR oi.id>after_id)
   ORDER BY oi.id LIMIT page_size+1) selected;
 RETURN jsonb_build_object('items',CASE WHEN jsonb_array_length(rows)>page_size THEN rows-page_size ELSE rows END,
  'hasMore',jsonb_array_length(rows)>page_size,
  'nextCursor',CASE WHEN jsonb_array_length(rows)>page_size THEN rows->(page_size-1)->>'entryId' END);
END $$;

CREATE FUNCTION citizen.certificates(after_id uuid,page_size integer) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE actor uuid; person uuid; rows jsonb; BEGIN
 IF page_size IS NULL OR page_size NOT BETWEEN 1 AND 50 THEN RAISE EXCEPTION 'Invalid page' USING ERRCODE='22023'; END IF;
 actor:=foundation.current_principal();
 SELECT person_id INTO person FROM iam.users
  WHERE id=actor AND principal_kind='HUMAN' AND state='ACTIVE';
 IF person IS NULL THEN RAISE EXCEPTION 'Citizen access denied' USING ERRCODE='42501'; END IF;
 SELECT COALESCE(jsonb_agg(item ORDER BY certificate_id),'[]') INTO rows FROM
  (SELECT c.id AS certificate_id, jsonb_build_object('certificateId',c.id,'caseId',c.case_id,
    'parcelId',c.parcel_id,'certificateNumber',c.official_number,'preparationState',c.preparation_state,
    'issuedAt',c.issued_at,'publishedAt',c.published_at,'lifecycleState',l.resulting_state,
    'verificationReference',c.verification_reference,'syntheticOnly',true) AS item
   FROM registry.certificates c
   LEFT JOIN registry.certificate_lifecycle_events l ON l.id=c.current_lifecycle_event_id
   WHERE EXISTS(SELECT 1 FROM registry.certificate_rights cr
     JOIN registry.ownership_interests oi ON oi.right_version_id=cr.right_version_id
     WHERE cr.certificate_id=c.id AND oi.party_id=person)
   AND (after_id IS NULL OR c.id>after_id)
   ORDER BY c.id LIMIT page_size+1) selected;
 RETURN jsonb_build_object('items',CASE WHEN jsonb_array_length(rows)>page_size THEN rows-page_size ELSE rows END,
  'hasMore',jsonb_array_length(rows)>page_size,
  'nextCursor',CASE WHEN jsonb_array_length(rows)>page_size THEN rows->(page_size-1)->>'certificateId' END);
END $$;

CREATE FUNCTION citizen.notifications(after_at timestamptz,after_id uuid,page_size integer) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE actor uuid; rows jsonb; has_more boolean:=false; next_cursor text:=NULL; BEGIN
 IF page_size IS NULL OR page_size NOT BETWEEN 1 AND 50 THEN RAISE EXCEPTION 'Invalid page' USING ERRCODE='22023'; END IF;
 IF (after_at IS NULL)<>(after_id IS NULL) THEN RAISE EXCEPTION 'Invalid page' USING ERRCODE='22023'; END IF;
 actor:=foundation.current_principal();
 IF actor IS NULL OR NOT EXISTS(SELECT 1 FROM iam.users u
  WHERE u.id=actor AND u.principal_kind='HUMAN' AND u.state='ACTIVE') THEN
  RAISE EXCEPTION 'Citizen access denied' USING ERRCODE='42501'; END IF;
 SELECT COALESCE(jsonb_agg(jsonb_build_object('id',id,'caseId',case_id,'reference',reference,
   'sequence',sequence::text,'fromState',from_state,'toState',to_state,'action',action_code,
   'recordedAt',created_at) ORDER BY created_at DESC,id DESC),'[]') INTO rows FROM
  (SELECT e.id,e.created_at,e.case_id,e.sequence,e.from_state,e.to_state,e.action_code,a.reference
   FROM workflow.case_events e
   JOIN workflow.cases c ON c.id=e.case_id
   JOIN workflow.applications a ON a.case_id=c.id
   JOIN workflow.registration_cases r ON r.case_id=c.id
   WHERE EXISTS(SELECT 1 FROM iam.users u WHERE u.id=actor AND u.id=r.applicant_user_id
     AND u.person_id=a.applicant_party_id AND u.principal_kind='HUMAN' AND u.state='ACTIVE')
   AND (after_at IS NULL OR e.created_at<after_at OR (e.created_at=after_at AND e.id<after_id))
   ORDER BY e.created_at DESC,e.id DESC LIMIT page_size+1) page;
 has_more:=jsonb_array_length(rows)>page_size;
 IF has_more THEN
  rows:=rows-page_size;
  next_cursor:=to_char((rows->(page_size-1)->>'recordedAt')::timestamptz AT TIME ZONE 'UTC',
   'YYYY-MM-DD"T"HH24:MI:SS.US"Z")||'-'||(rows->(page_size-1)->>'id');
 END IF;
 RETURN jsonb_build_object('items',rows,'hasMore',has_more,'nextCursor',next_cursor);
END $$;

CREATE FUNCTION citizen.verify(reference uuid,correlation uuid) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE actor uuid; cert registry.certificates; life registry.certificate_lifecycle_events;
 outcome text; policy uuid; BEGIN
 actor:=foundation.current_principal();
 IF actor IS NULL OR NOT EXISTS(SELECT 1 FROM iam.users u
  WHERE u.id=actor AND u.principal_kind='HUMAN' AND u.state='ACTIVE') THEN
  RAISE EXCEPTION 'Citizen access denied' USING ERRCODE='42501'; END IF;
 IF reference IS NULL OR correlation IS NULL THEN RAISE EXCEPTION 'Invalid reference' USING ERRCODE='22023'; END IF;
 SELECT * INTO cert FROM registry.certificates WHERE verification_reference=reference;
 IF NOT FOUND THEN
  RETURN jsonb_build_object('reference',reference,'outcome','NOT_FOUND','certificateNumber',NULL,
   'preparationState',NULL,'lifecycleState',NULL,'issuedAt',NULL,'publishedAt',NULL,
   'proofCheckedAt',NULL,'syntheticOnly',true);
 END IF;
 SELECT d.policy_version_id INTO policy FROM workflow.decisions d WHERE d.id=cert.issuance_decision_id;
 IF policy IS NULL THEN RAISE EXCEPTION 'Certificate authority unavailable' USING ERRCODE='42501'; END IF;
 SELECT * INTO life FROM registry.certificate_lifecycle_events WHERE id=cert.current_lifecycle_event_id;
 -- ADR-008 ordering: only an issued and publicly released certificate discloses a result.
 IF cert.published_at IS NULL THEN outcome:='NOT_DISCLOSED';
 ELSIF life.id IS NULL THEN outcome:='PENDING';
 ELSIF life.resulting_state='VALID' THEN outcome:='VERIFIED';
 ELSE outcome:='ADVERSE'; END IF;
 INSERT INTO registry.verification_records(id,created_at,certificate_id,requester_id,outcome,
  observed_lifecycle_event_id,policy_version_id,proof_checked_at,correlation_id,expires_at)
 VALUES(gen_random_uuid(),clock_timestamp(),cert.id,actor,outcome,
  CASE WHEN life.id IS NULL THEN NULL ELSE life.id END,policy,NULL,correlation,
  clock_timestamp()+interval '24 hours');
 IF outcome='NOT_DISCLOSED' THEN
  RETURN jsonb_build_object('reference',reference,'outcome','NOT_DISCLOSED','certificateNumber',NULL,
   'preparationState',NULL,'lifecycleState',NULL,'issuedAt',NULL,'publishedAt',NULL,
   'proofCheckedAt',NULL,'syntheticOnly',true);
 END IF;
 RETURN jsonb_build_object('reference',reference,'outcome',outcome,'certificateNumber',cert.official_number,
  'preparationState',cert.preparation_state,'lifecycleState',life.resulting_state,
  'issuedAt',cert.issued_at,'publishedAt',cert.published_at,'proofCheckedAt',NULL,'syntheticOnly',true);
END $$;

DO $$ DECLARE f record; BEGIN
 FOR f IN SELECT p.oid::regprocedure signature FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
  WHERE n.nspname='citizen' LOOP
  EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC',f.signature);
 END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION citizen.applications(uuid,integer),citizen.properties(uuid,integer),
 citizen.certificates(uuid,integer),citizen.notifications(timestamptz,uuid,integer),
 citizen.verify(uuid,uuid) TO dlrbvp_api;
SET ROLE dlrbvp_owner;
REVOKE CREATE ON SCHEMA citizen FROM dlrbvp_citizen;



