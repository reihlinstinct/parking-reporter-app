import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import json
import threading
import unittest
import urllib.error
import urllib.request
import http.client

from mock_municipal.server import make_server, PREFIX


class MockMunicipalTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = make_server(0, "ok", 0.2)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        self.ctl("reset")

    def ctl(self, what, payload=None):
        if what == "stats":
            return json.load(urllib.request.urlopen(f"http://127.0.0.1:{self.port}/__mock/stats"))
        data = json.dumps({} if payload is None else payload).encode()
        with urllib.request.urlopen(urllib.request.Request(
                f"http://127.0.0.1:{self.port}/__mock/{what}", data=data, method="POST")) as response:
            response.read()

    def post(self, ep, body, key="k"):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{PREFIX}{ep}",
                                     data=json.dumps(body).encode(), method="POST",
                                     headers={"Ocp-Apim-Subscription-Key": key})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_happy_path(self):
        s, b = self.post("Login", {"UserName": "u", "Password": "p"})
        self.assertEqual((s, json.loads(b)["Success"]), (200, True))
        s, b = self.post("CreateCase", {"Token": "t", "x": 1})
        self.assertTrue(json.loads(b)["CaseNumberInCRM"].startswith("0000-"))

    def test_every_post_endpoint_rejects_non_object_json_without_side_effects(self):
        for endpoint in ["Login", "createupdatecontact", "CreateCase", "AddFileToCase"]:
            for body in [[], [1], None, True, 7, "synthetic"]:
                with self.subTest(endpoint=endpoint, body=body):
                    status, payload = self.post(endpoint, body)
                    self.assertEqual(status, 400)
                    self.assertIs(json.loads(payload)["Success"], False)
        # Rejected arrays must not mint tokens or consume case identifiers.
        self.assertEqual(json.loads(self.post("Login", {})[1])["Token"], "mock-token-1")
        self.assertEqual(json.loads(self.post("CreateCase", {})[1])["CaseIdInCRM"], "mock-case-1")

    def test_deeply_nested_json_returns_400(self):
        # Exceed the decoder's separate recursion limit on Python 3.12+ too.
        payload = b"[" * 100_000 + b"]" * 100_000
        with self.assertRaises(RecursionError):
            json.loads(payload)
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            c.request("POST", PREFIX + "CreateCase", payload,
                      {"Ocp-Apim-Subscription-Key": "k"})
            response = c.getresponse()
            self.assertEqual(response.status, 400)
            self.assertIs(json.loads(response.read())["Success"], False)
        finally:
            c.close()

    def test_missing_key_is_401(self):
        self.assertEqual(self.post("Login", {}, key="")[0], 401)

    def test_rate_limit_counts_one_request_only(self):
        self.ctl("scenario", {"mode": "rate_limit", "endpoint": "CreateCase", "count": 1})
        self.assertEqual(self.post("CreateCase", {"a": 1})[0], 429)
        self.assertEqual(self.ctl("stats")["requests"]["CreateCase"], 1)
        self.assertEqual(self.post("CreateCase", {"a": 2})[0], 200)  # count exhausted

    def test_bad_success_is_a_string(self):
        self.ctl("scenario", {"mode": "bad_success"})
        body = json.loads(self.post("Login", {})[1])
        self.assertEqual(body["Success"], "true")
        self.assertTrue(body["Token"])

    def test_duplicate_assumed(self):
        self.ctl("scenario", {"mode": "duplicate"})
        self.assertTrue(json.loads(self.post("CreateCase", {"a": 1})[1])["Success"])
        self.assertFalse(json.loads(self.post("CreateCase", {"a": 1})[1])["Success"])
        self.assertTrue(json.loads(self.post("CreateCase", {"a": 2})[1])["Success"])

    def test_catalog_schema_matches_client(self):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{PREFIX}GetSubjectCategories?token=mock-token",
                                     headers={"Ocp-Apim-Subscription-Key": "k"})
        with urllib.request.urlopen(req) as r:
            tree = json.load(r)
        self.assertEqual(tree[0]["categoryName"], "בדיקה")
        self.assertTrue(all(isinstance(n["subjectCode"], str) for n in tree[0]["children"]))
        self.assertEqual(self.post("GetSubjectCategories", {})[0], 405)

    def test_error_modes_and_malformed_body(self):
        for mode, status in [("server_error", 500), ("failure", 200), ("bad_json", 200)]:
            self.ctl("scenario", {"mode": mode})
            code, body = self.post("CreateCase", {})
            self.assertEqual(code, status)
            if mode == "bad_json":
                with self.assertRaises(ValueError):
                    json.loads(body)
            else:
                self.assertFalse(json.loads(body)["Success"])
        self.ctl("reset")
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        c.request("POST", PREFIX + "Login", b"not json", {"Ocp-Apim-Subscription-Key": "k"})
        self.assertEqual(c.getresponse().status, 400)
        c.close()

    def test_invalid_control_is_rejected(self):
        for payload in [{"mode": "unknown"}, {"delay": -1}, {"count": -1}, {"mode": []}, {"endpoint": []}, []]:
            with self.assertRaises(urllib.error.HTTPError) as caught:
                self.ctl("scenario", payload)
            self.assertEqual(caught.exception.code, 400)

    def test_redirect_is_only_local_and_slow_is_configurable(self):
        self.ctl("scenario", {"mode": "redirect"})
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        c.request("POST", PREFIX + "Login", b"{}", {"Ocp-Apim-Subscription-Key": "k"})
        r = c.getresponse()
        self.assertEqual((r.status, r.getheader("Location")), (302, "/__mock/redirect-target"))
        r.read(); c.close()
        self.assertEqual(self.ctl("stats")["requests"], {"Login": 1})
        # A follow-enabled test client reaches the counted local target.
        status, payload = self.post("Login", {})
        self.assertEqual((status, json.loads(payload)), (200, {"synthetic_redirect_target": True}))
        self.assertEqual(self.ctl("stats")["requests"], {"Login": 2, "RedirectTarget": 1})
        self.ctl("scenario", {"mode": "slow", "delay": 0.05})
        import time
        start = time.monotonic()
        self.assertEqual(self.post("Login", {})[0], 200)
        self.assertGreaterEqual(time.monotonic() - start, 0.04)

    def test_queued_case_attachment_strictness_lasts_until_reset(self):
        self.ctl("scenario", {"mode": "queued_case", "count": 1})
        self.assertEqual(self.post("CreateCase", {})[0], 200)
        # An ordinary CreateCase after the one queued response is not a reset.
        self.assertIn("CaseNumberInCRM", json.loads(self.post("CreateCase", {})[1]))
        unmatched = {"caseIdInCRM": "synthetic-unmatched", "webCaseIdInCRM": "synthetic-unmatched"}
        self.assertEqual(self.post("AddFileToCase", unmatched)[0], 422)
        self.ctl("reset")
        self.assertEqual(self.post("AddFileToCase", unmatched)[0], 200)

    def test_drop_closes_connection(self):
        self.ctl("scenario", {"mode": "drop"})
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        c.request("POST", PREFIX + "Login", b"{}", {"Ocp-Apim-Subscription-Key": "k"})
        with self.assertRaises(Exception):
            c.getresponse()


    def get(self, endpoint, key="k"):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{PREFIX}{endpoint}",
                                     headers={"Ocp-Apim-Subscription-Key": key})
        try:
            with urllib.request.urlopen(req) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as error:
            with error:
                return error.code, error.read()

    def test_cases_route_is_get_only_and_returns_synthetic_date_mix(self):
        endpoint = "GetContactCases/mock-token/100000000/000000018?from=2026-11-22&caseType=2"
        status, raw = self.get(endpoint)
        self.assertEqual(status, 200)
        data = json.loads(raw)
        self.assertIs(data["is_success"], True)
        self.assertNotIn("Success", data)
        self.assertEqual(len(data["incidents"]), 3)
        self.assertEqual(
            [row["ticketnumber"] for row in data["incidents"]],
            ["MOCK-CASE-TODAY", "MOCK-CASE-PRIOR-DAY", "MOCK-CASE-CROSSES-MIDNIGHT"],
        )
        self.assertEqual(data["incidents"][0]["createdon"], "2026-11-22T12:00:00+02:00")
        self.assertEqual(self.post(endpoint, {})[0], 405)
        self.assertEqual(self.get(endpoint, key="")[0], 401)
        self.assertEqual(self.ctl("stats")["requests"], {"GetContactCases": 2})

    def test_cases_reject_bad_route_and_query_without_writes(self):
        stem = "GetContactCases/mock-token/100000000/000000018"
        for endpoint in ["GetContactCases", stem + "/extra", stem.replace("000000018", "not-an-id")]:
            self.assertEqual(self.get(endpoint)[0], 404)
        for query in ["", "?from=bad&caseType=2", "?from=2026-02-30&caseType=2",
                      "?from=2026-1-1&caseType=2", "?from=2026-11-22&caseType=3",
                      "?from=2026-11-22&from=2026-11-21&caseType=2",
                      "?from=2026-11-22&caseType=2&unexpected=true"]:
            self.assertEqual(self.get(stem + query)[0], 400)
        self.assertNotIn("CreateCase", self.ctl("stats")["requests"])

    def test_cases_error_flags_use_the_reader_contract(self):
        endpoint = "GetContactCases/mock-token/100000000/000000018?from=2026-11-22&caseType=2"
        for mode, expected in [("bad_success", "true"), ("failure", False),
                               ("missing_success", None)]:
            self.ctl("scenario", {"mode": mode, "endpoint": "GetContactCases", "count": 1})
            data = json.loads(self.get(endpoint)[1])
            self.assertEqual(data.get("is_success"), expected)
            self.assertEqual(data["incidents"], [])
            self.assertNotIn("Success", data)
            self.assertIs(json.loads(self.get(endpoint)[1])["is_success"], True)

    def test_cases_specific_modes_do_not_consume_a_login_request(self):
        endpoint = "GetContactCases/mock-token/100000000/000000018?from=2026-11-22&caseType=2"
        for mode in ["bad_cases_list", "bad_case_item"]:
            self.ctl("scenario", {"mode": mode, "count": 1})
            self.assertIs(json.loads(self.post("Login", {})[1])["Success"], True)
            cases = json.loads(self.get(endpoint)[1])
            self.assertIs(cases["is_success"], True)
            self.assertEqual(cases["incidents"], "not-a-list" if mode == "bad_cases_list" else [None])

    def test_new_structural_modes_and_unauthorized(self):
        for mode in ["missing_success", "non_object", "missing_token", "unauthorized"]:
            self.ctl("scenario", {"mode": mode, "endpoint": "Login"})
            status, raw = self.post("Login", {})
            self.assertEqual(status, 401 if mode == "unauthorized" else 200)
            body = json.loads(raw)
            if mode == "missing_success": self.assertNotIn("Success", body)
            if mode == "non_object": self.assertIsNone(body)
            if mode == "missing_token":
                self.assertIs(body["Success"], True)
                self.assertNotIn("Token", body)

    def test_oversized_mode_is_valid_success_json_past_the_limit(self):
        self.ctl("scenario", {"mode": "oversized", "endpoint": "Login"})
        status, raw = self.post("Login", {})
        self.assertEqual(status, 200)
        self.assertGreater(len(raw), 16 * 1024 * 1024)
        self.assertIs(json.loads(raw)["Success"], True)
        self.assertTrue(json.loads(raw)["Token"])

    def test_readiness_file_is_atomic_and_exclusive(self):
        import tempfile
        from pathlib import Path
        from mock_municipal.server import publish_ready
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ready.json"
            origin = f"http://127.0.0.1:{self.port}"
            publish_ready(path, origin)
            data = path.read_bytes()
            self.assertEqual(json.loads(data), {"base_url": origin + PREFIX, "control_url": origin})
            with self.assertRaises(FileExistsError): publish_ready(path, origin)
            self.assertEqual(path.read_bytes(), data)
            alias = Path(tmp) / "alias.json"
            alias.symlink_to(path)
            with self.assertRaises(FileExistsError): publish_ready(alias, origin)
            self.assertEqual(path.read_bytes(), data)

    def test_documented_queued_case_variant_keeps_the_exact_identifier_pair(self):
        self.ctl("scenario", {"mode": "queued_case", "count": 1})
        self.assertIs(json.loads(self.post("Login", {})[1])["Success"], True)
        status, raw = self.post("CreateCase", {})
        receipt = json.loads(raw)
        self.assertEqual(status, 200)
        self.assertIs(receipt["Success"], True)
        self.assertEqual(receipt["CaseIdInCRM"], "00000000-0000-0000-0000-000000000000")
        self.assertEqual(receipt["WebCaseIdInCRM"], "mock-web-1")
        self.assertNotIn("CaseNumberInCRM", receipt)
        # Copying the web ID over the zero CRM ID must not accidentally pass.
        for crm, web in [("mock-web-1", "mock-web-1"), (receipt["CaseIdInCRM"], "wrong-web"), (None, [])]:
            self.assertEqual(self.post("AddFileToCase", {"caseIdInCRM": crm, "webCaseIdInCRM": web})[0], 422)
        self.assertEqual(self.post("AddFileToCase", {"caseIdInCRM": receipt["CaseIdInCRM"],
                                                   "webCaseIdInCRM": receipt["WebCaseIdInCRM"]})[0], 200)

    def test_cli_port_zero_publishes_a_live_server_and_cleans_up(self):
        import subprocess
        import tempfile
        import time
        from pathlib import Path
        script = Path(__file__).resolve().parents[1] / "tools/mock_municipal/server.py"
        with tempfile.TemporaryDirectory() as tmp:
            ready = Path(tmp) / "ready.json"
            process = subprocess.Popen([sys.executable, str(script), "--port", "0", "--ready-file", str(ready)],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                deadline = time.monotonic() + 10
                while not ready.exists() and time.monotonic() < deadline and process.poll() is None:
                    time.sleep(0.01)
                data = json.loads(ready.read_bytes())
                self.assertTrue(data["base_url"].startswith("http://127.0.0.1:"))
                with urllib.request.urlopen(data["control_url"] + "/__mock/stats", timeout=2) as response:
                    self.assertEqual(json.load(response)["requests"], {})
            finally:
                process.terminate()
                try: process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill(); process.wait(timeout=3)


if __name__ == "__main__":
    unittest.main()
