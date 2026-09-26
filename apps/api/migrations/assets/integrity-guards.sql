-- Immutable child membership; trusted future commands must explicitly seal sets.
CREATE FUNCTION foundation.collection_definition(code text)
RETURNS TABLE(schema_name text, table_name text, parent_column text, parent_table text, parent_key text)
LANGUAGE sql IMMUTABLE SET search_path=pg_catalog AS $$
 SELECT s,t,c,p,k FROM (VALUES
 ('manifest_items','evidence','manifest_items','manifest_id','manifests','id'),
 ('role_permissions','iam','role_permissions','role_id','roles','id'),
 ('right_holders','registry','ownership_interests','right_version_id','right_versions','id'),
 ('transfer_lines','workflow','transfer_lines','transfer_id','transfers','case_id'),
 ('certificate_coverage','registry','certificate_rights','certificate_id','certificates','id'),
 ('certificate_proofs','registry','certificate_proof_requirements','certificate_id','certificates','id'),
 ('proof_dependencies','proof','dependencies','event_id','events','id'),
 ('survey_points','field','survey_points','survey_version_id','survey_versions','id'),
 ('survey_documents','field','survey_documents','survey_version_id','survey_versions','id')
 ) AS definitions(n,s,t,c,p,k) WHERE n=code
$$;

GRANT SELECT ON foundation.collection_seals TO dlrbvp_guard;
CREATE POLICY guard_seals ON foundation.collection_seals FOR SELECT TO dlrbvp_guard USING (true);
CREATE FUNCTION foundation.reject_sealed_append() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE parent uuid;
BEGIN
 IF current_setting('transaction_isolation') <> 'read committed' THEN
   RAISE EXCEPTION 'Collection mutation requires read committed isolation' USING ERRCODE='25000';
 END IF;
 parent := (to_jsonb(NEW)->>TG_ARGV[1])::uuid;
 PERFORM pg_advisory_xact_lock(hashtextextended('collection:'||TG_ARGV[0]||':'||parent::text,0));
 IF EXISTS(SELECT 1 FROM foundation.collection_seals
   WHERE collection_code=TG_ARGV[0] AND parent_id=parent) THEN
   RAISE EXCEPTION 'Collection is sealed' USING ERRCODE='23514';
 END IF;
 RETURN NEW;
END $$;

CREATE FUNCTION foundation.seal_collection(code text, parent uuid) RETURNS void
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
DECLARE definition record; present boolean; count_members integer; digest_members bytea;
BEGIN
 IF current_setting('transaction_isolation') <> 'read committed' THEN
   RAISE EXCEPTION 'Collection mutation requires read committed isolation' USING ERRCODE='25000';
 END IF;
 SELECT * INTO definition FROM foundation.collection_definition(code);
 IF NOT FOUND OR parent IS NULL THEN RAISE EXCEPTION 'Unknown collection' USING ERRCODE='22023'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('collection:'||code||':'||parent::text,0));
 EXECUTE format('SELECT EXISTS(SELECT 1 FROM %I.%I WHERE %I=$1)',
   definition.schema_name,definition.parent_table,definition.parent_key) INTO present USING parent;
 IF NOT present THEN RAISE EXCEPTION 'Missing collection parent' USING ERRCODE='23503'; END IF;
 EXECUTE format('SELECT count(*)::integer, public.digest(convert_to(COALESCE('
   'jsonb_agg(to_jsonb(m) ORDER BY to_jsonb(m)::text), ''[]''::jsonb)::text,''UTF8''),''sha256'') '
   'FROM %I.%I m WHERE %I=$1',definition.schema_name,definition.table_name,definition.parent_column)
   INTO count_members,digest_members USING parent;
 IF EXISTS(SELECT 1 FROM foundation.collection_seals WHERE collection_code=code AND parent_id=parent
   AND (member_count<>count_members OR membership_digest<>digest_members)) THEN
   RAISE EXCEPTION 'Sealed membership differs' USING ERRCODE='23514';
 END IF;
 INSERT INTO foundation.collection_seals(collection_code,parent_id,member_count,membership_digest)
 VALUES(code,parent,count_members,digest_members) ON CONFLICT DO NOTHING;
END $$;

DO $$ DECLARE code text; d record; BEGIN
 FOREACH code IN ARRAY ARRAY['manifest_items','role_permissions','right_holders','transfer_lines',
 'certificate_coverage','certificate_proofs','proof_dependencies','survey_points','survey_documents'] LOOP
   SELECT * INTO d FROM foundation.collection_definition(code);
   EXECUTE format('CREATE TRIGGER sealed_membership BEFORE INSERT ON %I.%I FOR EACH ROW '
     'EXECUTE FUNCTION foundation.reject_sealed_append(%L,%L)',d.schema_name,d.table_name,code,d.parent_column);
 END LOOP;
END $$;

-- Account identifiers alone cannot establish two independent human actors.
GRANT SELECT ON workflow.cases TO dlrbvp_guard;
CREATE POLICY guard_case_actors ON workflow.cases FOR SELECT TO dlrbvp_guard USING (true);
CREATE FUNCTION foundation.check_decision_humans() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE preparer uuid; approver uuid; assigned uuid;
BEGIN
 SELECT person_id INTO preparer FROM iam.users
 WHERE id=NEW.preparer_id AND principal_kind='HUMAN' AND state='ACTIVE';
 SELECT person_id INTO approver FROM iam.users
 WHERE id=NEW.approver_id AND principal_kind='HUMAN' AND state='ACTIVE';
 SELECT prepared_by INTO assigned FROM workflow.cases WHERE id=NEW.case_id;
 IF preparer IS NULL OR approver IS NULL OR preparer=approver OR assigned IS DISTINCT FROM NEW.preparer_id THEN
   RAISE EXCEPTION 'Independent active canonical humans required' USING ERRCODE='23514';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER independent_decision_humans BEFORE INSERT ON workflow.decisions
 FOR EACH ROW EXECUTE FUNCTION foundation.check_decision_humans();

REVOKE ALL ON FUNCTION foundation.collection_definition(text), foundation.seal_collection(text,uuid),
 foundation.reject_sealed_append(), foundation.check_decision_humans() FROM PUBLIC;
GRANT CREATE ON SCHEMA foundation TO dlrbvp_guard;
ALTER FUNCTION foundation.reject_sealed_append() OWNER TO dlrbvp_guard;
ALTER FUNCTION foundation.check_decision_humans() OWNER TO dlrbvp_guard;
REVOKE CREATE ON SCHEMA foundation FROM dlrbvp_guard;
