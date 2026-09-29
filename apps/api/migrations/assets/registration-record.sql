CREATE FUNCTION workflow.registration_emit(name text,kind text,target uuid,revision bigint,actor uuid,policy uuid,manifest uuid,correlation uuid)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE event uuid:=gen_random_uuid(); BEGIN
 INSERT INTO ops.domain_events(id,event_name,event_version,aggregate_kind,aggregate_id,aggregate_version,actor_id,policy_version_id,manifest_id,correlation_id)
 VALUES(event,name,1,kind,target,revision,actor,policy,manifest,correlation);
 IF name IN ('ParcelRegistered','OwnershipRegistered') THEN
  INSERT INTO ops.jobs(id,domain_event_id,consumer_code,job_kind,state,next_attempt_at) VALUES
   (gen_random_uuid(),event,'registration-proof-preparation','REGISTRATION_PROOF_PREPARE','PENDING',clock_timestamp()),
   (gen_random_uuid(),event,'registration-certificate-eligibility','REGISTRATION_CERTIFICATE_ELIGIBILITY','PENDING',clock_timestamp());
 ELSE
  INSERT INTO ops.jobs(id,domain_event_id,consumer_code,job_kind,state,next_attempt_at)
  VALUES(gen_random_uuid(),event,'registration-notifications','REGISTRATION_STATUS_NOTIFICATION','PENDING',clock_timestamp());
 END IF;
 RETURN event;
END $$;

CREATE FUNCTION workflow.registration_decision(target uuid,actor uuid,kind text,outcome_code text,manifest uuid) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE id_new uuid:=gen_random_uuid(); c workflow.cases; BEGIN
 SELECT * INTO c FROM workflow.cases WHERE id=target;
 PERFORM workflow.registration_independent(actor,target);
 INSERT INTO workflow.decisions(id,case_id,decision_kind,outcome,preparer_id,approver_id,policy_version_id,manifest_id,
  authority_manifest_id,assurance_observed_at,reason_document_version_id)
 VALUES(id_new,target,kind,outcome_code,c.prepared_by,actor,c.policy_version_id,manifest,manifest,clock_timestamp(),
  (SELECT manifest_document_version_id FROM evidence.manifests WHERE id=manifest));
 RETURN id_new;
END $$;

CREATE FUNCTION workflow.registration_record(target uuid,actor uuid,manifest uuid,correlation uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE c workflow.cases; r workflow.registration_cases; parcel registry.parcels; profile workflow.registration_profiles;
 approval workflow.decisions; g public.geometry; analysis public.geometry; candidate record; other public.geometry;
 boundary uuid:=gen_random_uuid(); right_item jsonb; holder jsonb; right_id uuid; version_id uuid;
 details jsonb; recorded timestamptz:=clock_timestamp(); review workflow.registration_reviews; fraction_n numeric; fraction_d numeric; factor numeric;
BEGIN
 SELECT * INTO c FROM workflow.cases WHERE id=target;
 SELECT * INTO r FROM workflow.registration_cases WHERE case_id=target;
 SELECT * INTO parcel FROM registry.parcels WHERE id=r.parcel_id;
 SELECT * INTO approval FROM workflow.decisions WHERE id=r.approval_id;
 IF parcel.record_state<>'PROVISIONAL' OR parcel.current_boundary_id IS NOT NULL OR parcel.official_number IS NOT NULL
  OR parcel.registered_decision_id IS NOT NULL OR parcel.current_draft_id<>r.intake_draft_id
  OR r.approved_submission_id IS DISTINCT FROM (SELECT current_version_id FROM workflow.applications WHERE case_id=target)
  OR approval.id IS NULL OR approval.case_id<>target OR approval.outcome<>'APPROVE'
  OR approval.policy_version_id<>c.policy_version_id
  OR NOT iam.identity_principal_can(approval.approver_id,'registration.approve','JURISDICTION',c.jurisdiction_id)
  OR EXISTS(SELECT 1 FROM registry.land_rights WHERE parcel_id=r.parcel_id)
  OR EXISTS(SELECT 1 FROM gis.boundary_versions WHERE parcel_id=r.parcel_id)
  OR EXISTS(SELECT 1 FROM registry.certificates WHERE parcel_id=r.parcel_id)
  OR EXISTS(SELECT 1 FROM registry.parcel_lineage WHERE predecessor_parcel_id=r.parcel_id OR successor_parcel_id=r.parcel_id)
  OR EXISTS(SELECT 1 FROM proof.streams WHERE parcel_id=r.parcel_id) THEN
  RAISE EXCEPTION 'Registration conflicts with current parcel or approval' USING ERRCODE='40001'; END IF;
 PERFORM workflow.registration_independent(approval.approver_id,target);
 PERFORM workflow.registration_independent(actor,target);
 profile:=workflow.registration_profile(c.policy_version_id,c.jurisdiction_id);
 PERFORM workflow.registration_manifest(approval.manifest_id,profile.freshness_seconds);
 g:=workflow.registration_complete(target,true);
 analysis:=public.ST_Transform(g,profile.analysis_srid);
 -- The caller holds the global cadastral mutex. This is a new complete READ COMMITTED query.
 -- No jurisdiction filter, candidate cap, geographic envelope shortcut or cached preview.
 FOR candidate IN SELECT b.geom,b.srid,t.source_srid,t.target_srid,t.operation_definition,t.proj_version,t.postgis_version
  FROM registry.parcels p JOIN gis.boundary_versions b ON b.id=p.current_boundary_id AND b.parcel_id=p.id
  JOIN gis.transformations t ON t.id=b.analysis_transformation_id WHERE p.id<>r.parcel_id AND p.record_state<>'RETIRED' LOOP
  IF candidate.source_srid<>candidate.srid OR candidate.target_srid<>profile.analysis_srid
   OR candidate.operation_definition<>'POSTGIS_ST_TRANSFORM' OR candidate.proj_version<>public.PostGIS_Proj_Version()
   OR candidate.postgis_version<>public.PostGIS_Lib_Version() THEN
   RAISE EXCEPTION 'Complete common-frame comparison unavailable' USING ERRCODE='23514'; END IF;
  other:=public.ST_Transform(candidate.geom,profile.analysis_srid);
  IF public.ST_Relate(analysis,other,'T********') OR (NOT profile.allow_touching AND public.ST_Intersects(analysis,other)) THEN
   RAISE EXCEPTION 'Current cadastral conflict requires review' USING ERRCODE='40001'; END IF;
 END LOOP;
 SELECT * INTO review FROM workflow.registration_reviews WHERE id=r.survey_review_id;
 INSERT INTO gis.boundary_versions(id,parcel_id,revision,survey_version_id,srid,geom,search_geom,analysis_transformation_id,
  search_transformation_id,area_m2,perimeter_m,measurement_method,decision_id,manifest_id)
 VALUES(boundary,r.parcel_id,1,review.survey_version_id,profile.native_srid,g,public.ST_Transform(g,4326),profile.analysis_transformation_id,
  profile.search_transformation_id,public.ST_Area(analysis),public.ST_Perimeter(analysis),'SYNTHETIC_PROJECTED_METRE',approval.id,review.manifest_id);
 UPDATE registry.parcels SET current_boundary_id=boundary,official_number='SYNTHETIC-'||id::text,
  record_state='REGISTERED',registered_decision_id=approval.id,lock_version=lock_version+1,updated_at=recorded WHERE id=r.parcel_id;
 PERFORM workflow.registration_emit('ParcelRegistered','Parcel',r.parcel_id,parcel.lock_version+1,actor,c.policy_version_id,manifest,correlation);
 SELECT s.details INTO details FROM workflow.registration_submissions s WHERE application_version_id=r.approved_submission_id;
 FOR right_item IN SELECT value FROM jsonb_array_elements(details->'rights') LOOP
  right_id:=(right_item->>'rightId')::uuid; version_id:=gen_random_uuid();
  INSERT INTO registry.land_rights(id,parcel_id,right_kind,lock_version) VALUES(right_id,r.parcel_id,right_item->>'rightKind',1);
  INSERT INTO registry.right_versions(id,right_id,revision,tenure_type_id,interest_model,right_state,claimed_valid_from,decision_id,manifest_id)
   VALUES(version_id,right_id,1,(right_item->>'tenureTypeId')::uuid,right_item->>'interestModel','ACTIVE',recorded,approval.id,
   (SELECT manifest_id FROM workflow.application_versions WHERE id=r.approved_submission_id));
  FOR holder IN SELECT value FROM jsonb_array_elements(right_item->'holders') LOOP
   fraction_n:=(holder->>'fractionNumerator')::numeric; fraction_d:=(holder->>'fractionDenominator')::numeric;
   IF fraction_n IS NOT NULL THEN factor:=gcd(fraction_n,fraction_d); fraction_n:=div(fraction_n,factor); fraction_d:=div(fraction_d,factor); END IF;
   INSERT INTO registry.ownership_interests(id,right_version_id,party_id,party_version_id,capacity_code,fraction_numerator,fraction_denominator,manifest_id)
   VALUES(gen_random_uuid(),version_id,(holder->>'partyId')::uuid,(holder->>'partyVersionId')::uuid,holder->>'capacityCode',fraction_n,fraction_d,
    (SELECT manifest_id FROM workflow.application_versions WHERE id=r.approved_submission_id));
  END LOOP;
  PERFORM foundation.seal_collection('right_holders',version_id);
  UPDATE registry.land_rights SET record_head_id=version_id,operative_version_id=CASE WHEN profile.effect_mode='ON_RECORDING' THEN version_id END WHERE id=right_id;
  INSERT INTO registry.right_effect_events(id,right_id,right_version_id,sequence,kind,effective_at,decision_id,policy_version_id) VALUES
   (gen_random_uuid(),right_id,version_id,1,'RECORDED',recorded,approval.id,c.policy_version_id),
   (gen_random_uuid(),right_id,version_id,2,CASE profile.effect_mode WHEN 'ON_RECORDING' THEN 'BECAME_OPERATIVE' ELSE 'PENDING_EFFECT' END,recorded,approval.id,c.policy_version_id);
  PERFORM workflow.registration_emit('OwnershipRegistered','LandRight',right_id,1,actor,c.policy_version_id,manifest,correlation);
 END LOOP;
END $$;
