-- Preserve the applied 0009 function and replace only the ambiguous column reference.
GRANT CREATE ON SCHEMA workflow TO dlrbvp_registration;
SET ROLE dlrbvp_registration;
DO $$ DECLARE definition text; old_fragment text; new_fragment text; BEGIN
 definition:=pg_get_functiondef('workflow.registration_mutate(uuid,text,uuid,jsonb,uuid,uuid)'::regprocedure);
 old_fragment:='UPDATE workflow.tasks SET state=''REASSIGNED'',updated_at=clock_timestamp() WHERE case_id=target AND action_code=''REGISTRATION_REVIEW'' AND state=''OPEN''';
 new_fragment:='UPDATE workflow.tasks t SET state=''REASSIGNED'',updated_at=clock_timestamp() WHERE t.case_id=target AND t.action_code=''REGISTRATION_REVIEW'' AND t.state=''OPEN''';
 IF strpos(definition,old_fragment)=0 THEN RAISE EXCEPTION 'Expected registration task definition differs'; END IF;
 EXECUTE replace(definition,old_fragment,new_fragment);
END $$;
SET ROLE dlrbvp_owner;
REVOKE CREATE ON SCHEMA workflow FROM dlrbvp_registration;
