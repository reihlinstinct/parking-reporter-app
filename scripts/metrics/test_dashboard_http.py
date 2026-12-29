"""HTTP failures stay failures; diagnostics contain only fixed bounded fields."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

spec = importlib.util.spec_from_file_location("dashboard_http", Path(__file__).with_name("dashboard.py"))
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)

class HttpDiagnostics(unittest.TestCase):
    def failure(self, code, headers):
        secret = "CANARY_PRIVATE"
        error = HTTPError("https://example.invalid/" + secret, code, secret, headers, io.BytesIO(secret.encode()))
        output = io.StringIO()
        with patch.object(d.urllib.request, "urlopen", side_effect=error) as call:
            with contextlib.redirect_stdout(output), self.assertRaises(HTTPError):
                d.request("https://example.invalid/" + secret, secret)
        self.assertEqual(1, call.call_count)
        self.assertNotIn(secret, output.getvalue())
        self.assertNotIn("example.invalid", output.getvalue())
        return json.loads(output.getvalue().removeprefix("METRICS_API_FAILURE "))

    def run_transient(self, responses, *, data=None, method=None):
        output = io.StringIO()
        with patch.object(d.urllib.request, 'urlopen', side_effect=responses) as call:
            with contextlib.redirect_stdout(output), patch.object(d.time, 'sleep') as delay:
                if isinstance(responses[-1], HTTPError):
                    with self.assertRaises(HTTPError) as raised:
                        d.request('https://example.invalid/CANARY_PRIVATE', 'CANARY_PRIVATE',
                                  data, method, operation='test_operation')
                    self.assertIs(raised.exception, responses[-1])
                else:
                    self.assertEqual({'ok': True}, d.request(
                        'https://example.invalid/CANARY_PRIVATE', 'CANARY_PRIVATE',
                        data, method, operation='test_operation'))
        self.assertNotIn('CANARY_PRIVATE', output.getvalue())
        self.assertNotIn('example.invalid', output.getvalue())
        return call, delay, [(line.split(' ', 1)[0], json.loads(line.split(' ', 1)[1]))
                             for line in output.getvalue().splitlines()]

    @staticmethod
    def upstream_error(code, headers=None):
        return HTTPError('https://example.invalid/CANARY_PRIVATE', code, 'CANARY_PRIVATE',
                         headers, io.BytesIO(b'CANARY_PRIVATE'))

    def test_500_read_retries_once_and_keeps_fixed_operation(self):
        call, delay, logs = self.run_transient([self.upstream_error(500), io.BytesIO(b'{"ok":true}')])
        self.assertEqual(call.call_count, 2)
        self.assertIs(call.call_args_list[0].args[0], call.call_args_list[1].args[0])
        delay.assert_called_once_with(2)
        self.assertEqual(logs, [('METRICS_API_RETRY', {'operation':'test_operation', 'status':500,
                                                     'category':'http_error'})])

    def test_repeated_500_fails_after_one_retry(self):
        call, delay, logs = self.run_transient([self.upstream_error(500), self.upstream_error(500)])
        self.assertEqual(call.call_count, 2)
        delay.assert_called_once_with(2)
        self.assertEqual([key for key, _ in logs], ['METRICS_API_RETRY', 'METRICS_API_FAILURE'])

    def test_writes_and_retry_after_are_not_replayed(self):
        for data, method, headers in (({}, None, None), ({}, 'PATCH', None),
                                      (None, 'DELETE', None), (None, 'GET', {'Retry-After':'60'})):
            with self.subTest(method=method, headers=headers):
                call, delay, logs = self.run_transient([self.upstream_error(503, headers)],
                                                       data=data, method=method)
                call.assert_called_once()
                delay.assert_not_called()
                self.assertEqual([key for key, _ in logs], ['METRICS_API_FAILURE'])

    def test_preflight_does_not_measure_or_publish(self):
        with patch.object(d, "previous", return_value={}) as previous, patch.object(d, "measure") as measure, patch.object(d, "publish") as publish:
            with patch.object(d, "__name__", "dashboard_http"), patch("sys.argv", ["dashboard.py", "--repo", "reihlinstinct/parking-reporter-app", "--platform", "android", "--api-preflight"]):
                with contextlib.redirect_stdout(io.StringIO()):
                    d.main()
            previous.assert_called_once()
            measure.assert_not_called()
            publish.assert_not_called()

    def test_primary_rate_limit(self):
        value = self.failure(403, {"X-RateLimit-Remaining":"0", "X-RateLimit-Reset":"1795676400", "X-RateLimit-Resource":"core"})
        self.assertEqual(value, {"status":403,"remaining":0,"reset":1795676400,"resource":"core","category":"primary_rate_limit"})

    def test_retry_after_is_not_silent_retry(self):
        self.assertEqual(self.failure(403, {"Retry-After":"60"})["category"], "retry_after")

    def test_unknown_forbidden_is_not_called_permission_failure(self):
        self.assertEqual(self.failure(403, {})["category"], "forbidden_unclassified")

    def test_untrusted_headers_are_not_printed(self):
        value = self.failure(403, {"X-RateLimit-Remaining":"secret", "Retry-After":"9"*13, "X-RateLimit-Reset":"١٢", "X-RateLimit-Resource":"CANARY_PRIVATE"})
        self.assertEqual(value, {"status":403,"category":"forbidden_unclassified"})

    def test_404_remains_http_error_for_previous_handler(self):
        self.assertEqual(self.failure(404, None), {"status":404,"category":"http_error"})

if __name__ == "__main__":
    unittest.main()
