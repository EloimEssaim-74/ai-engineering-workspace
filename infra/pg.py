"""P04 only. Run with Python 3.11+ from any directory."""
import json
import os
import re
import secrets
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "db"
IMAGE = "postgres:16-bookworm"
DEV = "p04-ledger-dev"
CATALOG = """
SELECT json_build_object(
 'columns',(SELECT json_agg(json_build_array(table_name,column_name,udt_name,
 character_maximum_length,is_nullable,identity_generation,column_default)
 ORDER BY table_name,ordinal_position) FROM information_schema.columns WHERE table_schema='public'),
 'constraints',(SELECT json_object_agg(conname,pg_get_constraintdef(oid))
 FROM pg_constraint WHERE connamespace='public'::regnamespace),
 'indexes',(SELECT json_agg(indexdef ORDER BY indexname) FROM pg_indexes WHERE schemaname='public'),
 'objects',(SELECT json_agg(relname ORDER BY relname) FROM pg_class WHERE relnamespace='public'::regnamespace));
"""


def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def read(path):
    return path.read_text(encoding="utf8")


def static():
    schema = read(ROOT / "docs/schema.md")
    ddl = re.findall(r"CREATE TABLE .*?\n\);", schema, re.S)
    require(len(ddl) == 2 and read(DB / "001.up.sql").strip() ==
            "BEGIN;\n" + "\n\n".join(ddl) + "\nCOMMIT;", "DDL drift")
    subprocess.run([sys.executable, "-X", "utf8", "examples/validate_examples.py"], cwd=ROOT, check=True)
    print("PASS M01 DDL parity")


def verify(cat):
    fields = json.loads(read(ROOT / "examples/field_mapping.json"))["api_fields"]
    mapping = {(c["table"], c["column"]): c for f in fields.values() for c in f["columns"]}
    types = dict(id="uuid", expense_id="uuid", amount_cents="int4", note="varchar",
                 created_at="timestamptz", spent_on="date", event_type="varchar",
                 idempotency_key="varchar", payload_sha256="bpchar")
    widths = dict(note=200, event_type=32, idempotency_key=64, payload_sha256=64)
    require(len(cat["columns"]) == len(mapping) == 16, "column count")
    for table, col, typ, width, nullable, identity, default in cat["columns"]:
        field = mapping[table, col]
        proxy = (table, col) == ("expense_audit", "id")
        require((typ, width, nullable, identity, default) ==
                ("int8" if proxy else types[col], widths.get(col),
                 "NO" if field["not_null"] else "YES", "BY DEFAULT" if proxy else None,
                 "now()" if col == "created_at" else None), field)
        require(set(field["constraints"]) <= cat["constraints"].keys(), field)
    require(len(cat["indexes"]) == 4, "index count")
    print("PASS mapping and four indexes")


def docker(*args, sql=None, env=None):
    proc = subprocess.run(["docker", "--context", "desktop-linux", *args],
                          input=sql, capture_output=True, encoding="utf8", errors="replace",
                          env=env, timeout=120)
    if proc.stderr:
        print(proc.stderr.strip())
    require(proc.returncode == 0, f"docker {args[0]} exit {proc.returncode}")
    return proc.stdout.strip()


def start(test):
    name = "p04-test-" + secrets.token_hex(6) if test else DEV
    flags = ["--rm", "--tmpfs", "/var/lib/postgresql/data"] if test else [
        "-p", "127.0.0.1:55404:5432"]
    db = "p04_test" if test else "p04_dev"
    return docker("run", "--pull=never", "-d", "--name", name, "--label", "p04.ledger=001",
                  *flags, "-e", "POSTGRES_USER=p04", "-e", "POSTGRES_DB=" + db,
                  "-e", "POSTGRES_PASSWORD", "-e", "POSTGRES_INITDB_ARGS=--locale=C --encoding=UTF8",
                  IMAGE, env=dict(os.environ, POSTGRES_PASSWORD=secrets.token_hex(24)
                                  if test else os.environ["P04_PASSWORD"]))


def ready(cid):
    for _ in range(60):
        if docker("exec", cid, "sh", "-c",
                  "pg_isready -q -h 127.0.0.1 -U p04 -d $POSTGRES_DB && echo ready || true") == "ready":
            return
        time.sleep(1)
    raise RuntimeError("PostgreSQL startup timeout")


def query(cid, sql, db="p04_test"):
    result = docker("exec", "-i", cid, "psql", "-XqAt", "-v", "ON_ERROR_STOP=1",
                    "-U", "p04", "-d", db, sql=sql)
    print(result)
    return result


def check_cluster(execute):
    execute("SELECT version(),current_database(),current_user,current_setting('server_encoding');")
    before = json.loads(execute(CATALOG))
    require(not before["objects"], "not an empty database")
    execute(read(DB / "001.up.sql"))
    first = json.loads(execute(CATALOG))
    verify(first)
    execute(read(DB / "001.down.sql"))
    require(json.loads(execute(CATALOG)) == before, "downgrade drift")
    execute(read(DB / "001.up.sql"))
    require(json.loads(execute(CATALOG)) == first, "upgrade drift")
    execute(read(DB / "check.sql"))
    require(execute("SELECT (SELECT count(*) FROM expenses)+count(*) FROM expense_audit;")
            == "0", "rollback failed")
    print("PASS up/down/up, constraint cases and rollback")
    return first


def cycle():
    cid = start(True)
    try:
        ready(cid)
        return check_cluster(lambda sql: query(cid, sql))
    finally:
        docker("stop", cid)


def main(action):
    static()
    if action == "static":
        return
    if action == 'native':
        import native_pg
        require(native_pg.cycle(check_cluster) == native_pg.cycle(check_cluster), 'fresh cluster drift')
        print('PASS independent rebuilds')
        return
    if action == "test":
        require(cycle() == cycle(), "fresh cluster drift")
        print("PASS independent rebuilds")
        return
    if action == "init":
        ready(start(False))
        return
    cid = docker("inspect", "-f", '{{if eq (index .Config.Labels "p04.ledger") "001"}}{{.Id}}{{end}}', DEV)
    require(bool(re.fullmatch("[0-9a-f]{64}", cid)), "wrong container")
    if action in ("start", "stop"):
        docker(action, cid)
        if action == "start":
            ready(cid)
        return
    steps = {"up": ["up"], "down": ["down"], "rebuild": ["down", "up"]}
    for step in steps[action]:
        query(cid, read(DB / f"001.{step}.sql"), "p04_dev")


if __name__ == "__main__":
    main(sys.argv[1])
