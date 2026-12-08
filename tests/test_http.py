from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import http.client
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest

from app import MAX_BODY_BYTES
from tests.support import EXAMPLE, live_server


def exchange(server, method, route, data=None, extra_headers=None):
    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=7)
    try:
        headers = dict(extra_headers or {})
        if data is not None:
            headers["Content-Type"] = "application/json"
        body = None if data is None else json.dumps(data, ensure_ascii=False).encode()
        connection.request(method, route, body=body, headers=headers)
        response = connection.getresponse()
        content = response.read()
        if response.getheader("Content-Type").startswith("application/json"):
            content = json.loads(content)
        return response.status, content, dict(response.getheaders())
    finally:
        connection.close()


class HttpFlowTest(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        temp = stack.enter_context(TemporaryDirectory())
        self.db = Path(temp) / "arsip.sqlite3"
        self.server = stack.enter_context(live_server(self.db))

    def request(self, method, path, data=None, headers=None):
        status, payload, _ = exchange(self.server, method, path, data, headers)
        return status, payload

    def test_http_assets_and_rejected_origin(self):
        status, html, headers = exchange(self.server, "GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"Normalisasi basis data", html)
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertEqual(self.request("GET", "/", headers={"Host": "halaman-lain.example"})[0], 400)
        self.assertEqual(self.request(
            "POST", "/api/arsip", EXAMPLE, {"Origin": "https://halaman-lain.example"},
        )[0], 403)
        self.assertEqual(self.request("GET", "/api/arsip")[1], {"items": []})

    def test_analysis_closure_and_invalid_seed_through_http(self):
        status, result = self.request("POST", "/api/analisis", EXAMPLE)
        self.assertEqual(status, 200)
        self.assertEqual(len(result["keys"]), 2)
        self.assertTrue(result["is_3nf"])
        self.assertFalse(result["is_bcnf"])
        status, closure = self.request("POST", "/api/penutupan", {**result["schema"], "seed": "TUTOR"})
        self.assertEqual(status, 200)
        self.assertFalse(closure["superkey"])
        self.assertEqual(closure["steps"][0]["added"], "MODUL")
        status, error = self.request("POST", "/api/penutupan", {**EXAMPLE, "seed": "TIDAK_ADA"})
        self.assertEqual((status, error["field"]), (422, "seed"))

    def test_rejected_save_preserves_snapshot_even_on_new_server(self):
        status, record = self.request("POST", "/api/arsip", EXAMPLE)
        self.assertEqual(status, 201)
        url = "/api/arsip/" + str(record["id"])
        before = self.request("GET", url)
        status, bad = self.request("POST", "/api/arsip", {**EXAMPLE, "dependencies": "TUTOR -> RUANG"})
        self.assertEqual((status, bad["field"]), (422, "dependencies"))
        status, duplicate = self.request("POST", "/api/arsip", {**EXAMPLE, "name": "penempatan TUTOR"})
        self.assertEqual((status, duplicate["field"]), (409, "name"))
        with live_server(self.db) as restarted:
            self.assertEqual(exchange(restarted, "GET", url)[:2], before)
            self.assertEqual(len(exchange(restarted, "GET", "/api/arsip")[1]["items"]), 1)
        self.assertEqual(self.request("DELETE", url), (200, {"deleted": True}))
        self.assertEqual(self.request("GET", url)[0], 404)

    def test_two_concurrent_saves_with_same_name_commit_only_once(self):
        barrier = Barrier(2)

        def save(name):
            barrier.wait(timeout=3)
            return self.request("POST", "/api/arsip", {**EXAMPLE, "name": name})[0]

        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = list(pool.map(save, ["Satu nama", "SATU NAMA"]))
        self.assertEqual(sorted(codes), [201, 409])
        self.assertEqual(len(self.request("GET", "/api/arsip")[1]["items"]), 1)

    def test_oversize_requests_and_unsupported_body_get_specific_errors(self):
        self.assertEqual(self.request("POST", "/api/analisis", {"attributes": "A" * MAX_BODY_BYTES})[0], 413)
        self.assertEqual(self.request("POST", "/api/arsip")[0], 415)
        self.assertEqual(self.request("GET", "/api/arsip")[1], {"items": []})
