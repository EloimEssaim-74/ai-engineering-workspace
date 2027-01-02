-- Run via psql -X -v ON_ERROR_STOP=1 on the disposable P02 instance.
BEGIN;
SET LOCAL ROLE p02_app;
DO $$
BEGIN
 IF current_database() <> 'p02_disposable' THEN RAISE EXCEPTION 'wrong database'; END IF;
 IF EXISTS (SELECT FROM pg_roles WHERE rolname=current_user AND (rolsuper OR rolbypassrls))
 THEN RAISE EXCEPTION 'privileged role'; END IF;
 BEGIN
  INSERT INTO tenant VALUES ('hidden',1,1,0);
  RAISE EXCEPTION 'write without tenant allowed';
 EXCEPTION WHEN insufficient_privilege THEN NULL;
 END;
 PERFORM set_config('p02.tenant','A',true);
 INSERT INTO tenant VALUES ('A',1,1,0);
 INSERT INTO knowledge_base VALUES ('A','travel');
 PERFORM set_config('p02.tenant','B',true);
 IF EXISTS (SELECT FROM knowledge_base) THEN RAISE EXCEPTION 'cross read'; END IF;
 BEGIN
  INSERT INTO knowledge_base VALUES ('A','other');
  RAISE EXCEPTION 'cross write';
 EXCEPTION WHEN insufficient_privilege THEN NULL;
 END;
 PERFORM set_config('p02.tenant','',true);
 IF EXISTS (SELECT FROM tenant) THEN RAISE EXCEPTION 'context leaked'; END IF;
END $$;
ROLLBACK;

-- Separate top-level transactions, same backend session. Never clear the GUC manually.
SET ROLE p02_app;
BEGIN;
SELECT set_config('p02.tenant','A',true);
COMMIT;
DO $$
BEGIN
 IF NULLIF(current_setting('p02.tenant',true),'') IS NOT NULL THEN
  RAISE EXCEPTION 'tenant survived commit';
 END IF;
 IF (SELECT count(*) FROM pg_class WHERE relnamespace='public'::regnamespace
     AND relname IN ('tenant','membership','department','affiliation','knowledge_base','kb_grant')
     AND relrowsecurity AND relforcerowsecurity AND relowner <> current_user::regrole) <> 6 THEN
  RAISE EXCEPTION 'missing FORCE RLS or application owns tenant table';
 END IF;
END $$;
BEGIN;
SELECT set_config('p02.tenant','B',true);
ROLLBACK;
DO $$
BEGIN
 IF NULLIF(current_setting('p02.tenant',true),'') IS NOT NULL THEN
  RAISE EXCEPTION 'tenant survived rollback';
 END IF;
END $$;
RESET ROLE;
