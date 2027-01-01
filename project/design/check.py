"""Local design checks. No service or GPU required."""
import json, sqlite3, sys
from pathlib import Path
from jsonschema import Draft202012Validator as Validator

root = Path(__file__).resolve().parent
read = lambda name: (root / name).read_text(encoding='utf-8')
db = sqlite3.connect(':memory:')
db.executescript(read('schema.sql'))
q = db.execute

def reject(sql):
    try:
        q(sql)
    except sqlite3.IntegrityError:
        return
    raise AssertionError(sql)

q("INSERT INTO projects VALUES('p','demo'),('x','other')")
q("INSERT INTO users VALUES('a','admin'),('b','member')")
q("INSERT INTO members VALUES('p','a','admin',1),('p','b','member',1)")
q("INSERT INTO releases VALUES('v','p','digest','{}')")
q("INSERT INTO experiments VALUES('e','p','reach'),('z','x','push')")
review = "INSERT INTO reviews(p,r,u,decision) VALUES('p','v','a','approved')"
run = "INSERT INTO runs(id,p,u,experiment,release,request_key,body_hash) VALUES('r','p','b','e','v','k','h')"
reject(run)
reject(review.replace("'a'", "'b'"))
q(review)
reject(run.replace("'e'", "'z'"))
q(run)
reject(run.replace("'r'", "'s'"))
q(run.replace("'r'", "'s'").replace("'k'", "'j'"))
q("INSERT INTO specs VALUES('r','{}')")
reject("UPDATE specs SET snapshot='{}'")
q("UPDATE runs SET status='RUNNING' WHERE id='r'")
q("UPDATE runs SET status='STOPPING' WHERE id='r'")
claim = "UPDATE runs SET status='RUNNING' WHERE id='s'"
reject(claim)
q("UPDATE runs SET status='STOPPED' WHERE id='r'")
reject("UPDATE runs SET status='RUNNING' WHERE id='r'")
q(claim)
assert not q("PRAGMA foreign_key_check").fetchall()
api = json.loads(read('openapi.json'))
schemas = api['components']['schemas']
for schema in schemas.values():
    Validator.check_schema(schema)

def walk(item):
    if isinstance(item, dict):
        if '$ref' in item:
            assert item['$ref'].split('/')[-1] in schemas
        for child in item.values():
            walk(child)
    if isinstance(item, list):
        for child in item:
            walk(child)

walk(api)
v = Validator({'components': api['components'], **schemas['Submit']})
base = dict(experiment='e', release='v', parameters={}, seed=3)
train = dict(base, type='train', task='reach', algorithm='ppo', device='cuda:0')
evaluation = dict(base, type='evaluate', models=['m1','m2'], protocol='reach20')
v.validate(train)
v.validate(evaluation)
for bad in [dict(train, command='custom'), dict(train, seed=-1),
            dict(evaluation, models=['m1','m1']), dict(evaluation, models=['m1'])]:
    assert not v.is_valid(bad)
print(sys.version.split()[0], sqlite3.sqlite_version, len(api['paths']), 'paths: SQL and payload checks passed')

# Cross-document checks: use the committed schema and generated client, never a live database.
import re

paths = api["paths"]
mapped = {(method.lower(), path) for method, path in
          re.findall(r"(GET|POST) (/[a-zA-Z0-9/{}_-]+)", read("10-api-mapping.md"))}
operations = {(method, path) for path, methods in paths.items() for method in methods}
assert mapped == operations, mapped ^ operations
client = read("../RoboEval/frontend/src/api/generated.ts")
assert set(re.findall(r'^    "(/[^"]+)": \{', client, re.M)) == set(paths)
states = set(schemas["Run"]["properties"]["status"]["enum"])
ddl = read("schema.sql")
sql_states = re.search(r"CHECK\(status IN \(([^)]+)\)", ddl)[1]
assert states == set(re.findall(r"'([A-Z]+)'", sql_states))
assert states == set(re.findall(r'"([A-Z]+)"', re.search(r"status: [^;]+;", client)[0]))
atlas = read("architecture/atlas.md")
assert re.findall(r"^## A(\d\d) ", atlas, re.M) == [f"{i:02}" for i in range(1,21)]
state_chart = atlas.split("## A10 ")[1].split("## A11 ")[0]
edges = set(re.findall(r"^ +([A-Z]+) --> ([A-Z]+)", state_chart, re.M))
sql_edges = {(a, b) for a, targets in re.findall(r"OLD.status='([A-Z]+)' AND NEW.status IN \(([^)]+)\)", ddl)
             for b in re.findall(r"'([A-Z]+)'", targets)}
assert edges == sql_edges and len(edges) == 10
stream = paths["/runs/{id}/events/stream"]["get"]
assert stream["responses"]["200"]["content"]["text/event-stream"]["x-event-schema"]["$ref"] == "#/components/schemas/Event"
assert "text/event-stream" in client and "streamRunEvents" in client
for doc in [*root.glob("architecture/*.md"), *root.glob("adr/*.md")]:
    for link in re.findall(r"\]\(([^)]+)\)", doc.read_text(encoding="utf8")):
        if not link.startswith("https://"):
            assert (doc.parent / link.split("#")[0]).exists(), (doc, link)
print("Mapping, TypeScript, SSE, 8 states, 10 transitions, 20 diagrams and local links passed")
