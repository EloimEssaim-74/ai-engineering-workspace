-- Portable core schema (PostgreSQL and SQLite local tests).
CREATE TABLE document (
 tenant_id TEXT NOT NULL, kb TEXT NOT NULL, doc_id TEXT NOT NULL,
 current_version TEXT, PRIMARY KEY(tenant_id,kb,doc_id),
 FOREIGN KEY(tenant_id,kb) REFERENCES knowledge_base
);
CREATE TABLE document_version (
 tenant_id TEXT NOT NULL, kb TEXT NOT NULL, doc_id TEXT NOT NULL, version_id TEXT NOT NULL,
 filename TEXT NOT NULL, content_hash TEXT NOT NULL, config_id TEXT NOT NULL,
 source_bytes BYTEA NOT NULL, summary TEXT, expected_chunks INTEGER,
 published_once INTEGER NOT NULL DEFAULT 0 CHECK(published_once IN (0,1)),
 PRIMARY KEY(tenant_id,kb,doc_id,version_id),
 UNIQUE(tenant_id,kb,doc_id,content_hash,config_id),
 UNIQUE(tenant_id,kb,version_id),
 FOREIGN KEY(tenant_id,kb,doc_id) REFERENCES document
);
CREATE TABLE ingest_job (
 tenant_id TEXT NOT NULL, kb TEXT NOT NULL, doc_id TEXT NOT NULL, version_id TEXT NOT NULL,
 job_id TEXT NOT NULL, uid TEXT NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('queued','running','ready','failed')),
 attempts INTEGER NOT NULL DEFAULT 0 CHECK(attempts BETWEEN 0 AND 3),
 lease_token TEXT, lease_until BIGINT, error_code TEXT,
 queued_at BIGINT NOT NULL, completed_chunks INTEGER NOT NULL DEFAULT 0, total_chunks INTEGER,
 CHECK(completed_chunks>=0 AND (total_chunks IS NULL OR completed_chunks<=total_chunks)),
 CHECK((state='running' AND lease_token IS NOT NULL AND lease_until IS NOT NULL)
 OR (state<>'running' AND lease_token IS NULL AND lease_until IS NULL)),
 PRIMARY KEY(tenant_id,job_id), UNIQUE(tenant_id,kb,doc_id,version_id),
 FOREIGN KEY(tenant_id,kb,doc_id,version_id) REFERENCES document_version,
 FOREIGN KEY(tenant_id,uid) REFERENCES membership
);
CREATE TABLE upload_request (
 tenant_id TEXT NOT NULL, kb TEXT NOT NULL, request_key TEXT NOT NULL,
 doc_id TEXT NOT NULL, version_id TEXT NOT NULL, fingerprint TEXT NOT NULL,
 PRIMARY KEY(tenant_id,kb,request_key),
 FOREIGN KEY(tenant_id,kb,doc_id,version_id) REFERENCES document_version
);
CREATE TABLE document_chunk (
 tenant_id TEXT NOT NULL, kb TEXT NOT NULL, doc_id TEXT NOT NULL, version_id TEXT NOT NULL,
 ordinal INTEGER NOT NULL CHECK(ordinal>=0), page INTEGER NOT NULL CHECK(page>0),
 paragraph INTEGER NOT NULL CHECK(paragraph>0), start_pos INTEGER NOT NULL,
 end_pos INTEGER NOT NULL CHECK(end_pos>start_pos), text_content TEXT NOT NULL,
 vector_json TEXT NOT NULL, PRIMARY KEY(tenant_id,kb,doc_id,version_id,ordinal),
 FOREIGN KEY(tenant_id,kb,doc_id,version_id) REFERENCES document_version
);

CREATE INDEX ingest_job_claim ON ingest_job(tenant_id,state,lease_until,queued_at);
