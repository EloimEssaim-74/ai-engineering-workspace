CREATE ROLE p02_app NOLOGIN NOSUPERUSER NOBYPASSRLS;
GRANT USAGE ON SCHEMA public TO p02_app;
GRANT SELECT ON account TO p02_app;
GRANT SELECT,INSERT,UPDATE,DELETE ON login_session TO p02_app;
DO $$
DECLARE tab text;
BEGIN
 FOREACH tab IN ARRAY ARRAY['tenant','membership','department','affiliation','knowledge_base','kb_grant']
 LOOP
  EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY',tab);
  EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY',tab);
  EXECUTE format('CREATE POLICY tenant_bound ON %I USING (tenant_id = NULLIF(current_setting(''p02.tenant'',true), '''')) WITH CHECK (tenant_id = NULLIF(current_setting(''p02.tenant'',true), ''''))',tab);
  EXECUTE format('GRANT SELECT,INSERT,UPDATE,DELETE ON %I TO p02_app',tab);
 END LOOP;
END $$;
