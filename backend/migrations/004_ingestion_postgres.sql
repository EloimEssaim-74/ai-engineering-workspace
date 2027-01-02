ALTER TABLE document ADD CONSTRAINT current_version_fk
 FOREIGN KEY (tenant_id,kb,doc_id,current_version) REFERENCES document_version(tenant_id,kb,doc_id,version_id);
DO $$
DECLARE tab text;
BEGIN
 FOREACH tab IN ARRAY ARRAY['document','document_version','ingest_job','upload_request','document_chunk']
 LOOP
  EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY',tab);
  EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY',tab);
  EXECUTE format('CREATE POLICY tenant_bound ON %I USING (tenant_id = NULLIF(current_setting(''p02.tenant'',true), '''')) WITH CHECK (tenant_id = NULLIF(current_setting(''p02.tenant'',true), ''''))',tab);
  EXECUTE format('GRANT SELECT,INSERT,UPDATE,DELETE ON %I TO p02_app',tab);
 END LOOP;
END $$;
