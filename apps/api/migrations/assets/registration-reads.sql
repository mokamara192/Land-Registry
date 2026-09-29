CREATE FUNCTION workflow.registration_get(target uuid) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE result jsonb; proposed jsonb; objections jsonb; BEGIN
 PERFORM workflow.registration_authorize(foundation.current_principal(),target,'READ');
 result:=workflow.registration_summary(target);
 SELECT jsonb_build_object('versionId',v.id,'revision',v.revision::text,'details',s.details,'submittedAt',v.submitted_at)
  INTO proposed FROM workflow.applications a JOIN workflow.application_versions v ON v.id=a.current_version_id
  JOIN workflow.registration_submissions s ON s.application_version_id=v.id WHERE a.case_id=target;
 -- Bounded recent objection references; narrative/evidence bytes are never returned here.
 SELECT COALESCE(jsonb_agg(jsonb_build_object('id',id,'outcome',outcome) ORDER BY received_at DESC,id),'[]') INTO objections
  FROM (SELECT o.id,o.received_at,r.outcome FROM workflow.objections o LEFT JOIN workflow.registration_objection_resolutions r ON r.objection_id=o.id
  WHERE o.case_id=target ORDER BY o.received_at DESC,o.id LIMIT 50) recent;
 RETURN result||jsonb_build_object('submission',proposed,'recentObjections',objections);
END $$;

CREATE FUNCTION workflow.registration_version(target uuid,wanted_revision integer) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE result jsonb; BEGIN
 PERFORM workflow.registration_authorize(foundation.current_principal(),target,'READ');
 SELECT jsonb_build_object('versionId',v.id,'revision',v.revision::text,'details',s.details,'submittedAt',v.submitted_at)
 INTO result FROM workflow.application_versions v JOIN workflow.registration_submissions s ON s.application_version_id=v.id
 WHERE v.application_id=target AND v.revision=wanted_revision;
 IF result IS NULL THEN RAISE EXCEPTION 'Application version unavailable' USING ERRCODE='42501'; END IF;
 RETURN result;
END $$;

CREATE FUNCTION workflow.registration_history(target uuid,after_sequence bigint,page_size integer) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE rows jsonb; BEGIN
 PERFORM workflow.registration_authorize(foundation.current_principal(),target,'READ');
 IF page_size IS NULL OR after_sequence IS NULL OR page_size NOT BETWEEN 1 AND 50 OR after_sequence<0 THEN
  RAISE EXCEPTION 'Invalid page' USING ERRCODE='22023'; END IF;
 SELECT COALESCE(jsonb_agg(jsonb_build_object('version',sequence::text,'fromState',from_state,'toState',to_state,
  'action',action_code,'recordedAt',created_at) ORDER BY sequence),'[]') INTO rows FROM
  (SELECT sequence,from_state,to_state,action_code,created_at FROM workflow.case_events WHERE case_id=target AND sequence>after_sequence ORDER BY sequence LIMIT page_size+1) selected;
 RETURN jsonb_build_object('items',CASE WHEN jsonb_array_length(rows)>page_size THEN rows-page_size ELSE rows END,'hasMore',jsonb_array_length(rows)>page_size);
END $$;

CREATE FUNCTION workflow.registration_search(jurisdiction uuid,after_id uuid,page_size integer) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE actor uuid; all_cases boolean; rows jsonb; BEGIN
 actor:=foundation.current_principal();
 IF actor IS NULL OR jurisdiction IS NULL THEN RAISE EXCEPTION 'Application access denied' USING ERRCODE='42501'; END IF;
 IF page_size IS NULL OR page_size NOT BETWEEN 1 AND 50 THEN RAISE EXCEPTION 'Invalid page' USING ERRCODE='22023'; END IF;
 all_cases:=iam.identity_principal_can(actor,'registration.read','JURISDICTION',jurisdiction);
 SELECT COALESCE(jsonb_agg(workflow.registration_summary(id) ORDER BY id),'[]') INTO rows FROM
  (SELECT c.id FROM workflow.cases c JOIN workflow.registration_cases r ON r.case_id=c.id
   JOIN workflow.applications a ON a.case_id=c.id WHERE c.jurisdiction_id=jurisdiction
   AND (all_cases OR EXISTS(SELECT 1 FROM iam.users u WHERE u.id=actor AND u.id=r.applicant_user_id
    AND u.person_id=a.applicant_party_id AND u.principal_kind='HUMAN' AND u.state='ACTIVE'))
   AND (after_id IS NULL OR c.id>after_id) ORDER BY c.id LIMIT page_size+1) selected;
 RETURN jsonb_build_object('items',CASE WHEN jsonb_array_length(rows)>page_size THEN rows-page_size ELSE rows END,
  'hasMore',jsonb_array_length(rows)>page_size,'nextCursor',CASE WHEN jsonb_array_length(rows)>page_size THEN rows->(page_size-1)->>'caseId' END);
END $$;

DO $$ DECLARE f record; BEGIN
 FOR f IN SELECT p.oid::regprocedure signature FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
 WHERE n.nspname='workflow' AND p.proname LIKE 'registration_%' LOOP
  EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC',f.signature);
 END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION workflow.registration_mutate(uuid,text,uuid,jsonb,uuid,uuid),workflow.registration_get(uuid),
 workflow.registration_version(uuid,integer),workflow.registration_history(uuid,bigint,integer),workflow.registration_search(uuid,uuid,integer) TO dlrbvp_api;
SET ROLE dlrbvp_owner;
GRANT USAGE ON SCHEMA workflow TO dlrbvp_api;
REVOKE CREATE ON SCHEMA workflow FROM dlrbvp_registration;
