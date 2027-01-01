import os
import io
import json
import secrets
import sqlite3
import pytest

from app.api.sessions import application
from app.identity.service import Identity, credential, local, Denied
from app.retrieval.schemas import Chunk


@pytest.fixture
def setup(tmp_path):
    if os.getenv("P02_TEST_DSN"):
        import psycopg
        db = psycopg.connect(os.environ["P02_TEST_DSN"], autocommit=True)
        assert db.info.dbname == "p02_disposable" and db.info.host in ("127.0.0.1", "localhost")
        assert not db.execute("SELECT count(*) FROM account").fetchone()[0]
        db.execute("BEGIN")
    else:
        db = local(tmp_path / "p02.sqlite")
    pw = secrets.token_urlsafe()
    s = Identity(db)
    for uid in ("root", "manager", "user", "outsider"):
        s.run("INSERT INTO account VALUES(?,?,?)", uid, credential(pw), int(uid == "root"))
    if s.pg:
        db.execute("SET LOCAL ROLE p02_app")
        assert not db.execute("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname=current_user").fetchone()[0]
    root = s.login("root", pw)["token"]
    admins = {}
    for t, role in [("A", "maintainer"), ("B", "employee")]:
        s.action(root, "create", tenant=t, admin="manager", quota=1)
        a = admins[t] = s.login("manager", pw, t)["token"]
        s.action(a, "department", dept="sales")
        s.action(a, "kb", kb="travel")
        s.action(a, "member", uid="user", active=True, role=role, departments=["sales"])
        s.action(a, "grants", kb="travel", grants={"sales":"write"})
    try:
        yield s, pw, root, admins
    finally:
        db.rollback()
        db.close()


def test_t01(setup):
    s, pw, root, admins = setup
    user = s.login("user", pw, "A")["token"]
    s.action(user, "consume", kb="travel")
    with pytest.raises(Denied, match="429"):
        s.action(user, "consume", kb="travel")
    s.check_job("A","user","travel")
    s.action(root, "configure", tenant="A", active=False, quota=1)
    with pytest.raises(Denied):
        s.check_job("A","user","travel")
    for token in (user, admins["A"], root):
        with pytest.raises(Denied):
            s.action(token, "read", kb="travel")
    s.action(s.login("user",pw,"B")["token"], "consume", kb="travel")


def test_t02(setup):
    s, pw, root, admins = setup
    user = s.login("user", pw, "A")["token"]
    scope = s.action(user, "write", kb="travel")
    assert not scope.allows(Chunk("B","travel","1","800"))
    b = s.action(user, "switch", tenant="B")["token"]
    with pytest.raises(Denied, match="401"):
        s.action(user, "read", kb="travel")
    assert s.action(b, "read", kb="travel").tenant == "B"
    for op in ("write","department"):
        with pytest.raises(Denied):
            s.action(b, op, kb="travel")
    a = s.action(b, "switch", tenant="A")["token"]
    s.action(admins["A"], "grants", kb="travel", grants={})
    for op in ("read","write","history","publish"):
        with pytest.raises(Denied, match="404"):
            s.action(a, op, kb="travel")
    s.action(admins["A"], "member", uid="user", active=False, role="employee")
    with pytest.raises(Denied, match="401"):
        s.action(a, "read", kb="travel")
    with pytest.raises(Denied):
        s.login("user", pw, "A")


def test_negative(setup):
    s, pw, root, admins = setup
    for uid, password in [("user",pw+"!"),("invalid",pw),("outsider",pw)]:
        with pytest.raises(Denied):
            s.login(uid, password, "A")
    s.action(admins["B"],"department",dept="onlyB")
    if s.pg:
        from psycopg import IntegrityError
    else:
        IntegrityError = sqlite3.IntegrityError
    with pytest.raises(IntegrityError):
        s.action(admins["A"],"grants",kb="travel",grants={"onlyB":"write"})
    token = s.login("user",pw,"A")["token"]
    s.action(token,"read",kb="travel")
    s.db.execute("UPDATE login_session SET expires=0")
    with pytest.raises(Denied, match="401"):
        s.action(token,"read",kb="travel")


def test_http(setup):
    s, pw, *_ = setup
    origin = "https://p02.test"
    app = application(s, origin)
    def call(path, data, expected, cookie="", csrf="", method="POST"):
        raw = json.dumps(data).encode()
        env = dict(PATH_INFO="/api/v1/"+path, REQUEST_METHOD=method, HTTP_ORIGIN=origin,
                   CONTENT_TYPE="application/json", CONTENT_LENGTH=str(len(raw)),
                   HTTP_COOKIE=cookie, HTTP_X_CSRF_TOKEN=csrf)
        env["wsgi.input"] = io.BytesIO(raw)
        meta = {}
        out = json.loads(app(env, lambda status,h: meta.update(status=status, **dict(h)))[0])
        assert int(meta["status"][:3]) == expected
        assert "token" not in out
        return meta.get("Set-Cookie","").split(";")[0], out.get("csrf")
    cookie, csrf = call("sessions",dict(uid="user",password=pw,tenant="A"),200)
    call("sessions/switch",{"tenant":"B"},403,cookie)
    cookie, csrf = call("sessions/switch",{"tenant":"B"},200,cookie,csrf)
    call("tenants",{},403,cookie,csrf)
    call("sessions/current",{},200,cookie,csrf,"DELETE")
    call("sessions/current",{},401,cookie,csrf,"DELETE")

def test_reopen(tmp_path):
    path = tmp_path / "empty.sqlite"
    for _ in range(2):
        db = local(path)
        assert db.execute("pragma foreign_keys").fetchone() == (1,)
        assert db.execute("pragma user_version").fetchone() == (1,)
        assert db.execute("pragma foreign_key_check").fetchall() == []
        db.close()
