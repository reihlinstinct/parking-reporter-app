"""Real bounded-reader HTTP integration with the shared synthetic Python server.

Only BASE is patched in the imported library. The production CLI, URL constant,
credentials, explicit invocation-day/expiry fence, no-redirect policy and write prohibition are unchanged.
"""
from datetime import datetime, timezone
import http.client
import json
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "scripts"))
from mock_municipal.server import make_server, PREFIX
import case_readonly as reader

NOW = datetime(2026, 11, 22, 12, tzinfo=timezone.utc)
EXPIRED = datetime(2026, 11, 23, 12, tzinfo=timezone.utc)


class SharedMunicipalReaderHttpTest(unittest.TestCase):
    env = dict(REPORTER_ID_NUMBER="000000018", J106_SUBSCRIPTION_KEY="synthetic-key",
               J106_APP_USERNAME="synthetic-user", J106_APP_PASSWORD="synthetic-password",
               READ_DAY="2026-11-22", READ_EXPIRES_AT="2026-11-22T18:00:00+02:00")

    @classmethod
    def setUpClass(cls):
        cls.server = make_server(0)
        cls.origin = "http://127.0.0.1:%d" % cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)

    def setUp(self):
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), reader.NoRedirect())
        self.control("reset", {})

    def control(self, path, payload=None):
        data = None if payload is None else json.dumps(payload).encode()
        request = urllib.request.Request(self.origin + "/__mock/" + path, data=data,
                                         method="GET" if data is None else "POST")
        with self.opener.open(request, timeout=3) as response:
            return json.load(response)

    def counts(self):
        return self.control("stats")["requests"]

    def read(self, clock=lambda: NOW):
        with patch.object(reader, "BASE", self.origin + PREFIX):
            return reader.run(self.env, self.opener, clock=clock)

    def test_real_login_then_get_retains_only_the_authorized_jerusalem_day(self):
        result = self.read()
        self.assertEqual(result["date"], "2026-11-22")
        self.assertEqual(result["total_records"], 3)
        self.assertEqual(result["excluded_records"], 2)
        self.assertEqual([row["ticketnumber"] for row in result["day_records"]], ["MOCK-CASE-TODAY"])
        self.assertEqual(self.counts(), {"Login": 1, "GetContactCases": 1})

    def test_login_invalid_responses_never_reach_case_get_or_any_write(self):
        modes = ["bad_success", "missing_success", "failure", "missing_token", "bad_json",
                 "non_object", "oversized", "unauthorized", "rate_limit", "server_error", "redirect", "drop"]
        for mode in modes:
            with self.subTest(mode=mode):
                self.control("reset", {})
                self.control("scenario", {"mode": mode, "endpoint": "Login", "count": 1})
                expected = self.expected_failure(mode)
                with self.assertRaises(expected): self.read()
                # count=1 would make a retry succeed. Nothing beyond Login is allowed.
                self.assertEqual(self.counts(), {"Login": 1})

    def test_case_invalid_responses_do_not_retry_get_or_call_write_endpoints(self):
        modes = ["bad_success", "missing_success", "failure", "bad_json", "non_object", "oversized",
                 "bad_cases_list", "bad_case_item", "unauthorized", "rate_limit", "server_error", "redirect", "drop"]
        for mode in modes:
            with self.subTest(mode=mode):
                self.control("reset", {})
                self.control("scenario", {"mode": mode, "endpoint": "GetContactCases", "count": 1})
                with self.assertRaises(self.expected_failure(mode)): self.read()
                self.assertEqual(self.counts(), {"Login": 1, "GetContactCases": 1})

    @staticmethod
    def expected_failure(mode):
        if mode in {"unauthorized", "rate_limit", "server_error", "redirect"}:
            return urllib.error.HTTPError
        if mode == "drop": return (OSError, http.client.RemoteDisconnected)
        # The pre-diagnostic main reader raises AttributeError for null; the
        # separately reviewed diagnostic fix turns this into an explicit
        # ValueError subclass. Both are failures, never success or retained data.
        if mode == "non_object": return (ValueError, AttributeError)
        return ValueError

    def test_http_statuses_are_preserved_without_following_redirect(self):
        for mode, status in [("unauthorized", 401), ("rate_limit", 429), ("server_error", 500), ("redirect", 302)]:
            with self.subTest(mode=mode):
                self.control("reset", {})
                self.control("scenario", {"mode": mode, "endpoint": "GetContactCases", "count": 1})
                with self.assertRaises(urllib.error.HTTPError) as failure: self.read()
                try: self.assertEqual(failure.exception.code, status)
                finally: failure.exception.close()
                self.assertEqual(self.counts(), {"Login": 1, "GetContactCases": 1})

    def test_expired_authority_fails_before_any_actual_http_request(self):
        with self.assertRaises(ValueError): self.read(clock=lambda: EXPIRED)
        self.assertEqual(self.counts(), {})

    def test_midnight_after_login_stops_before_get(self):
        times = iter([NOW, EXPIRED])
        with self.assertRaises(ValueError): self.read(clock=lambda: next(times))
        self.assertEqual(self.counts(), {"Login": 1})

    def test_midnight_after_get_returns_no_result(self):
        times = iter([NOW, NOW, EXPIRED])
        with self.assertRaises(ValueError): self.read(clock=lambda: next(times))
        self.assertEqual(self.counts(), {"Login": 1, "GetContactCases": 1})

    def test_only_an_explicit_second_library_call_can_consume_recovery(self):
        self.control("scenario", {"mode": "rate_limit", "endpoint": "GetContactCases", "count": 1})
        with self.assertRaises(urllib.error.HTTPError) as failure: self.read()
        failure.exception.close()
        self.assertEqual(self.counts(), {"Login": 1, "GetContactCases": 1})
        self.assertEqual(len(self.read()["day_records"]), 1)
        self.assertEqual(self.counts(), {"Login": 2, "GetContactCases": 2})


if __name__ == "__main__":
    unittest.main()
