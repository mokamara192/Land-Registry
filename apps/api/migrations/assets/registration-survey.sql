CREATE FUNCTION workflow.registration_survey(target uuid,version_id uuid,proposal uuid,profile workflow.registration_profiles)
RETURNS public.geometry LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE v field.survey_versions; s field.surveys; g public.geometry; signature evidence.signatures;
 document evidence.document_versions; source_points double precision[]; geometry_points double precision[]; d record;
BEGIN
 SELECT * INTO v FROM field.survey_versions WHERE id=version_id;
 SELECT * INTO s FROM field.surveys WHERE id=v.survey_id;
 IF v.id IS NULL OR s.case_id IS DISTINCT FROM target OR NOT EXISTS(SELECT 1 FROM workflow.registration_cases
  WHERE case_id=target AND survey_id=s.id) OR s.assigned_user_id IS DISTINCT FROM v.surveyed_by
  OR s.assignment_version IS DISTINCT FROM v.assignment_version OR s.state NOT IN ('SUBMITTED','UNDER_REVIEW','ACCEPTED')
  OR NOT iam.identity_principal_can(v.surveyed_by,'survey.capture','JURISDICTION',(SELECT jurisdiction_id FROM workflow.cases WHERE id=target)) THEN
  RAISE EXCEPTION 'Current attributed survey required' USING ERRCODE='23514'; END IF;
 SELECT source_geom INTO g FROM gis.proposed_geometries WHERE id=proposal AND survey_version_id=v.id AND source_srid=profile.native_srid;
 IF g IS NULL OR public.ST_SRID(g)<>profile.native_srid OR public.ST_NDims(g)<>2 OR public.ST_IsEmpty(g)
  OR NOT public.ST_IsValid(g) OR public.GeometryType(g) NOT IN ('POLYGON','MULTIPOLYGON')
  OR public.ST_NPoints(g)>5000 OR (NOT profile.allow_multipart AND public.ST_NumGeometries(g)>1)
  OR (NOT profile.allow_holes AND EXISTS(SELECT 1 FROM public.ST_Dump(g) part WHERE public.ST_NumInteriorRings(part.geom)>0)) THEN
  RAISE EXCEPTION 'Unsupported or invalid professional geometry' USING ERRCODE='23514'; END IF;
 IF NOT EXISTS(SELECT 1 FROM foundation.collection_seals WHERE collection_code='survey_points' AND parent_id=v.id AND member_count BETWEEN 4 AND 5000)
  OR NOT EXISTS(SELECT 1 FROM foundation.collection_seals WHERE collection_code='survey_documents' AND parent_id=v.id AND member_count BETWEEN 1 AND 100) THEN
  RAISE EXCEPTION 'Complete sealed survey collections required' USING ERRCODE='23514'; END IF;
 IF EXISTS(SELECT 1 FROM field.survey_points WHERE survey_version_id=v.id AND
  (source_srid IS DISTINCT FROM profile.native_srid OR axis_order<>'EASTING_NORTHING' OR unit_code<>'m'
   OR horizontal_accuracy_m IS NULL OR horizontal_accuracy_m>profile.maximum_accuracy_m
   OR observed_at>clock_timestamp() OR source_manifest_id<>v.manifest_id OR instrument_method='')) THEN
  RAISE EXCEPTION 'Survey reference, accuracy or provenance differs' USING ERRCODE='23514'; END IF;
 SELECT array_agg(ARRAY[source_x::double precision,source_y::double precision] ORDER BY ordinal) INTO source_points
  FROM field.survey_points WHERE survey_version_id=v.id;
 SELECT array_agg(ARRAY[public.ST_X(points.geom),public.ST_Y(points.geom)] ORDER BY points.path) INTO geometry_points FROM public.ST_DumpPoints(g) points;
 IF source_points IS DISTINCT FROM geometry_points THEN RAISE EXCEPTION 'Geometry differs from signed source observations' USING ERRCODE='23514'; END IF;
 PERFORM workflow.registration_manifest(v.manifest_id,profile.freshness_seconds);
 PERFORM workflow.registration_manifest((SELECT validation_manifest_id FROM gis.proposed_geometries WHERE id=proposal),profile.freshness_seconds);
 IF EXISTS(SELECT 1 FROM field.survey_documents sd WHERE survey_version_id=v.id AND NOT EXISTS(
  SELECT 1 FROM evidence.manifest_items mi WHERE mi.manifest_id=v.manifest_id AND mi.document_version_id=sd.document_version_id)) THEN
  RAISE EXCEPTION 'Survey attachment outside signed manifest' USING ERRCODE='23514'; END IF;
 SELECT * INTO signature FROM evidence.signatures WHERE id=v.signature_id;
 SELECT * INTO document FROM evidence.document_versions WHERE id=signature.signed_document_version_id;
 IF signature.id IS NULL OR signature.signer_user_id IS DISTINCT FROM v.surveyed_by
  OR signature.manifest_id IS DISTINCT FROM v.manifest_id OR signature.policy_version_id<>profile.policy_version_id
  OR signature.input_sha256 IS DISTINCT FROM (SELECT sha256 FROM evidence.manifests WHERE id=v.manifest_id)
  OR document.id IS DISTINCT FROM (SELECT manifest_document_version_id FROM evidence.manifests WHERE id=v.manifest_id)
  OR signature.verified_at>clock_timestamp() OR signature.algorithm_code NOT IN ('Ed25519','RS256','ES256')
  OR NOT EXISTS(SELECT 1 FROM field.devices device WHERE device.id=v.device_id AND device.user_id=v.surveyed_by
   AND device.state='ACTIVE' AND signature.key_ref=device.id::text||':'||device.key_version::text) THEN
  RAISE EXCEPTION 'Attributed signature and active device required' USING ERRCODE='23514'; END IF;
 -- Metadata freshness is development evidence only; provider cryptography is a separate gate.
 FOR d IN SELECT required.kind,observed.outcome,observed.observed_at FROM
  unnest(ARRAY['MALWARE','TYPE','INTEGRITY','AVAILABILITY']) required(kind) LEFT JOIN LATERAL
  (SELECT outcome,observed_at FROM evidence.document_checks WHERE document_version_id=signature.signature_evidence_version_id
   AND check_kind=required.kind ORDER BY observed_at DESC,created_at DESC,id DESC LIMIT 1) observed ON true LOOP
  IF d.outcome IS DISTINCT FROM 'PASS' OR NOT (d.observed_at BETWEEN clock_timestamp()-make_interval(secs=>profile.freshness_seconds) AND clock_timestamp()) THEN
   RAISE EXCEPTION 'Signature evidence unavailable' USING ERRCODE='23514'; END IF;
 END LOOP;
 IF EXISTS(SELECT 1 FROM (SELECT check_kind,outcome FROM evidence.document_checks
  WHERE document_version_id=signature.signature_evidence_version_id AND check_kind IN ('INCIDENT_HOLD','HOLD_RELEASE')
  ORDER BY observed_at DESC,created_at DESC,id DESC LIMIT 1) held WHERE check_kind<>'HOLD_RELEASE' OR outcome<>'RELEASED') THEN
  RAISE EXCEPTION 'Signature evidence held' USING ERRCODE='23514'; END IF;
 RETURN g;
END $$;

CREATE FUNCTION workflow.registration_complete(target uuid,check_notice boolean DEFAULT true) RETURNS public.geometry
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE c workflow.cases; r workflow.registration_cases; a workflow.application_versions;
 profile workflow.registration_profiles; review workflow.registration_reviews; g public.geometry;
 check_code text; ext workflow.external_checks; objection record;
BEGIN
 SELECT * INTO c FROM workflow.cases WHERE id=target;
 SELECT * INTO r FROM workflow.registration_cases WHERE case_id=target;
 SELECT * INTO a FROM workflow.application_versions WHERE id=(SELECT current_version_id FROM workflow.applications WHERE case_id=target);
 profile:=workflow.registration_profile(c.policy_version_id,c.jurisdiction_id);
 PERFORM workflow.registration_rights((SELECT details FROM workflow.registration_submissions WHERE application_version_id=a.id),profile,true);
 PERFORM workflow.registration_manifest(a.manifest_id,profile.freshness_seconds);
 SELECT * INTO review FROM workflow.registration_reviews WHERE id=r.survey_review_id;
 IF review.application_version_id IS DISTINCT FROM a.id OR review.kind IS DISTINCT FROM 'SURVEY'
  OR NOT iam.identity_principal_can(review.actor_id,'survey.review','JURISDICTION',c.jurisdiction_id) THEN
  RAISE EXCEPTION 'Current independent survey review required' USING ERRCODE='23514'; END IF;
 PERFORM workflow.registration_independent(review.actor_id,target,false);
 PERFORM workflow.registration_manifest(review.manifest_id,profile.freshness_seconds);
 g:=workflow.registration_survey(target,review.survey_version_id,review.proposal_id,profile);
 IF NOT EXISTS(SELECT 1 FROM field.surveys WHERE id=r.survey_id AND state='ACCEPTED' AND accepted_version_id=review.survey_version_id) THEN
  RAISE EXCEPTION 'Exact accepted survey required' USING ERRCODE='23514'; END IF;
 SELECT * INTO review FROM workflow.registration_reviews WHERE id=r.document_review_id;
 IF review.application_version_id IS DISTINCT FROM a.id OR review.kind IS DISTINCT FROM 'DOCUMENTS'
  OR review.actor_id IS DISTINCT FROM r.reviewer_id
  OR NOT iam.identity_principal_can(review.actor_id,'registration.review','JURISDICTION',c.jurisdiction_id) THEN
  RAISE EXCEPTION 'Current assigned document review required' USING ERRCODE='23514'; END IF;
 PERFORM workflow.registration_independent(review.actor_id,target,false);
 PERFORM workflow.registration_manifest(review.manifest_id,profile.freshness_seconds);
 FOREACH check_code IN ARRAY profile.required_external_checks LOOP
  SELECT * INTO ext FROM workflow.external_checks WHERE case_id=target AND kind=check_code AND application_version_id=a.id
   ORDER BY observed_at DESC,created_at DESC,id DESC LIMIT 1;
  IF NOT FOUND OR ext.outcome<>'VERIFIED' OR ext.policy_version_id<>c.policy_version_id
   OR ext.observed_at>clock_timestamp() OR ext.observed_at<clock_timestamp()-make_interval(secs=>profile.freshness_seconds)
   OR ext.expires_at IS NULL OR ext.expires_at<=clock_timestamp()
   OR NOT iam.identity_principal_can(ext.verified_by,'registration.review','JURISDICTION',c.jurisdiction_id) THEN
   RAISE EXCEPTION 'Mandatory external check unresolved' USING ERRCODE='23514'; END IF;
  PERFORM workflow.registration_manifest(ext.manifest_id,profile.freshness_seconds);
 END LOOP;
 IF EXISTS(SELECT 1 FROM registry.restrictions h LEFT JOIN registry.restriction_versions v ON v.id=h.current_version_id
  WHERE h.parcel_id=r.parcel_id AND (v.id IS NULL OR v.state IN ('ACTIVE','ASSESSMENT_REQUIRED')))
  OR EXISTS(SELECT 1 FROM workflow.disputes d JOIN workflow.cases dispute ON dispute.id=d.case_id
   WHERE d.parcel_id=r.parcel_id AND dispute.state_code NOT IN ('RESOLVED','CLOSED')) THEN
  RAISE EXCEPTION 'Parcel eligibility requires review' USING ERRCODE='23514'; END IF;
 FOR objection IN SELECT o.id,o.application_version_id,res.outcome,res.application_version_id AS resolved_version,
  d.approver_id,d.manifest_id FROM workflow.objections o LEFT JOIN workflow.registration_objection_resolutions res ON res.objection_id=o.id
  LEFT JOIN workflow.decisions d ON d.id=res.decision_id WHERE o.case_id=target LOOP
  IF objection.outcome IS NULL OR (objection.outcome='CORRECTION_REQUIRED' AND objection.resolved_version=a.id)
   OR NOT iam.identity_principal_can(objection.approver_id,'registration.approve','JURISDICTION',c.jurisdiction_id) THEN
   RAISE EXCEPTION 'Objection unresolved' USING ERRCODE='23514'; END IF;
  PERFORM workflow.registration_manifest(objection.manifest_id,profile.freshness_seconds);
 END LOOP;
 IF check_notice AND profile.notice_seconds>0 THEN
  IF NOT EXISTS(SELECT 1 FROM workflow.public_notices n WHERE n.id=r.notice_id AND n.case_id=target
   AND n.policy_version_id=c.policy_version_id AND n.closes_at<=clock_timestamp()
   AND n.closes_at-n.opens_at>=make_interval(secs=>profile.notice_seconds)) THEN
   RAISE EXCEPTION 'Notice evidence or interval incomplete' USING ERRCODE='23514'; END IF;
  PERFORM workflow.registration_manifest((SELECT publication_manifest_id FROM workflow.public_notices WHERE id=r.notice_id),profile.freshness_seconds);
 END IF;
 RETURN g;
END $$;
