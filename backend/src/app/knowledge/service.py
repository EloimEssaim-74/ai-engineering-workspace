"""M03 tenant-scoped ingestion. All mutations in transactions, no raw path IO."""
import hashlib
import json
import math
import secrets
import time
from dataclasses import dataclass
from uuid import uuid4

from app.identity.service import Identity, Denied, require, valid
from app.knowledge.parsing import CONFIG_ID, parse, validate_file
from app.retrieval.indexes.memory import MemoryIndex
from app.retrieval.schemas import Chunk

MAX_ATTEMPTS = 3
DIMENSION = 512


@dataclass(frozen=True)
class Lease:
    tenant: str
    job: str
    token: str
    kb: str
    doc: str
    version: str
    uid: str
    filename: str
    raw: bytes


def hash_bytes(value):
    return hashlib.sha256(value).hexdigest()


def vector_valid(vector):
    return (isinstance(vector, list) and len(vector) == DIMENSION
            and all(type(x) in (int,float) and math.isfinite(x) for x in vector)
            and abs(math.hypot(*vector) - 1) < 1e-4)


def stored_vector_valid(raw):
    try:
        return vector_valid(json.loads(raw))
    except (ValueError, TypeError, OverflowError):
        return False


class Ingestion(Identity):
    def lock_tenant(self, t):
        self.bind(t)
        row = self.run("SELECT active FROM tenant WHERE tenant_id=?" +
                       (" FOR UPDATE" if self.pg else ""), t).fetchone()
        require(row and row[0], 403)

    def authorized(self, t, uid, kb, write):
        role = self.member(t, uid)
        require(kb in self.scope(t, uid, role, write).kbs, 404)

    def access(self, token):
        uid, t = self.session(token)
        require(t is not None)
        self.lock_tenant(t)
        return t, uid

    def upload(self, token, kb, filename, raw, request_key, doc_id=None):
        validate_file(filename, raw)
        valid(kb)
        valid(request_key)
        doc = valid(doc_id) if doc_id is not None else hash_bytes(
            (kb + "\0" + filename).encode())
        content = hash_bytes(raw)
        fingerprint = hash_bytes(json.dumps([doc, filename, content, CONFIG_ID]).encode())
        with self.transaction():
            t, uid = self.access(token)
            self.authorized(t, uid, kb, True)
        parse(filename, raw)
        with self.transaction():
            t, uid = self.access(token)
            self.authorized(t, uid, kb, True)
            existing = self.run("""SELECT doc_id,version_id,fingerprint FROM upload_request
                WHERE tenant_id=? AND kb=? AND request_key=?""", t, kb, request_key).fetchone()
            if existing:
                require(existing[2] == fingerprint, 409)
                return self.result(t, kb, existing[0], existing[1])
            self.run("""INSERT INTO document(tenant_id,kb,doc_id) VALUES(?,?,?)
                ON CONFLICT DO NOTHING""", t, kb, doc)
            row = self.run("""SELECT version_id FROM document_version WHERE
                tenant_id=? AND kb=? AND doc_id=? AND content_hash=? AND config_id=?""",
                t, kb, doc, content, CONFIG_ID).fetchone()
            version = row[0] if row else uuid4().hex
            if not row:
                require(self.run("""UPDATE tenant SET used=used+1 WHERE tenant_id=?
                    AND active=1 AND used<quota""", t).rowcount, 429)
                self.run("""INSERT INTO document_version
                    (tenant_id,kb,doc_id,version_id,filename,content_hash,config_id,source_bytes)
                    VALUES(?,?,?,?,?,?,?,?)""", t, kb, doc, version, filename, content, CONFIG_ID, raw)
                self.run("""INSERT INTO ingest_job
                    (tenant_id,kb,doc_id,version_id,job_id,uid,state,queued_at)
                    VALUES(?,?,?,?,?,?,'queued',?)""", t, kb, doc, version, uuid4().hex, uid, int(time.time()))
            self.run("INSERT INTO upload_request VALUES(?,?,?,?,?,?)",
                     t, kb, request_key, doc, version, fingerprint)
            return self.result(t, kb, doc, version)

    def result(self, t, kb, doc, version):
        job, state, attempts, error, completed, total = self.run("""SELECT job_id,state,attempts,error_code,completed_chunks,total_chunks
            FROM ingest_job WHERE tenant_id=? AND kb=? AND doc_id=? AND version_id=?""",
            t, kb, doc, version).fetchone()
        return dict(job_id=job, document_id=doc, version_id=version, state=state,
                    attempts=attempts, error_code=error, completed_chunks=completed, total_chunks=total)

    def job(self, token, job_id, retry=False):
        with self.transaction():
            t, uid = self.access(token)
            row = self.run("""SELECT kb,doc_id,version_id,state,attempts FROM ingest_job
                WHERE tenant_id=? AND job_id=?""", t, valid(job_id)).fetchone()
            require(row, 404)
            kb, doc, version, state, attempts = row
            self.authorized(t, uid, kb, retry)
            if retry:
                require(state == "failed" and attempts < MAX_ATTEMPTS, 409)
                self.run("""UPDATE ingest_job SET state='queued',error_code=NULL,uid=?,completed_chunks=0,total_chunks=NULL
                    WHERE tenant_id=? AND job_id=?""", uid, t, job_id)
            return self.result(t, kb, doc, version)

    def claim(self, tenant, now=None, lease_seconds=120):
        require(type(lease_seconds) is int and lease_seconds > 0, 422)
        with self.transaction():
            self.lock_tenant(tenant)
            now = int(time.time()) if now is None else now
            self.run("""UPDATE ingest_job SET state='failed',lease_token=NULL,lease_until=NULL,
                error_code='lease_expired' WHERE tenant_id=? AND state='running'
                AND lease_until<=? AND attempts>=?""", tenant, now, MAX_ATTEMPTS)
            row = self.run("""SELECT j.job_id,j.kb,j.doc_id,j.version_id,j.uid,v.filename,v.source_bytes
                FROM ingest_job j JOIN document_version v USING(tenant_id,kb,doc_id,version_id)
                WHERE j.tenant_id=? AND j.attempts<? AND
                (j.state='queued' OR (j.state='running' AND j.lease_until<=?))
                ORDER BY j.queued_at,j.job_id LIMIT 1""", tenant, MAX_ATTEMPTS, now).fetchone()
            if not row:
                return None
            job, kb, doc, version, uid, filename, raw = row
            try:
                self.authorized(tenant, uid, kb, True)
            except Denied:
                self.run("""UPDATE ingest_job SET state='failed',lease_token=NULL,lease_until=NULL,
                    error_code='access_revoked' WHERE tenant_id=? AND job_id=?""", tenant, job)
                return None
            token = secrets.token_hex(24)
            self.run("""UPDATE ingest_job SET state='running',attempts=attempts+1,
                lease_token=?,lease_until=?,error_code=NULL,completed_chunks=0,total_chunks=NULL WHERE tenant_id=? AND job_id=?""",
                token, now+lease_seconds, tenant, job)
            return Lease(tenant, job, token, kb, doc, version, uid, filename, bytes(raw))

    def owned(self, lease, now):
        self.lock_tenant(lease.tenant)
        now = int(time.time()) if now is None else now
        row = self.run("""SELECT attempts FROM ingest_job WHERE tenant_id=? AND job_id=?
            AND state='running' AND lease_token=? AND lease_until>? AND kb=? AND doc_id=? AND version_id=? AND uid=?""",
            lease.tenant, lease.job, lease.token, now, lease.kb, lease.doc, lease.version, lease.uid).fetchone()
        require(row, 409)
        return row[0], now

    def renew(self, lease, now=None, seconds=120, completed=None, total=None):
        with self.transaction():
            _, now = self.owned(lease, now)
            self.authorized(lease.tenant, lease.uid, lease.kb, True)
            require(type(seconds) is int and seconds > 0, 422)
            if completed is not None:
                require(type(completed) is int and type(total) is int and 0 <= completed <= total, 422)
                self.run("""UPDATE ingest_job SET lease_until=?,completed_chunks=?,total_chunks=?
                    WHERE tenant_id=? AND job_id=?""", now+seconds, completed, total, lease.tenant, lease.job)
            else:
                self.run("UPDATE ingest_job SET lease_until=? WHERE tenant_id=? AND job_id=?",
                         now+seconds, lease.tenant, lease.job)

    def fail(self, lease, code, now=None, transient=True):
        with self.transaction():
            attempts, now = self.owned(lease, now)
            state = "queued" if transient and attempts < MAX_ATTEMPTS else "failed"
            self.run("""UPDATE ingest_job SET state=?,error_code=?,lease_token=NULL,lease_until=NULL
                WHERE tenant_id=? AND job_id=?""", state, code, lease.tenant, lease.job)

    def finish(self, lease, pieces, vectors, now=None):
        require(pieces and len(pieces) == len(vectors) and all(map(vector_valid, vectors)), 422)
        key = (lease.tenant, lease.kb, lease.doc, lease.version)
        with self.transaction():
            self.owned(lease, now)
            self.authorized(lease.tenant, lease.uid, lease.kb, True)
            for ordinal, (piece, vector) in enumerate(zip(pieces, vectors)):
                self.run("INSERT INTO document_chunk VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                         *key, ordinal, piece.page, piece.paragraph, piece.start, piece.end,
                         piece.text, json.dumps(vector, allow_nan=False))
            self.run("""UPDATE document_version SET summary=?,expected_chunks=? WHERE
                tenant_id=? AND kb=? AND doc_id=? AND version_id=?""",
                " ".join(p.text for p in pieces)[:240], len(pieces), *key)
            self.run("""UPDATE ingest_job SET state='ready',lease_token=NULL,lease_until=NULL,
                completed_chunks=?,total_chunks=? WHERE tenant_id=? AND job_id=?""",
                len(pieces),len(pieces),lease.tenant,lease.job)

    def publish(self, token, kb, doc, version, expected, archive=False):
        with self.transaction():
            t, uid = self.access(token)
            self.authorized(t, uid, valid(kb), True)
            row = self.run("SELECT current_version FROM document WHERE tenant_id=? AND kb=? AND doc_id=?",
                           t, kb, valid(doc)).fetchone()
            require(row, 404)
            require(row[0] == expected, 409)
            if archive:
                require(row[0] is not None and version == row[0], 409)
                target = None
            else:
                target = valid(version)
                key = (t, kb, doc, target)
                row = self.run("""SELECT v.expected_chunks,j.state FROM document_version v
                    JOIN ingest_job j USING(tenant_id,kb,doc_id,version_id)
                    WHERE tenant_id=? AND kb=? AND doc_id=? AND version_id=?""", *key).fetchone()
                require(row, 404)
                chunks = self.run("""SELECT ordinal,vector_json FROM document_chunk
                    WHERE tenant_id=? AND kb=? AND doc_id=? AND version_id=? ORDER BY ordinal""", *key).fetchall()
                require(row[1] == 'ready' and row[0] and len(chunks) == row[0]
                        and all(i == n and stored_vector_valid(v)
                                for n, (i,v) in enumerate(chunks)), 409)
            if target is not None:
                self.run("""UPDATE document_version SET published_once=1
                    WHERE tenant_id=? AND kb=? AND doc_id=? AND version_id=?""", t,kb,doc,target)
            self.run("UPDATE document SET current_version=? WHERE tenant_id=? AND kb=? AND doc_id=?",
                     target, t, kb, doc)
            return dict(document_id=doc, current_version=target)

    def active_index(self, token, kb):
        with self.transaction():
            t, uid = self.access(token)
            self.authorized(t, uid, valid(kb), False)
            index = MemoryIndex(DIMENSION)
            for version, ordinal, text, vector in self.run("""SELECT c.version_id,c.ordinal,c.text_content,c.vector_json
                FROM document_chunk c JOIN document d
                ON c.tenant_id=d.tenant_id AND c.kb=d.kb AND c.doc_id=d.doc_id AND c.version_id=d.current_version
                WHERE c.tenant_id=? AND c.kb=? ORDER BY c.version_id,c.ordinal""", t, kb):
                index.add(Chunk(t,kb,f"{version}:{ordinal}",text),json.loads(vector))
            return index



    def source(self, token, kb, version, ordinal):
        """Resolve an explicit published version reference under current grants."""
        with self.transaction():
            t, uid = self.access(token)
            self.authorized(t, uid, valid(kb), False)
            require(type(ordinal) is int and ordinal >= 0, 422)
            row = self.run("""SELECT c.doc_id,v.filename,v.content_hash,v.config_id,c.page,c.paragraph,
                c.start_pos,c.end_pos,c.text_content FROM document_chunk c JOIN document_version v
                USING(tenant_id,kb,doc_id,version_id)
                WHERE c.tenant_id=? AND c.kb=? AND c.version_id=? AND c.ordinal=? AND v.published_once=1""",
                t,kb,valid(version),ordinal).fetchone()
            require(row, 404)
            fields = ("document_id","filename","content_hash","config_id","page","paragraph",
                      "start","end","text")
            return dict(zip(fields,row), version_id=version, ordinal=ordinal)
