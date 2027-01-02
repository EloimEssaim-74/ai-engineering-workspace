"""Only run through infra/verify_m03.py against its newly created database."""
import json
from datetime import date, datetime
from pathlib import Path
import os
import unittest
from uuid import UUID

from fastapi.testclient import TestClient
from ledger.app import make_app
from ledger.repository import Settings, connect, project

ROOT = Path(__file__).resolve().parents[1]
TODAY = date(2027, 1, 1)
VALID = {"amount_cents": 1250, "spent_on": TODAY.isoformat(), "note": "  午饭  "}


def typed(row):
    out = dict(row)
    for field in ("expense_id", "id"):
        if field in out and isinstance(out[field], str):
            out[field] = UUID(out[field])
    out["spent_on"] = date.fromisoformat(out["spent_on"])
    out["created_at"] = datetime.fromisoformat(out["created_at"])
    return out


class PostgresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.settings = Settings.from_env()
        token = os.environ.get("P04_M03_TEST_TOKEN")
        if not token:
            raise RuntimeError("Use isolated M03 launcher")
        with connect(cls.settings) as conn:
            identity = conn.execute("""SELECT current_database() AS db,
                shobj_description(oid, 'pg_database') AS marker FROM pg_database
                WHERE datname=current_database()""").fetchone()
            if identity != {"db": "p04_test", "marker": "p04-m03:" + token}:
                raise RuntimeError("Refusing to modify a database outside the current test run")

    def setUp(self):
        with connect(self.settings) as conn:
            conn.execute("TRUNCATE expense_audit, expenses RESTART IDENTITY")
        self.client = TestClient(make_app(self.settings, business_today=lambda: TODAY),
                                 raise_server_exceptions=False)
        self.addCleanup(self.client.close)

    def snapshot(self):
        # Fresh independent connection, reads only committed rows.
        with connect(self.settings) as conn:
            return (conn.execute("SELECT * FROM expenses ORDER BY id").fetchall(),
                    conn.execute("SELECT * FROM expense_audit ORDER BY id").fetchall())

    def seed(self, prior):
        with connect(self.settings) as conn:
            for row in prior.get("expenses", []):
                conn.execute("""INSERT INTO expenses
                    (id,idempotency_key,payload_sha256,amount_cents,spent_on,note,created_at)
                    VALUES (%(id)s,%(idempotency_key)s,%(payload_sha256)s,%(amount_cents)s,
                            %(spent_on)s,%(note)s,%(created_at)s)""", typed(row))
            for row in prior.get("expense_audit", []):
                conn.execute("""INSERT INTO expense_audit
                    (id,expense_id,event_type,amount_cents,spent_on,note,idempotency_key,payload_sha256,created_at)
                    VALUES (%(id)s,%(expense_id)s,%(event_type)s,%(amount_cents)s,%(spent_on)s,
                            %(note)s,%(idempotency_key)s,%(payload_sha256)s,%(created_at)s)""", typed(row))

    def post(self, key, body=VALID):
        return self.client.post("/expenses", headers={"Idempotency-Key": key}, json=body)

    def test_all_contract_examples(self):
        files = sorted((ROOT / "examples").glob("[0-9][0-9]_*.json"))
        self.assertEqual(len(files), 13)
        for path in files:
            with self.subTest(example=path.name):
                with connect(self.settings) as conn:
                    conn.execute("TRUNCATE expense_audit, expenses RESTART IDENTITY")
                fixture = json.loads(path.read_text(encoding="utf8"))
                self.assertEqual(fixture["clock"]["business_today"], TODAY.isoformat())
                self.seed(fixture["prior_state"])
                before = self.snapshot()
                req, expected = fixture["request"], fixture["expected"]
                kwargs = {}
                if "body" in req:
                    kwargs["json"] = req["body"]
                result = self.client.request(req["method"], req["path"], headers=req.get("headers"),
                                             params=req.get("query"), **kwargs)
                self.assertEqual(result.status_code, expected["status"], result.text)
                self.assertEqual(result.headers["content-type"], expected["response_headers"]["Content-Type"])
                after = self.snapshot()
                self.assertEqual([len(a)-len(b) for a,b in zip(after,before)],
                                 [expected["db_delta"][k] for k in ("expenses","expense_audit")])
                if "error" in expected:
                    err = result.json()["error"]
                    self.assertEqual(err["code"], expected["error"]["code"])
                    self.assertEqual(set(err["fields"]), set(expected["error"]["fields"]))
                    self.assertEqual(after, before)
                elif expected["status"] == 201:
                    body = result.json()
                    self.assertEqual(str(UUID(body["id"])), body["id"])
                    self.assertRegex(body["created_at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}Z$")
                    self.assertEqual(body, dict(expected["body"], id=body["id"], created_at=body["created_at"]))
                    expense, audit = after[0][0], after[1][0]
                    self.assertEqual(project(expense), body)
                    self.assertEqual(expense["payload_sha256"], expected["payload_sha256"])
                    self.assertEqual(audit["expense_id"], expense["id"])
                    for k in ("amount_cents","spent_on","note","idempotency_key","payload_sha256","created_at"):
                        self.assertEqual(expense[k], audit[k], k)
                    self.assertEqual(audit["event_type"], "expense_created")
                else:
                    self.assertEqual(result.json(), expected["body"])
                    self.assertEqual(after, before)
                print("PASS fixture", path.stem)

    def test_replay_conflict_and_validation_before_lookup(self):
        created = self.post("same")
        self.assertEqual(created.status_code, 201, created.text)
        before = self.snapshot()
        self.assertEqual(tuple(map(len, before)), (1, 1))
        replay = self.post("same", dict(VALID, note="午饭"))
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(created.json(), replay.json())
        self.assertEqual(self.post("same", dict(VALID, amount_cents=1300)).status_code, 409)
        self.assertEqual(self.post("same", dict(VALID, amount_cents=False)).status_code, 422)
        self.assertEqual(self.snapshot(), before)

    def test_second_insert_failure_then_retry(self):
        self.assertEqual(self.client.get("/health").json(), {"status": "ok"})
        before = self.snapshot()
        with connect(self.settings) as conn:
            conn.execute("""CREATE FUNCTION p04_m03_fail_audit() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN
                    IF NOT EXISTS (SELECT FROM expenses WHERE id=NEW.expense_id) THEN
                        RAISE EXCEPTION 'missing first insert';
                    END IF;
                    RAISE EXCEPTION 'synthetic audit failure';
                END $$""")
            conn.execute("""CREATE TRIGGER p04_m03_fail BEFORE INSERT ON expense_audit
                FOR EACH ROW EXECUTE FUNCTION p04_m03_fail_audit()""")
        try:
            failed = self.post("retry")
            self.assertEqual(failed.status_code, 500, failed.text)
            self.assertEqual(failed.json()["error"]["code"], "INTERNAL_ERROR")
            self.assertNotIn("synthetic audit failure", failed.text)
            self.assertEqual(self.snapshot(), before)
        finally:
            with connect(self.settings) as conn:
                conn.execute("DROP TRIGGER p04_m03_fail ON expense_audit")
                conn.execute("DROP FUNCTION p04_m03_fail_audit()")
        retry = self.post("retry")
        self.assertEqual(retry.status_code, 201, retry.text)
        self.assertEqual(tuple(map(len, self.snapshot())), (1, 1))
        replay = self.post("retry")
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(replay.json(), retry.json())
        self.assertEqual(tuple(map(len, self.snapshot())), (1, 1))

    def test_uvicorn_loopback_startup(self):
        import socket
        import threading
        import time
        import httpx
        import uvicorn

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            sock.listen()
            server = uvicorn.Server(uvicorn.Config(
                make_app(self.settings), log_level="warning", access_log=False,
                timeout_graceful_shutdown=5,
            ))
            thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
            thread.start()
            try:
                deadline = time.monotonic() + 10
                while not server.started and thread.is_alive() and time.monotonic() < deadline:
                    time.sleep(0.05)
                self.assertTrue(server.started, "Uvicorn startup failed")
                with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=5) as client:
                    health = client.get("/health")
                    self.assertEqual(health.status_code, 200, health.text)
                    self.assertEqual(health.json(), {"status": "ok"})
                    self.assertEqual(client.get("/expenses").json(), {"items": [], "total": 0})
                print(f"PASS Uvicorn loopback startup port={port}")
            finally:
                server.should_exit = True
                thread.join(timeout=10)
                if thread.is_alive():
                    server.force_exit = True
                    thread.join(timeout=5)
                self.assertFalse(thread.is_alive(), "Uvicorn failed to stop")

    def test_date_filters_and_empty_page(self):
        self.assertEqual(self.client.get("/expenses").json(), {"items": [], "total": 0})
        for key, day in (("a","2026-12-31"), ("b","2027-01-01")):
            self.assertEqual(self.post(key, dict(VALID, spent_on=day)).status_code, 201)
        self.assertEqual(self.client.get("/expenses?date_to=2026-12-31").json()["total"], 1)
        self.assertEqual(self.client.get("/expenses?date_from=2027-01-01").json()["total"], 1)
        self.assertEqual(self.client.get("/expenses?offset=2147483647").json(), {"items": [], "total": 2})
        self.assertEqual(self.client.get("/expenses?limit=0").status_code, 422)


if __name__ == "__main__":
    unittest.main(verbosity=2)
