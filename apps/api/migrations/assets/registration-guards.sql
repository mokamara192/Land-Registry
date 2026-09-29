CREATE FUNCTION workflow.registration_uuid(p jsonb,k text) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$ BEGIN
 IF jsonb_typeof(p->k) IS DISTINCT FROM 'string' THEN RAISE EXCEPTION 'Required reference' USING ERRCODE='22023'; END IF;
 RETURN (p->>k)::uuid;
END $$;

CREATE FUNCTION workflow.registration_manifest(target uuid,freshness integer DEFAULT NULL) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE item record; kind text; checked record; BEGIN
 IF target IS NULL OR NOT EXISTS(SELECT 1 FROM foundation.collection_seals
  WHERE collection_code='manifest_items' AND parent_id=target AND member_count BETWEEN 1 AND 100) THEN
  RAISE EXCEPTION 'Complete sealed evidence required' USING ERRCODE='23514'; END IF;
 IF freshness IS NULL THEN RETURN; END IF;
 FOR item IN SELECT document_version_id AS id FROM evidence.manifest_items WHERE manifest_id=target
  UNION SELECT manifest_document_version_id FROM evidence.manifests WHERE id=target LOOP
  FOREACH kind IN ARRAY ARRAY['MALWARE','TYPE','INTEGRITY','AVAILABILITY'] LOOP
   SELECT * INTO checked FROM evidence.document_checks WHERE document_version_id=item.id AND check_kind=kind
   ORDER BY observed_at DESC,created_at DESC,id DESC LIMIT 1;
   IF NOT FOUND OR checked.outcome<>'PASS' OR checked.observed_at>clock_timestamp()
    OR checked.observed_at<clock_timestamp()-make_interval(secs=>freshness) THEN
    RAISE EXCEPTION 'Required evidence unavailable or stale' USING ERRCODE='23514'; END IF;
  END LOOP;
  SELECT * INTO checked FROM evidence.document_checks WHERE document_version_id=item.id
   AND check_kind IN ('INCIDENT_HOLD','HOLD_RELEASE') ORDER BY observed_at DESC,created_at DESC,id DESC LIMIT 1;
  IF FOUND AND (checked.check_kind<>'HOLD_RELEASE' OR checked.outcome<>'RELEASED') THEN
   RAISE EXCEPTION 'Evidence held' USING ERRCODE='23514'; END IF;
 END LOOP;
END $$;

CREATE FUNCTION workflow.registration_profile(policy uuid,jurisdiction uuid) RETURNS workflow.registration_profiles
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE profile workflow.registration_profiles; transformation record; sr integer; BEGIN
 SELECT * INTO profile FROM workflow.registration_profiles WHERE policy_version_id=policy;
 IF NOT FOUND OR NOT iam.identity_policy_valid(policy) OR NOT EXISTS(SELECT 1 FROM workflow.policy_versions
  WHERE id=policy AND validation_status='SYNTHETIC_ONLY' AND (scope_jurisdiction_id IS NULL OR scope_jurisdiction_id=jurisdiction)) THEN
  RAISE EXCEPTION 'Explicit development registration policy required' USING ERRCODE='23514'; END IF;
 FOREACH sr IN ARRAY ARRAY[profile.native_srid,profile.analysis_srid] LOOP
  IF NOT EXISTS(SELECT 1 FROM gis.crs_definitions WHERE srid=sr AND is_projected AND linear_unit_code='m') THEN
   RAISE EXCEPTION 'Approved projected metre frame required' USING ERRCODE='23514'; END IF;
  PERFORM workflow.registration_manifest((SELECT control_manifest_id FROM gis.crs_definitions WHERE srid=sr),profile.freshness_seconds);
 END LOOP;
 FOR transformation IN SELECT * FROM gis.transformations WHERE id IN (profile.analysis_transformation_id,profile.search_transformation_id) LOOP
  IF transformation.source_srid<>profile.native_srid OR transformation.policy_version_id<>policy
   OR transformation.target_srid<>(CASE WHEN transformation.id=profile.analysis_transformation_id THEN profile.analysis_srid ELSE 4326 END)
   OR transformation.operation_definition<>'POSTGIS_ST_TRANSFORM'
   OR transformation.proj_version<>public.PostGIS_Proj_Version() OR transformation.postgis_version<>public.PostGIS_Lib_Version() THEN
   RAISE EXCEPTION 'Transformation definition or runtime differs' USING ERRCODE='23514'; END IF;
  PERFORM workflow.registration_manifest(transformation.control_manifest_id,profile.freshness_seconds);
  PERFORM workflow.registration_manifest(transformation.grid_manifest_id,profile.freshness_seconds);
 END LOOP;
 RETURN profile;
END $$;

CREATE FUNCTION workflow.registration_rights(details jsonb,profile workflow.registration_profiles,strict_policy boolean) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE right_item jsonb; holder jsonb; n numeric; d numeric; total_n numeric; total_d numeric; factor numeric;
 seen_rights uuid[]:='{}'; seen_holders text[]; holder_key text; holder_party uuid; version_id uuid; tenure uuid; model text;
BEGIN
 IF jsonb_typeof(details) IS DISTINCT FROM 'object' OR details-ARRAY['rights']<>'{}'::jsonb
  OR jsonb_typeof(details->'rights') IS DISTINCT FROM 'array' OR jsonb_array_length(details->'rights') NOT BETWEEN 1 AND 8 THEN
  RAISE EXCEPTION 'Complete bounded rights proposal required' USING ERRCODE='22023'; END IF;
 FOR right_item IN SELECT value FROM jsonb_array_elements(details->'rights') LOOP
  IF right_item-ARRAY['rightId','rightKind','tenureTypeId','interestModel','holders']<>'{}'::jsonb
   OR jsonb_typeof(right_item->'holders') IS DISTINCT FROM 'array' OR jsonb_array_length(right_item->'holders') NOT BETWEEN 1 AND 32
   OR COALESCE(right_item->>'rightKind','') NOT IN ('OWNERSHIP','LEASE','OTHER_VALIDATED_RIGHT') THEN
   RAISE EXCEPTION 'Invalid right proposal' USING ERRCODE='22023'; END IF;
  version_id:=workflow.registration_uuid(right_item,'rightId');
  IF version_id=ANY(seen_rights) THEN RAISE EXCEPTION 'Duplicate right' USING ERRCODE='22023'; END IF;
  seen_rights:=array_append(seen_rights,version_id);
  tenure:=workflow.registration_uuid(right_item,'tenureTypeId'); model:=right_item->>'interestModel';
  IF NOT EXISTS(SELECT 1 FROM ref.tenure_types WHERE id=tenure) OR COALESCE(model,'') NOT IN ('SOLE','FRACTIONAL','UNDIVIDED','COLLECTIVE')
   OR (model='SOLE' AND jsonb_array_length(right_item->'holders')<>1)
   OR (strict_policy AND (NOT tenure=ANY(profile.tenure_type_ids) OR NOT model=ANY(profile.interest_models)
       OR NOT (right_item->>'rightKind')=ANY(profile.right_kinds))) THEN
   RAISE EXCEPTION 'Unsupported tenure or holder model' USING ERRCODE='23514'; END IF;
  seen_holders:='{}'; total_n:=0; total_d:=1;
  FOR holder IN SELECT value FROM jsonb_array_elements(right_item->'holders') LOOP
   IF holder-ARRAY['partyId','partyVersionId','capacityCode','fractionNumerator','fractionDenominator']<>'{}'::jsonb
    OR jsonb_typeof(holder->'capacityCode') IS DISTINCT FROM 'string' OR length(holder->>'capacityCode') NOT BETWEEN 1 AND 64 THEN
    RAISE EXCEPTION 'Invalid holder proposal' USING ERRCODE='22023'; END IF;
   holder_party:=workflow.registration_uuid(holder,'partyId'); version_id:=workflow.registration_uuid(holder,'partyVersionId');
   holder_key:=holder_party::text||':'||(holder->>'capacityCode');
   IF holder_key=ANY(seen_holders) OR NOT EXISTS(SELECT 1 FROM party.party_versions v JOIN party.parties p ON p.id=v.party_id
    WHERE v.id=version_id AND v.party_id=holder_party AND
     ((p.kind='PERSON' AND EXISTS(SELECT 1 FROM party.persons WHERE party_id=p.id) AND NOT EXISTS(SELECT 1 FROM party.organizations WHERE party_id=p.id))
     OR (p.kind='ORGANIZATION' AND EXISTS(SELECT 1 FROM party.organizations WHERE party_id=p.id) AND NOT EXISTS(SELECT 1 FROM party.persons WHERE party_id=p.id))
     OR (p.kind IN ('FAMILY','COMMUNITY') AND NOT EXISTS(SELECT 1 FROM party.persons WHERE party_id=p.id) AND NOT EXISTS(SELECT 1 FROM party.organizations WHERE party_id=p.id)))) THEN
    RAISE EXCEPTION 'Exact distinct legal-party snapshots required' USING ERRCODE='23514'; END IF;
   seen_holders:=array_append(seen_holders,holder_key);
   PERFORM workflow.registration_manifest((SELECT private_manifest_id FROM party.party_versions WHERE id=version_id),
    CASE WHEN strict_policy THEN profile.freshness_seconds ELSE NULL END);
   IF model='FRACTIONAL' THEN
    IF jsonb_typeof(holder->'fractionNumerator') IS DISTINCT FROM 'string' OR jsonb_typeof(holder->'fractionDenominator') IS DISTINCT FROM 'string'
     OR (holder->>'fractionNumerator') !~ '^[1-9][0-9]{0,17}$' OR (holder->>'fractionDenominator') !~ '^[1-9][0-9]{0,17}$' THEN
     RAISE EXCEPTION 'Bounded exact fractions required' USING ERRCODE='22023'; END IF;
    n:=(holder->>'fractionNumerator')::numeric; d:=(holder->>'fractionDenominator')::numeric;
    IF n>d THEN RAISE EXCEPTION 'Fraction exceeds whole' USING ERRCODE='23514'; END IF;
    total_n:=total_n*d+n*total_d; total_d:=total_d*d; factor:=gcd(total_n,total_d);
    total_n:=div(total_n,factor); total_d:=div(total_d,factor);
   ELSIF holder->>'fractionNumerator' IS NOT NULL OR holder->>'fractionDenominator' IS NOT NULL THEN
    RAISE EXCEPTION 'Fractions do not apply to this model' USING ERRCODE='23514';
   END IF;
  END LOOP;
  IF model='FRACTIONAL' AND total_n<>total_d THEN RAISE EXCEPTION 'Incomplete fractional holder set' USING ERRCODE='23514'; END IF;
 END LOOP;
END $$;

CREATE FUNCTION workflow.registration_authorize(actor uuid,target uuid,action_code text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE c workflow.cases; r workflow.registration_cases; capability text; own_case boolean; BEGIN
 SELECT * INTO c FROM workflow.cases WHERE id=target;
 SELECT * INTO r FROM workflow.registration_cases WHERE case_id=target;
 IF c.id IS NULL OR r.case_id IS NULL OR actor IS NULL THEN RAISE EXCEPTION 'Application unavailable' USING ERRCODE='42501'; END IF;
 own_case:=EXISTS(SELECT 1 FROM iam.users u JOIN workflow.applications a ON a.applicant_party_id=u.person_id
  WHERE u.id=actor AND u.id=r.applicant_user_id AND u.principal_kind='HUMAN' AND u.state='ACTIVE' AND a.case_id=target);
 capability:=CASE action_code WHEN 'READ' THEN 'registration.read'
  WHEN 'CREATE' THEN 'registration.intake' WHEN 'REVISE' THEN 'registration.intake'
  WHEN 'SUBMIT' THEN 'registration.intake' WHEN 'WITHDRAW' THEN 'registration.intake'
  WHEN 'ASSIGN_REVIEWER' THEN 'registration.assign' WHEN 'ACCEPT_SURVEY' THEN 'survey.review'
  WHEN 'APPROVE' THEN 'registration.approve' WHEN 'REJECT' THEN 'registration.approve'
  WHEN 'RESOLVE_OBJECTION' THEN 'registration.approve' WHEN 'REGISTER' THEN 'registration.register'
  WHEN 'SUSPEND' THEN 'registration.approve' WHEN 'RESUME' THEN 'registration.approve'
  ELSE 'registration.review' END;
 IF NOT (own_case AND action_code IN ('READ','REVISE','SUBMIT','WITHDRAW')) AND
  NOT iam.identity_principal_can(actor,capability,'JURISDICTION',c.jurisdiction_id) THEN
  RAISE EXCEPTION 'Application access denied' USING ERRCODE='42501'; END IF;
 IF capability='registration.review' AND r.reviewer_id IS DISTINCT FROM actor THEN
  RAISE EXCEPTION 'Current assigned reviewer required' USING ERRCODE='42501'; END IF;
END $$;

CREATE FUNCTION workflow.registration_independent(actor uuid,target uuid,include_reviews boolean DEFAULT true) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE person uuid; BEGIN
 SELECT person_id INTO person FROM iam.users WHERE id=actor AND state='ACTIVE' AND principal_kind='HUMAN';
 IF person IS NULL OR EXISTS(SELECT 1 FROM iam.users u WHERE u.person_id=person AND u.id IN (
  SELECT c.prepared_by FROM workflow.cases c WHERE c.id=target
  UNION SELECT r.applicant_user_id FROM workflow.registration_cases r WHERE r.case_id=target
  UNION SELECT v.submitted_by FROM workflow.application_versions v WHERE v.application_id=target
  UNION SELECT s.assigned_user_id FROM field.surveys s WHERE s.case_id=target
  UNION SELECT a.actor_id FROM workflow.registration_reviews a WHERE a.case_id=target AND include_reviews
 )) THEN RAISE EXCEPTION 'Independent canonical human required' USING ERRCODE='42501'; END IF;
END $$;

CREATE FUNCTION workflow.registration_summary(target uuid) RETURNS jsonb
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT jsonb_build_object('caseId',c.id,'reference',a.reference,'state',c.state_code,'version',c.lock_version::text,
 'parcelId',r.parcel_id,'applicationVersionId',a.current_version_id,'surveyId',r.survey_id,'noticeId',r.notice_id,
 'officialNumber',p.official_number,'recordState',p.record_state,
 'legalEffect',CASE WHEN c.state_code='REGISTERED' THEN (SELECT CASE effect_mode WHEN 'ON_RECORDING' THEN 'OPERATIVE' ELSE 'PENDING_EFFECT' END FROM workflow.registration_profiles WHERE policy_version_id=c.policy_version_id) ELSE 'NOT_RECORDED' END,
 'proofStatus',CASE WHEN c.state_code='REGISTERED' THEN 'PENDING_PREPARATION' ELSE 'NOT_REQUESTED' END,
 'certificateStatus','NOT_PREPARED','syntheticOnly',true)
 FROM workflow.cases c JOIN workflow.applications a ON a.case_id=c.id JOIN workflow.registration_cases r ON r.case_id=c.id
 JOIN registry.parcels p ON p.id=r.parcel_id WHERE c.id=target
$$;
