-- Internal helpers are revoked from PUBLIC before this migration commits.
CREATE FUNCTION gis.parcel_require(capability text,jurisdiction uuid,write_access boolean DEFAULT false)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE actor uuid; BEGIN
 actor:=foundation.current_principal();
 IF actor IS NULL OR jurisdiction IS NULL OR
 NOT iam.identity_principal_can(actor,capability,'JURISDICTION',jurisdiction) THEN
  RAISE EXCEPTION 'Parcel access denied' USING ERRCODE='42501';
 END IF;
 IF write_access THEN PERFORM iam.identity_require_assurance(); END IF;
 RETURN actor;
END $$;

CREATE FUNCTION gis.parcel_geometry(document jsonb) RETURNS public.geometry
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE g public.geometry; part jsonb; ring jsonb; point jsonb; parts jsonb; points integer:=0;
BEGIN
 IF jsonb_typeof(document) IS DISTINCT FROM 'object' OR document-ARRAY['type','coordinates']<>'{}'::jsonb
 OR document->>'type' NOT IN ('Polygon','MultiPolygon') OR document->>'type' IS NULL
 OR jsonb_typeof(document->'coordinates') IS DISTINCT FROM 'array' OR octet_length(document::text)>15000 THEN
  RAISE EXCEPTION 'Invalid geometry fragment' USING ERRCODE='22023'; END IF;
 parts:=CASE document->>'type' WHEN 'Polygon' THEN jsonb_build_array(document->'coordinates') ELSE document->'coordinates' END;
 IF jsonb_array_length(parts) NOT BETWEEN 1 AND 16 THEN RAISE EXCEPTION 'Geometry budget exceeded' USING ERRCODE='22023'; END IF;
 FOR part IN SELECT value FROM jsonb_array_elements(parts) LOOP
  IF jsonb_typeof(part) IS DISTINCT FROM 'array' OR jsonb_array_length(part) NOT BETWEEN 1 AND 16 THEN
   RAISE EXCEPTION 'Invalid polygon rings' USING ERRCODE='22023'; END IF;
  FOR ring IN SELECT value FROM jsonb_array_elements(part) LOOP
   IF jsonb_typeof(ring) IS DISTINCT FROM 'array' OR jsonb_array_length(ring)<4
    OR ring->0 IS DISTINCT FROM ring->(jsonb_array_length(ring)-1) THEN
    RAISE EXCEPTION 'Closed rings required' USING ERRCODE='22023'; END IF;
   points:=points+jsonb_array_length(ring);
   IF points>500 THEN RAISE EXCEPTION 'Geometry vertex budget exceeded' USING ERRCODE='22023'; END IF;
   FOR point IN SELECT value FROM jsonb_array_elements(ring) LOOP
    IF jsonb_typeof(point) IS DISTINCT FROM 'array' OR jsonb_array_length(point)<>2
     OR jsonb_typeof(point->0) IS DISTINCT FROM 'number' OR jsonb_typeof(point->1) IS DISTINCT FROM 'number'
     OR (point->>0)::numeric NOT BETWEEN -180 AND 180 OR (point->>1)::numeric NOT BETWEEN -85 AND 85 THEN
     RAISE EXCEPTION 'Bounded longitude latitude coordinates required' USING ERRCODE='22023'; END IF;
   END LOOP;
  END LOOP;
 END LOOP;
 g:=public.ST_GeomFromGeoJSON(document);
 IF public.ST_SRID(g)<>4326 OR public.ST_NDims(g)<>2 OR public.ST_IsEmpty(g)
 OR public.ST_XMax(public.Box3D(g))-public.ST_XMin(public.Box3D(g))>1
 OR public.ST_YMax(public.Box3D(g))-public.ST_YMin(public.Box3D(g))>1 THEN
  RAISE EXCEPTION 'Geometry outside preparation envelope' USING ERRCODE='22023'; END IF;
 RETURN g;
END $$;

CREATE FUNCTION gis.parcel_summary(target uuid) RETURNS jsonb
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT jsonb_build_object('id',p.id,'officialNumber',p.official_number,'jurisdictionId',p.jurisdiction_id,
 'landUseTypeId',p.land_use_type_id,'recordState',p.record_state,'version',p.lock_version::text,
 'draftVersionId',p.current_draft_id,'boundaryVersionId',p.current_boundary_id,
 'geometryStatus',CASE WHEN p.current_boundary_id IS NOT NULL THEN 'ACCEPTED_RECORD' ELSE 'DRAFT' END,
 'indicativeAreaM2',d.indicative_area_m2::text,'indicativePerimeterM',d.indicative_perimeter_m::text,
 'measurementMethod',CASE WHEN d.id IS NOT NULL THEN 'WGS84_SPHEROID_INDICATIVE' END)
 FROM registry.parcels p LEFT JOIN gis.parcel_draft_versions d ON d.id=p.current_draft_id WHERE p.id=target
$$;

CREATE FUNCTION gis.parcel_require_unlinked(target uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$ BEGIN
 IF EXISTS(SELECT 1 FROM registry.land_rights WHERE parcel_id=target)
 OR EXISTS(SELECT 1 FROM registry.restrictions WHERE parcel_id=target)
 OR EXISTS(SELECT 1 FROM registry.certificates WHERE parcel_id=target)
 OR EXISTS(SELECT 1 FROM registry.certificate_rights WHERE parcel_id=target)
 OR EXISTS(SELECT 1 FROM gis.boundary_versions WHERE parcel_id=target)
 OR EXISTS(SELECT 1 FROM registry.parcel_lineage WHERE predecessor_parcel_id=target OR successor_parcel_id=target)
 OR EXISTS(SELECT 1 FROM field.surveys WHERE parcel_id=target)
 OR EXISTS(SELECT 1 FROM workflow.disputes WHERE parcel_id=target)
 OR EXISTS(SELECT 1 FROM proof.streams WHERE parcel_id=target)
 OR EXISTS(SELECT 1 FROM iam.grant_versions WHERE parcel_id=target) THEN
  RAISE EXCEPTION 'Linked parcel requires its domain workflow' USING ERRCODE='40001';
 END IF;
END $$;

CREATE FUNCTION gis.parcel_mutate(operation uuid,action_code text,target uuid,p jsonb,policy uuid,manifest uuid,correlation uuid)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE actor uuid; jurisdiction uuid; prior registry.parcel_commands%ROWTYPE; root registry.parcels%ROWTYPE;
 g public.geometry; draft_id uuid:=gen_random_uuid(); revision bigint; previous uuid; use_id uuid;
 receipt jsonb; audit_id uuid:=gen_random_uuid(); event_id uuid:=gen_random_uuid(); sequence_no bigint; digest_before bytea;
BEGIN
 actor:=foundation.current_principal(); PERFORM iam.identity_require_assurance();
 IF operation IS NULL OR target IS NULL OR correlation IS NULL OR jsonb_typeof(p) IS DISTINCT FROM 'object'
 OR octet_length(p::text)>16384 OR jsonb_typeof(p->'expectedVersion') IS DISTINCT FROM 'string'
 OR (p->>'expectedVersion') !~ '^(0|[1-9][0-9]{0,18})$' OR action_code NOT IN ('CREATE','UPDATE','RETIRE') THEN
  RAISE EXCEPTION 'Invalid parcel command' USING ERRCODE='22023'; END IF;
 IF (action_code='RETIRE' AND p-ARRAY['expectedVersion']<>'{}'::jsonb)
 OR (action_code<>'RETIRE' AND p-ARRAY['expectedVersion','jurisdictionId','landUseTypeId','geometry']<>'{}'::jsonb) THEN
  RAISE EXCEPTION 'Unknown command fields' USING ERRCODE='22023'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('parcel-command:'||actor::text||':'||operation::text,0));
 PERFORM id FROM iam.users WHERE id=actor FOR UPDATE;
 PERFORM iam.identity_require_assurance();
 SELECT * INTO prior FROM registry.parcel_commands WHERE principal_id=actor AND operation_id=operation;
 IF FOUND THEN
  IF prior.action<>action_code OR prior.target_id<>target OR prior.payload<>p
   OR prior.policy_version_id<>policy OR prior.manifest_id<>manifest THEN
   RAISE EXCEPTION 'Operation content differs' USING ERRCODE='23505'; END IF;
  SELECT jurisdiction_id INTO jurisdiction FROM registry.parcels WHERE id=target;
  PERFORM gis.parcel_require('parcel.draft.manage',jurisdiction,true);
  IF NOT iam.identity_policy_valid(policy) THEN RAISE EXCEPTION 'Policy no longer active' USING ERRCODE='42501'; END IF;
  RETURN prior.result;
 END IF;
 IF action_code='CREATE' THEN
  jurisdiction:=(p->>'jurisdictionId')::uuid;
 ELSE
  SELECT * INTO root FROM registry.parcels WHERE id=target;
  IF NOT FOUND THEN RAISE EXCEPTION 'Parcel unavailable' USING ERRCODE='42501'; END IF;
  jurisdiction:=root.jurisdiction_id;
 END IF;
 PERFORM gis.parcel_require('parcel.draft.manage',jurisdiction,true);
 IF NOT iam.identity_policy_valid(policy) OR NOT EXISTS(SELECT 1 FROM foundation.collection_seals
  WHERE collection_code='manifest_items' AND parent_id=manifest)
 OR NOT EXISTS(SELECT 1 FROM workflow.policy_versions WHERE id=policy
  AND (scope_jurisdiction_id IS NULL OR scope_jurisdiction_id=jurisdiction))
 OR NOT EXISTS(SELECT 1 FROM ref.administrative_units WHERE id=jurisdiction AND retired_at IS NULL) THEN
  RAISE EXCEPTION 'Current scoped policy and sealed evidence required' USING ERRCODE='42501'; END IF;
 IF action_code='CREATE' THEN
  IF p->>'expectedVersion'<>'0' THEN RAISE EXCEPTION 'Creation version must be zero' USING ERRCODE='22023'; END IF;
  INSERT INTO registry.parcels(id,jurisdiction_id,record_state,lock_version) VALUES(target,jurisdiction,'PROVISIONAL',1);
  revision:=1; previous:=NULL;
 ELSE
  SELECT * INTO root FROM registry.parcels WHERE id=target FOR UPDATE;
  PERFORM gis.parcel_require('parcel.draft.manage',root.jurisdiction_id,true);
  IF root.record_state<>'PROVISIONAL' OR root.current_boundary_id IS NOT NULL OR root.official_number IS NOT NULL
   OR root.registered_decision_id IS NOT NULL OR root.current_draft_id IS NULL
   OR root.lock_version<>(p->>'expectedVersion')::bigint THEN
   RAISE EXCEPTION 'Parcel preparation conflicts with current state' USING ERRCODE='40001'; END IF;
  PERFORM gis.parcel_require_unlinked(target);
  revision:=root.lock_version+1; previous:=root.current_draft_id;
 END IF;
 IF action_code='RETIRE' THEN
  SELECT geom,land_use_type_id INTO g,use_id FROM gis.parcel_draft_versions WHERE id=previous;
 ELSE
  IF (p->>'jurisdictionId')::uuid IS DISTINCT FROM jurisdiction THEN
   RAISE EXCEPTION 'Jurisdiction reassignment requires review' USING ERRCODE='42501'; END IF;
  g:=gis.parcel_geometry(p->'geometry'); use_id:=(p->>'landUseTypeId')::uuid;
  IF NOT public.ST_IsValid(g) THEN RAISE EXCEPTION 'Invalid polygon topology' USING ERRCODE='22023'; END IF;
 END IF;
 INSERT INTO gis.parcel_draft_versions(id,parcel_id,revision,predecessor_id,action,jurisdiction_id,land_use_type_id,
 geom,indicative_area_m2,indicative_perimeter_m,actor_id,policy_version_id,manifest_id,correlation_id)
 VALUES(draft_id,target,revision,previous,action_code,jurisdiction,use_id,g,
 public.ST_Area(g::public.geography),public.ST_Perimeter(g::public.geography),actor,policy,manifest,correlation);
 UPDATE registry.parcels SET current_draft_id=draft_id,land_use_type_id=use_id,lock_version=revision,
 record_state=CASE action_code WHEN 'RETIRE' THEN 'RETIRED' ELSE 'PROVISIONAL' END,updated_at=clock_timestamp() WHERE id=target;
 receipt:=gis.parcel_summary(target);
 PERFORM pg_advisory_xact_lock(hashtextextended('audit:parcel.draft',0));
 SELECT sequence+1,entry_digest INTO sequence_no,digest_before FROM ops.audit_entries
 WHERE stream_ref='parcel.draft' ORDER BY sequence DESC LIMIT 1;
 sequence_no:=COALESCE(sequence_no,1);
 INSERT INTO ops.audit_entries(id,stream_ref,sequence,actor_id,action_code,resource_kind,resource_id,
 correlation_id,private_manifest_id,previous_digest,entry_digest)
 VALUES(audit_id,'parcel.draft',sequence_no,actor,'ParcelDraft'||action_code,'Parcel',target,correlation,
 manifest,digest_before,public.digest(convert_to(jsonb_build_object('actor',actor,'operation',operation,
 'action',action_code,'payload',p,'result',receipt,'policy',policy,'manifest',manifest,'previous',encode(digest_before,'hex'))::text,'UTF8'),'sha256'));
 INSERT INTO ops.domain_events(id,event_name,event_version,aggregate_kind,aggregate_id,aggregate_version,actor_id,
 policy_version_id,manifest_id,correlation_id) VALUES(event_id,CASE action_code WHEN 'CREATE' THEN 'ParcelDraftCreated'
 WHEN 'UPDATE' THEN 'ParcelDraftUpdated' ELSE 'ParcelDraftRetired' END,1,'Parcel',target,revision,actor,policy,manifest,correlation);
 INSERT INTO registry.parcel_commands(principal_id,operation_id,action,target_id,payload,policy_version_id,manifest_id,
 result,audit_entry_id,event_id) VALUES(actor,operation,action_code,target,p,policy,manifest,receipt,audit_id,event_id);
 RETURN receipt;
END $$;

CREATE FUNCTION gis.parcel_get(target uuid,wanted_revision bigint DEFAULT NULL) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE root registry.parcels%ROWTYPE; d gis.parcel_draft_versions%ROWTYPE; result jsonb;
BEGIN
 SELECT * INTO root FROM registry.parcels WHERE id=target;
 PERFORM gis.parcel_require('parcel.read',root.jurisdiction_id);
 result:=gis.parcel_summary(target);
 IF wanted_revision IS NOT NULL THEN
  SELECT * INTO d FROM gis.parcel_draft_versions WHERE parcel_id=target AND revision=wanted_revision;
  IF NOT FOUND THEN RAISE EXCEPTION 'Version unavailable' USING ERRCODE='42501'; END IF;
  RETURN jsonb_build_object('parcelId',target,'version',d.revision::text,'id',d.id,'action',d.action,
   'geometryStatus','DRAFT','geometry',public.ST_AsGeoJSON(d.geom,15,0)::jsonb,
   'indicativeAreaM2',d.indicative_area_m2::text,'indicativePerimeterM',d.indicative_perimeter_m::text);
 END IF;
 IF root.current_boundary_id IS NOT NULL THEN
  RETURN result||jsonb_build_object('geometry',NULL,'geometryOmitted',true);
 END IF;
 SELECT * INTO d FROM gis.parcel_draft_versions WHERE id=root.current_draft_id;
 RETURN result||jsonb_build_object('geometry',public.ST_AsGeoJSON(d.geom,15,0)::jsonb,'geometryOmitted',false);
END $$;

CREATE FUNCTION gis.parcel_history(target uuid,after_revision bigint,page_size integer) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE jurisdiction uuid; rows jsonb; BEGIN
 SELECT jurisdiction_id INTO jurisdiction FROM registry.parcels WHERE id=target;
 PERFORM gis.parcel_require('parcel.read',jurisdiction);
 IF page_size IS NULL OR after_revision IS NULL OR page_size NOT BETWEEN 1 AND 50 OR after_revision<0 THEN RAISE EXCEPTION 'Invalid page' USING ERRCODE='22023'; END IF;
 SELECT COALESCE(jsonb_agg(jsonb_build_object('id',id,'version',revision::text,'action',action,
 'createdAt',created_at) ORDER BY revision),'[]'::jsonb) INTO rows FROM
 (SELECT id,revision,action,created_at FROM gis.parcel_draft_versions WHERE parcel_id=target AND revision>after_revision
 ORDER BY revision LIMIT page_size+1) selected;
 RETURN jsonb_build_object('items',CASE WHEN jsonb_array_length(rows)>page_size THEN rows-page_size ELSE rows END,
 'hasMore',jsonb_array_length(rows)>page_size,'historyKind','DRAFT');
END $$;

CREATE FUNCTION gis.parcel_search(jurisdiction uuid,state_filter text,official text,after_id uuid,page_size integer) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE rows jsonb; BEGIN
 PERFORM gis.parcel_require('parcel.read',jurisdiction);
 IF page_size IS NULL OR page_size NOT BETWEEN 1 AND 100 OR (state_filter IS NOT NULL AND state_filter NOT IN ('PROVISIONAL','REGISTERED','RETIRED','INCIDENT_HELD'))
 OR length(official)>64 THEN RAISE EXCEPTION 'Invalid search' USING ERRCODE='22023'; END IF;
 SELECT COALESCE(jsonb_agg(gis.parcel_summary(id) ORDER BY id),'[]'::jsonb) INTO rows FROM
 (SELECT id FROM registry.parcels WHERE jurisdiction_id=jurisdiction AND (state_filter IS NULL OR record_state=state_filter)
 AND (official IS NULL OR official_number=official) AND (after_id IS NULL OR id>after_id) ORDER BY id LIMIT page_size+1) selected;
 RETURN jsonb_build_object('items',CASE WHEN jsonb_array_length(rows)>page_size THEN rows-page_size ELSE rows END,
 'hasMore',jsonb_array_length(rows)>page_size,'nextCursor',CASE WHEN jsonb_array_length(rows)>page_size THEN rows->(page_size-1)->>'id' END);
END $$;
