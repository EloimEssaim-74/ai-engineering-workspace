"""One connection per request, or sequential reuse. No cached grants."""
import hashlib
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from app.retrieval.schemas import Scope


class Denied(Exception):
    def __init__(self, status=403):
        self.status = status
        super().__init__(status)


def require(condition, status=403):
    if not condition:
        raise Denied(status)


def valid(value):
    require(isinstance(value, str) and 0 < len(value) <= 128
            and value == value.strip() and not any(c in value for c in "/\x00"), 422)
    return value


def local(path):
    db = sqlite3.connect(path, isolation_level=None)
    db.execute("PRAGMA foreign_keys=ON")
    if not db.execute("pragma user_version").fetchone()[0]:
        sql = Path(__file__).resolve().parents[3] / "migrations/001.sql"
        db.executescript("BEGIN;" + sql.read_text() + "PRAGMA user_version=1;COMMIT;")
    return db


def password_hash(password, salt):
    require(isinstance(password, str) and 12 <= len(password) <= 256, 401)
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt),
                          n=2**15, r=8, p=3, maxmem=67108864).hex()


def credential(password):
    salt = secrets.token_hex(16)
    return salt + ":" + password_hash(password, salt)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Identity:
    def __init__(self, db):
        self.db = db
        self.pg = not isinstance(db, sqlite3.Connection)

    def run(self, sql, *args):
        return self.db.execute(sql.replace("?", "%s") if self.pg else sql, args)

    @contextmanager
    def transaction(self):
        if self.pg:
            with self.db.transaction():
                self.run("SELECT set_config('p02.tenant','',true)")
                yield
                self.run("SELECT set_config('p02.tenant','',true)")
            return
        self.run("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def bind(self, tenant):
        valid(tenant)
        if self.pg:
            self.run("SELECT set_config('p02.tenant',?,true)", tenant)

    def member(self, tenant, uid):
        self.bind(tenant)
        # Serialize tenant authority mutations with ingestion/publish. Session
        # locks remain per token; PostgreSQL deadlock rollback is retriable.
        if self.pg:
            self.run("SELECT tenant_id FROM tenant WHERE tenant_id=? FOR UPDATE", tenant)
        row = self.run("""SELECT role FROM membership JOIN tenant USING(tenant_id)
            WHERE tenant_id=? AND uid=? AND membership.active=1 AND tenant.active=1""",
                       tenant, uid).fetchone()
        require(row)
        return row[0]

    def issue(self, uid, tenant):
        role = self.member(tenant, uid) if tenant is not None else "platform"
        token = secrets.token_urlsafe(32)
        self.run("INSERT INTO login_session VALUES(?,?,?,?)",
                 digest(token), uid, tenant, int(time.time()) + 28800)
        return dict(token=token, uid=uid, tenant=tenant, role=role)

    def login(self, uid, password, tenant=None):
        with self.transaction():
            row = self.run("SELECT credential,platform FROM account WHERE uid=?",
                           valid(uid)).fetchone()
            salt, expected = row[0].split(":") if row else ("00"*16, "00"*64)
            require(secrets.compare_digest(password_hash(password, salt), expected) and row, 401)
            require(bool(row[1]) == (tenant is None))
            return self.issue(uid, tenant)

    def session(self, token):
        row = self.run("""SELECT uid,tenant_id FROM login_session
            WHERE digest=? AND expires>?""" + (" FOR UPDATE" if self.pg else ""),
                       digest(token), int(time.time())).fetchone()
        require(row, 401)
        return row

    def action(self, token, op, **data):
        with self.transaction():
            uid, t = self.session(token)
            if op in ("logout", "switch"):
                self.run("DELETE FROM login_session WHERE digest=?", digest(token))
                if op == "logout":
                    return {}
                require(t is not None)
                return self.issue(uid, valid(data["tenant"]))
            if t is None:
                require(op in ("create", "configure"))
                require(self.run("SELECT platform FROM account WHERE uid=?", uid).fetchone()[0])
                t = valid(data["tenant"])
                self.bind(t)
                quota = data["quota"]
                require(type(quota) is int and 0 <= quota < 2**31, 422)
                if op == "create":
                    self.run("INSERT INTO tenant VALUES(?,1,?,0)", t, quota)
                    self.run("INSERT INTO membership VALUES(?,?,'admin',1)", t, valid(data["admin"]))
                else:
                    require(type(data["active"]) is bool, 422)
                    require(self.run("UPDATE tenant SET active=?,quota=? WHERE tenant_id=?",
                                     int(data["active"]), quota, t).rowcount, 404)
                return {"tenant": t}
            role = self.member(t, uid)
            if op in ("read", "write", "consume", "history", "publish"):
                write = op in ("write", "publish")
                scope = self.scope(t, uid, role, write)
                require(valid(data["kb"]) in scope.kbs, 404)
                if op == "consume":
                    require(self.run("""UPDATE tenant SET used=used+1
                        WHERE tenant_id=? AND active=1 AND used<quota""", t).rowcount, 429)
                return scope
            require(role == "admin")
            if op == "department":
                self.run("INSERT INTO department VALUES(?,?)", t, valid(data["dept"]))
            elif op == "kb":
                self.run("INSERT INTO knowledge_base VALUES(?,?)", t, valid(data["kb"]))
            elif op == "member":
                target = valid(data["uid"])
                require(target != uid and type(data["active"]) is bool, 422)
                self.run("""INSERT INTO membership VALUES(?,?,?,?)
                    ON CONFLICT(tenant_id,uid) DO UPDATE SET role=excluded.role,active=excluded.active""",
                         t, target, valid(data["role"]), int(data["active"]))
                self.run("DELETE FROM affiliation WHERE tenant_id=? AND uid=?", t, target)
                if data["active"]:
                    require(isinstance(data["departments"], list), 422)
                    for dept in data["departments"]:
                        self.run("INSERT INTO affiliation VALUES(?,?,?)", t, target, valid(dept))
                else:
                    self.run("DELETE FROM login_session WHERE tenant_id=? AND uid=?", t, target)
            elif op == "grants":
                kb = valid(data["kb"])
                require(self.run("SELECT 1 FROM knowledge_base WHERE tenant_id=? AND kb=?", t, kb).fetchone(), 404)
                self.run("DELETE FROM kb_grant WHERE tenant_id=? AND kb=?", t, kb)
                for dept, mode in data["grants"].items():
                    self.run("INSERT INTO kb_grant VALUES(?,?,?,?)", t, kb, valid(dept), valid(mode))
            else:
                raise Denied(404)
            return {"tenant": t}

    def scope(self, t, uid, role, write):
        require(not write or role == "maintainer")
        rows = self.run("""SELECT kb,access_mode FROM affiliation JOIN kb_grant
            USING(tenant_id,dept) WHERE tenant_id=? AND uid=?""", t, uid)
        return Scope(t, frozenset(k for k, mode in rows if not write or mode == "write"))

    def check_job(self, tenant, uid, kb):
        with self.transaction():
            role = self.member(tenant, uid)
            require(kb in self.scope(tenant, uid, role, True).kbs, 404)
