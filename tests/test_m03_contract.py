"""No database is accessed by this suite. Strict input and HTTP rejection tests."""
from datetime import date
import unittest
from fastapi.testclient import TestClient
from ledger.app import make_app
from ledger.contracts import validate_expense
from ledger.repository import Settings

TODAY = date(2027, 1, 1)
VALID = {"amount_cents": 1250, "spent_on": TODAY.isoformat(), "note": "  午饭  "}


class ContractTests(unittest.TestCase):
    def setUp(self):
        # Valid HTTP requests belong in the real database suite, not here.
        self.client = TestClient(make_app(Settings("postgresql://127.0.0.1:1/unused"),
                                          business_today=lambda: TODAY))
        self.addCleanup(self.client.close)

    def reject(self, body, field, key="key"):
        res = self.client.post("/expenses", json=body, headers={"Idempotency-Key": key})
        self.assertEqual(res.status_code, 422, res.text)
        self.assertEqual(res.json()["error"]["code"], "VALIDATION_ERROR")
        self.assertIn(field, res.json()["error"]["fields"])

    def test_amount_types(self):
        for amount in (0, -1, 100000001, 1.0, True, False, "1250", None, [], {}):
            with self.subTest(amount=amount):
                self.reject(dict(VALID, amount_cents=amount), "amount_cents")

    def test_amount_lexical(self):
        for token in ("1e3", "1.0", "9" * 5000):
            with self.subTest(token=token[:10]):
                raw = '{"spent_on":"2027-01-01","amount_cents":' + token + '}'
                res = self.client.post("/expenses", content=raw, headers={
                    "Content-Type": "application/json", "Idempotency-Key": "key"})
                self.assertEqual(res.status_code, 422)

    def test_bad_dates(self):
        for value in ("2027-01-02", "2027-1-1", "2026-02-29", "20270101", None):
            self.reject(dict(VALID, spent_on=value), "spent_on")

    def test_note_and_extra(self):
        for value in ("a" * 201, "x\x00y", 1, [], {}):
            self.reject(dict(VALID, note=value), "note")
        self.reject(dict(VALID, extra=1), "extra")
        res = self.client.post("/expenses", content='{"spent_on":"2027-01-01","amount_cents":1,"note":"\\ud800"}',
                               headers={"Content-Type":"application/json","Idempotency-Key":"x"})
        self.assertEqual(res.status_code, 422)

    def test_headers_and_json_order(self):
        for key in ("", "a b", "!" , "x" * 65):
            self.reject(VALID, "Idempotency-Key", key)
        for media, raw, status, code in (
            ("text/plain", "bad", 415, "UNSUPPORTED_MEDIA_TYPE"),
            ("application/json; charset=latin1", "bad", 415, "UNSUPPORTED_MEDIA_TYPE"),
            ("application/json", "bad", 400, "INVALID_JSON"),
            ("application/json; charset=utf-8", "bad", 400, "INVALID_JSON"),
            ("application/json", "[]", 400, "INVALID_JSON"),
            ("application/json", '{"x":NaN}', 400, "INVALID_JSON"),
        ):
            res = self.client.post("/expenses", content=raw, headers={"Content-Type": media})
            self.assertEqual(res.status_code, status)
            self.assertEqual(res.headers["content-type"], "application/json; charset=utf-8")
            self.assertEqual(res.json()["error"]["code"], code)
        self.assertEqual(self.client.post("/expenses", json=VALID).status_code, 422)

    def test_query_rejections(self):
        for query in ("limit=0", "limit=101", "limit=+1", "offset=-1", "offset=2147483648",
                      "limit=1&limit=2", "limit[]=1", "limit[0]=1", "date_from=2027-1-1",
                      "date_from=2027-01-02&date_to=2027-01-01"):
            with self.subTest(query=query):
                self.assertEqual(self.client.get("/expenses?" + query).status_code, 422)

    def test_normalization_and_hash(self):
        one = validate_expense("key", VALID, TODAY)
        self.assertEqual(one.note, "午饭")
        self.assertEqual(one.fingerprint, "1f9d418f8d36c6e820bee3a3d6d887db43316849be8308144e3f26caefe1df27")
        for note in (None, "", "　 \t"):
            candidate = validate_expense("other", dict(VALID, note=note), TODAY)
            self.assertIsNone(candidate.note)
            self.assertEqual(candidate.fingerprint, validate_expense("key", dict(VALID, note=None), TODAY).fingerprint)
        self.assertEqual(validate_expense("key", dict(VALID, amount_cents=100000000), TODAY).amount_cents, 100000000)

    def test_openapi_and_settings(self):
        schema = self.client.get("/openapi.json").json()
        post = schema["paths"]["/expenses"]["post"]
        self.assertEqual(post["parameters"][0]["name"], "Idempotency-Key")
        self.assertIn("requestBody", post)
        self.assertEqual(set(post["responses"]), {"200", "201", "400", "409", "415", "422", "500"})
        self.assertEqual(len(schema["paths"]["/expenses"]["get"]["parameters"]), 4)
        self.assertNotIn("secret", repr(Settings("secret")))

    def test_business_timezone_installed(self):
        from ledger.contracts import today
        from datetime import datetime
        from zoneinfo import ZoneInfo
        self.assertEqual(today(), datetime.now(ZoneInfo("Asia/Shanghai")).date())

    def test_unknown_query_and_valid_boundaries(self):
        from starlette.datastructures import QueryParams
        from ledger.contracts import validate_query
        q = validate_query(QueryParams("date_from=2027-01-01&limit=001&offset=2147483647&other=x"))
        self.assertEqual((q.limit, q.offset, q.date_from), (1, 2147483647, TODAY))


if __name__ == "__main__":
    unittest.main(verbosity=2)
