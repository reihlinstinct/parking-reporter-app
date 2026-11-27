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
