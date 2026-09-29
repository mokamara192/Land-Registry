-- Forward correction: resolve PostGIS operators without broadening SECURITY DEFINER search_path.
GRANT CREATE ON SCHEMA gis TO dlrbvp_gis;
SET ROLE dlrbvp_gis;
CREATE OR REPLACE FUNCTION gis.parcel_summary(target uuid) RETURNS jsonb
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT jsonb_build_object('id',p.id,'officialNumber',p.official_number,'jurisdictionId',p.jurisdiction_id,
 'landUseTypeId',p.land_use_type_id,'recordState',p.record_state,'version',p.lock_version::text,
 'draftVersionId',p.current_draft_id,'boundaryVersionId',p.current_boundary_id,
 'geometryStatus',CASE WHEN p.current_boundary_id IS NOT NULL THEN 'ACCEPTED_RECORD' WHEN d.id IS NOT NULL THEN 'DRAFT' ELSE 'UNAVAILABLE' END,
 'indicativeAreaM2',d.indicative_area_m2::text,'indicativePerimeterM',d.indicative_perimeter_m::text,
 'measurementMethod',CASE WHEN d.id IS NOT NULL THEN 'WGS84_SPHEROID_INDICATIVE' END)
 FROM registry.parcels p LEFT JOIN gis.parcel_draft_versions d ON d.id=p.current_draft_id AND p.current_boundary_id IS NULL WHERE p.id=target
$$;

CREATE OR REPLACE FUNCTION gis.parcel_get(target uuid,wanted_revision bigint DEFAULT NULL) RETURNS jsonb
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
 RETURN result||jsonb_build_object('geometry',public.ST_AsGeoJSON(d.geom,15,0)::jsonb,'geometryOmitted',d.id IS NULL);
END $$;

CREATE OR REPLACE FUNCTION gis.parcel_relation(a public.geometry,b public.geometry) RETURNS jsonb
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT jsonb_build_object('relation',CASE
 WHEN public.ST_Equals(a,b) THEN 'EQUAL'
 WHEN public.ST_Covers(b,a) THEN 'WITHIN_EXISTING'
 WHEN public.ST_Covers(a,b) THEN 'CONTAINS_EXISTING'
 WHEN public.ST_Touches(a,b) THEN 'TOUCHES'
 WHEN public.ST_Intersects(a,b) THEN 'AREA_INTERSECTION' ELSE 'DISJOINT' END,
 'indicativeIntersectionM2',round(public.ST_Area(public.ST_CollectionExtract(public.ST_Intersection(a,b),3)::public.geography)::numeric,6)::text)
$$;

CREATE OR REPLACE FUNCTION gis.parcel_analyze(jurisdiction uuid,document jsonb,comparison jsonb DEFAULT NULL) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE g public.geometry; other public.geometry; detail record; item record; visible jsonb:='[]';
 result jsonb; seen integer:=0; restricted boolean:=false; complete boolean:=true; relation jsonb;
 actor uuid; candidate record;
BEGIN
 actor:=gis.parcel_require('parcel.spatial.check',jurisdiction);
 g:=gis.parcel_geometry(document); SELECT * INTO detail FROM public.ST_IsValidDetail(g);
 result:=jsonb_build_object('valid',detail.valid,'reason',detail.reason,'geometryStatus','DRAFT',
 'measurementMethod','WGS84_SPHEROID_INDICATIVE','authoritative',false,'reservesLand',false);
 IF NOT detail.valid THEN RETURN result; END IF;
 result:=result||jsonb_build_object('indicativeAreaM2',round(public.ST_Area(g::public.geography)::numeric,6)::text,
 'indicativePerimeterM',round(public.ST_Perimeter(g::public.geography)::numeric,6)::text);
 IF comparison IS NOT NULL AND comparison<>'null'::jsonb THEN
  other:=gis.parcel_geometry(comparison);
  IF NOT public.ST_IsValid(other) THEN RAISE EXCEPTION 'Invalid comparison topology' USING ERRCODE='22023'; END IF;
  result:=result||jsonb_build_object('comparison',gis.parcel_relation(g,other));
 END IF;
 -- No caller jurisdiction filter: hidden current footprints still cause an opaque review warning.
 -- This is a bounded WGS84 PREVIEW, never the complete authoritative acceptance query.
 FOR candidate IN
  SELECT * FROM (
   SELECT p.id,p.jurisdiction_id,d.geom,'DRAFT'::text AS kind FROM gis.parcel_draft_versions d
    JOIN registry.parcels p ON p.current_draft_id=d.id AND p.id=d.parcel_id
    WHERE p.current_boundary_id IS NULL AND p.record_state<>'RETIRED' AND d.geom OPERATOR(public.&&) g
   UNION ALL
   SELECT p.id,p.jurisdiction_id,b.search_geom,'ACCEPTED_RECORD' FROM gis.boundary_versions b
    JOIN registry.parcels p ON p.current_boundary_id=b.id AND p.id=b.parcel_id
    WHERE p.record_state<>'RETIRED' AND b.search_geom OPERATOR(public.&&) g
  ) candidates ORDER BY id LIMIT 201
 LOOP
  seen:=seen+1;
  IF seen>200 THEN complete:=false; EXIT; END IF;
  IF public.ST_NPoints(candidate.geom)>10000 THEN complete:=false; CONTINUE; END IF;
  IF NOT public.ST_Intersects(g,candidate.geom) THEN CONTINUE; END IF;
  IF NOT iam.identity_principal_can(actor,'parcel.read','JURISDICTION',candidate.jurisdiction_id) THEN
   restricted:=true; CONTINUE;
  END IF;
  relation:=gis.parcel_relation(g,candidate.geom);
  visible:=visible||jsonb_build_array(relation||jsonb_build_object('parcelId',candidate.id,'geometryStatus',candidate.kind));
 END LOOP;
 RETURN result||jsonb_build_object('matches',visible,'restrictedReviewRequired',restricted,'previewComplete',complete,
 'finalAcceptanceRequired',true);
END $$;

CREATE OR REPLACE FUNCTION gis.parcel_map(jurisdiction uuid,west double precision,south double precision,
 east double precision,north double precision,after_id uuid,page_size integer) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE viewport public.geometry; item record; features jsonb:='[]'; vertices integer:=0;
 count_points integer; count_rows integer:=0; more boolean:=false; last_id uuid; geometry jsonb;
BEGIN
 PERFORM gis.parcel_require('parcel.read',jurisdiction);
 IF west IS NULL OR south IS NULL OR east IS NULL OR north IS NULL OR page_size IS NULL
 OR NOT (west>=-180 AND east<=180 AND south>=-85 AND north<=85 AND west<east AND south<north)
 OR east-west>5 OR north-south>5 OR page_size NOT BETWEEN 1 AND 50 THEN
  RAISE EXCEPTION 'Bounded finite viewport required' USING ERRCODE='22023'; END IF;
 viewport:=public.ST_MakeEnvelope(west,south,east,north,4326);
 FOR item IN SELECT * FROM (
  SELECT p.id,d.geom,'DRAFT'::text AS kind FROM gis.parcel_draft_versions d JOIN registry.parcels p
   ON p.id=d.parcel_id AND p.current_draft_id=d.id WHERE p.current_boundary_id IS NULL
   AND p.jurisdiction_id=jurisdiction AND p.record_state<>'RETIRED' AND d.geom OPERATOR(public.&&) viewport
   AND (after_id IS NULL OR p.id>after_id)
  UNION ALL
  SELECT p.id,b.search_geom,'ACCEPTED_RECORD' FROM gis.boundary_versions b JOIN registry.parcels p
   ON p.id=b.parcel_id AND p.current_boundary_id=b.id WHERE p.jurisdiction_id=jurisdiction
   AND p.record_state<>'RETIRED' AND b.search_geom OPERATOR(public.&&) viewport AND (after_id IS NULL OR p.id>after_id)
 ) candidates ORDER BY id LIMIT page_size+1 LOOP
  count_rows:=count_rows+1;
  IF count_rows>page_size THEN more:=true; EXIT; END IF;
  count_points:=public.ST_NPoints(item.geom);
  IF count_points>5000 THEN geometry:=NULL; count_points:=0;
  ELSE geometry:=public.ST_AsGeoJSON(item.geom,15,0)::jsonb; END IF;
  IF vertices+count_points>5000 THEN more:=true; EXIT; END IF;
  vertices:=vertices+count_points;
  features:=features||jsonb_build_array(jsonb_build_object('type','Feature','id',item.id,'geometry',geometry,
   'properties',gis.parcel_summary(item.id)||jsonb_build_object('displayOnly',true,'geometryOmitted',geometry IS NULL)));
  last_id:=item.id;
 END LOOP;
 RETURN jsonb_build_object('type','FeatureCollection','features',features,'hasMore',more,
 'nextCursor',CASE WHEN more THEN last_id END,'displayOnly',true);
END $$;

SET ROLE dlrbvp_owner;
REVOKE CREATE ON SCHEMA gis FROM dlrbvp_gis;
