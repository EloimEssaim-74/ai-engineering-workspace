-- Dedicated disposable database only; migration owner seeds fixtures.
BEGIN;
INSERT INTO account VALUES ('rls-m03','fixture',0);
SET LOCAL ROLE p02_app;
DO $$
DECLARE tab text;
DECLARE visible bigint;
BEGIN
 IF current_database() <> 'p02_disposable' THEN RAISE EXCEPTION 'wrong database'; END IF;
 IF EXISTS(SELECT FROM pg_roles WHERE rolname=current_user AND (rolsuper OR rolbypassrls))
 THEN RAISE EXCEPTION 'privileged role'; END IF;
 IF (SELECT count(*) FROM pg_class WHERE relnamespace='public'::regnamespace
     AND relname IN ('document','document_version','ingest_job','upload_request','document_chunk')
     AND relrowsecurity AND relforcerowsecurity AND relowner <> current_user::regrole) <> 5
 THEN RAISE EXCEPTION 'M03 missing FORCE RLS or app owns table'; END IF;
 PERFORM set_config('p02.tenant','rls-A',true);
 INSERT INTO tenant VALUES ('rls-A',1,10,0);
 INSERT INTO membership VALUES ('rls-A','rls-m03','maintainer',1);
 INSERT INTO knowledge_base VALUES ('rls-A','kb');
 INSERT INTO document VALUES ('rls-A','kb','d',NULL);
 INSERT INTO document_version(tenant_id,kb,doc_id,version_id,filename,content_hash,config_id,source_bytes)
 VALUES ('rls-A','kb','d','v','synthetic.txt','fake','test',decode('41','hex'));
 INSERT INTO ingest_job(tenant_id,kb,doc_id,version_id,job_id,uid,state,queued_at)
 VALUES ('rls-A','kb','d','v','j','rls-m03','queued',0);
 INSERT INTO upload_request VALUES ('rls-A','kb','req','d','v','fingerprint');
 INSERT INTO document_chunk VALUES ('rls-A','kb','d','v',0,1,1,0,1,'A','[]');
 BEGIN
  UPDATE document SET current_version='missing' WHERE tenant_id='rls-A';
  RAISE EXCEPTION 'invalid current version accepted';
 EXCEPTION WHEN foreign_key_violation THEN NULL;
 END;
 UPDATE document SET current_version='v' WHERE tenant_id='rls-A';
 PERFORM set_config('p02.tenant','rls-B',true);
 INSERT INTO tenant VALUES ('rls-B',1,10,0);
 INSERT INTO knowledge_base VALUES ('rls-B','kb');
 FOREACH tab IN ARRAY ARRAY['document','document_version','ingest_job','upload_request','document_chunk']
 LOOP
  EXECUTE format('SELECT count(*) FROM %I',tab) INTO visible;
  IF visible <> 0 THEN RAISE EXCEPTION 'cross read: %',tab; END IF;
  EXECUTE format('DELETE FROM %I WHERE tenant_id=''rls-A''',tab);
  GET DIAGNOSTICS visible=ROW_COUNT;
  IF visible <> 0 THEN RAISE EXCEPTION 'cross delete: %',tab; END IF;
 END LOOP;
 BEGIN
  INSERT INTO document VALUES ('rls-A','kb','forbidden',NULL);
  RAISE EXCEPTION 'cross insert allowed';
 EXCEPTION WHEN insufficient_privilege THEN NULL;
 END;
 PERFORM set_config('p02.tenant','',true);
 FOREACH tab IN ARRAY ARRAY['document','document_version','ingest_job','upload_request','document_chunk']
 LOOP
  EXECUTE format('SELECT count(*) FROM %I',tab) INTO visible;
  IF visible <> 0 THEN RAISE EXCEPTION 'missing context: %',tab; END IF;
 END LOOP;
 PERFORM set_config('p02.tenant','rls-A',true);
 SELECT count(*) INTO visible FROM document_chunk;
 IF visible <> 1 THEN RAISE EXCEPTION 'fixture missing'; END IF;
END $$;
ROLLBACK;

-- A pooled connection must lose tenant context after commit and rollback.
SET ROLE p02_app;
BEGIN;
SELECT set_config('p02.tenant','rls-A',true);
COMMIT;
DO $$
BEGIN
 IF NULLIF(current_setting('p02.tenant',true),'') IS NOT NULL THEN
  RAISE EXCEPTION 'context leaked after commit';
 END IF;
 IF EXISTS(SELECT FROM document) THEN RAISE EXCEPTION 'read without context'; END IF;
END $$;
BEGIN;
SELECT set_config('p02.tenant','rls-B',true);
ROLLBACK;
DO $$
BEGIN
 IF NULLIF(current_setting('p02.tenant',true),'') IS NOT NULL THEN
  RAISE EXCEPTION 'context leaked after rollback';
 END IF;
END $$;
RESET ROLE;
