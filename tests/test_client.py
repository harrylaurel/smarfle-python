import hashlib
import hmac
import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from smarfle import Smarfle, SmarfleError, verify_webhook_signature  # noqa: E402

CALLS = []


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, status, body, headers=None):
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _handle(self, method):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length)) if length else None
        CALLS.append({"method": method, "path": u.path, "query": q, "body": body, "headers": dict(self.headers)})
        p = u.path
        if method == "GET" and p == "/api/v1/me":
            return self._send(200, {"object": "account", "business": {"id": "b1", "name": "Demo", "timezone": None}, "key": {"name": "k", "scope": "read"}})
        if method == "GET" and p == "/api/v1/jobs":
            if q.get("cursor") == ["c2"]:
                return self._send(200, {"object": "list", "data": [{"id": "j3"}], "has_more": False, "next_cursor": None})
            return self._send(200, {"object": "list", "data": [{"id": "j1"}, {"id": "j2"}], "has_more": True, "next_cursor": "c2"})
        if method == "GET" and p == "/api/v1/customers":
            return self._send(200, {"object": "list", "data": [], "has_more": False, "next_cursor": None})
        if method == "POST" and p == "/api/v1/customers":
            if body.get("email") == "dupe@example.com":
                return self._send(409, {"error": {"code": "conflict", "message": "A customer with this email already exists.", "existing_id": "c9"}})
            return self._send(201, dict(id="c1", object="customer", **body))
        if method == "GET" and p == "/api/v1/services":
            return self._send(429, {"error": {"code": "rate_limited", "message": "Too many requests."}}, {"Retry-After": "60"})
        if method == "DELETE" and p == "/api/v1/webhooks/a%2Fb":
            return self._send(200, {"id": "a/b", "object": "webhook", "deleted": True})
        return self._send(404, {"error": {"code": "not_found", "message": "no route"}})

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def do_DELETE(self):
        self._handle("DELETE")


class ClientTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}/api/v1"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        CALLS.clear()
        self.s = Smarfle(api_key="smk_test", base_url=self.base)

    def test_account_and_auth_header(self):
        me = self.s.account.get()
        self.assertEqual(me["business"]["name"], "Demo")
        self.assertEqual(CALLS[0]["headers"]["Authorization"], "Bearer smk_test")
        self.assertTrue(CALLS[0]["headers"]["User-Agent"].startswith("smarfle-python/"))

    def test_list_filters(self):
        self.s.customers.list(status="active", q="jane", email=None, limit=50)
        q = CALLS[0]["query"]
        self.assertEqual(q["status"], ["active"])
        self.assertEqual(q["limit"], ["50"])
        self.assertNotIn("email", q)

    def test_list_all_paginates(self):
        ids = [j["id"] for j in self.s.jobs.list_all(status="scheduled")]
        self.assertEqual(ids, ["j1", "j2", "j3"])
        self.assertEqual(len(CALLS), 2)
        self.assertEqual(CALLS[1]["query"]["status"], ["scheduled"])

    def test_create(self):
        c = self.s.customers.create(first_name="Jane", email="jane@example.com", phone=None)
        self.assertEqual(c["id"], "c1")
        self.assertEqual(CALLS[0]["body"], {"first_name": "Jane", "email": "jane@example.com"})

    def test_errors(self):
        with self.assertRaises(SmarfleError) as ctx:
            self.s.customers.create(first_name="Jane", email="dupe@example.com")
        self.assertEqual(ctx.exception.status, 409)
        self.assertEqual(ctx.exception.code, "conflict")
        self.assertEqual(ctx.exception.existing_id, "c9")
        with self.assertRaises(SmarfleError) as ctx2:
            self.s.services.list()
        self.assertEqual(ctx2.exception.code, "rate_limited")
        self.assertEqual(ctx2.exception.retry_after, 60)

    def test_id_quoting(self):
        self.assertTrue(self.s.webhooks.delete("a/b")["deleted"])

    def test_network_error(self):
        s = Smarfle(api_key="smk_test", base_url="http://127.0.0.1:9/api/v1", timeout=2)
        with self.assertRaises(SmarfleError) as ctx:
            s.account.get()
        self.assertEqual(ctx.exception.code, "network_error")

    def test_missing_key(self):
        saved = os.environ.pop("SMARFLE_API_KEY", None)
        try:
            with self.assertRaises(ValueError):
                Smarfle()
        finally:
            if saved is not None:
                os.environ["SMARFLE_API_KEY"] = saved


class WebhookTest(unittest.TestCase):
    def test_verify(self):
        body = b'{"event":"invoice.paid","data":{"id":"i1"}}'
        secret = "whsec_test"
        sig = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        self.assertTrue(verify_webhook_signature(body, sig, secret))
        self.assertTrue(verify_webhook_signature(body.decode(), sig.upper(), secret))
        self.assertFalse(verify_webhook_signature(body + b" ", sig, secret))
        self.assertFalse(verify_webhook_signature(body, None, secret))


if __name__ == "__main__":
    unittest.main()
