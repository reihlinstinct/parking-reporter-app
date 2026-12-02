import io, json, unittest, urllib.error, urllib.request
from unittest import mock
import submission_branch as S

class FakeResponse:
    def __init__(self, raw): self.raw = raw; self.pos = 0
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def read(self, n=-1):
        # Honor the size argument like a real HTTP response: at most n bytes per call.
        chunk = self.raw[self.pos:] if n is None or n < 0 else self.raw[self.pos:self.pos + n]
        self.pos += len(chunk)
        return chunk

def opener(sequence):
    calls = []
    class O:
        def open(self, request, timeout=None):
            item = sequence[len(calls)]; calls.append(1)
            if isinstance(item, BaseException): raise item
            return FakeResponse(item)
    return O(), calls

ENV = dict(GITHUB_TOKEN='synthetic')
def http_error(code):
    return urllib.error.HTTPError('u', code, 'err', {}, io.BytesIO(b''))
class RetryTests(unittest.TestCase):
    def run_read(self, sequence):
        o, calls = opener(sequence)
        with mock.patch.object(urllib.request, 'build_opener', return_value=o):
            try: return S.github_read('/x', ENV, sleep=lambda s: None), len(calls)
            except Exception as e: return e, len(calls)
    def test_truncated_body_then_good_succeeds(self):
        value, n = self.run_read([b'', b'{"ok": true}'])
        self.assertEqual((value, n), ({'ok': True}, 2))
    def test_server_error_retries_then_succeeds(self):
        for code in (502, 503):
            value, n = self.run_read([http_error(code), b'{"ok": true}'])
            self.assertEqual((value, n), ({'ok': True}, 2))
    def test_server_error_stops_after_three_attempts_and_reraises(self):
        value, n = self.run_read([http_error(503)] * 3)
        self.assertIsInstance(value, urllib.error.HTTPError)
        self.assertEqual(value.code, 503); self.assertEqual(n, 3)
    def test_timeout_is_retried(self):
        value, n = self.run_read([TimeoutError('t'), b'{"ok": true}'])
        self.assertEqual((value, n), ({'ok': True}, 2))
    def test_timeout_stops_after_three_attempts_and_reraises(self):
        value, n = self.run_read([TimeoutError('t')] * 3)
        self.assertIsInstance(value, TimeoutError); self.assertEqual(n, 3)
    def test_oversize_body_is_refused_without_retry(self):
        value, n = self.run_read([b'x' * (2 * 1024 * 1024 + 2), b'{"ok": true}'])
        self.assertIsInstance(value, ValueError)
        self.assertEqual(str(value), 'source response too large'); self.assertEqual(n, 1)
    def test_transport_error_retries_but_is_bounded(self):
        value, n = self.run_read([urllib.error.URLError('x')] * 3)
        self.assertIsInstance(value, urllib.error.URLError); self.assertEqual(n, 3)
    def test_client_error_is_not_retried(self):
        value, n = self.run_read([http_error(404), b'{}'])
        self.assertIsInstance(value, urllib.error.HTTPError); self.assertEqual(n, 1)
    def test_valid_but_wrong_content_is_returned_not_retried(self):
        value, n = self.run_read([b'{"a": 1}', b'{"a": 2}'])
        self.assertEqual((value, n), ({'a': 1}, 1))
if __name__ == '__main__': unittest.main()
