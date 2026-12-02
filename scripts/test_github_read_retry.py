import io, json, unittest, urllib.error, urllib.request
from unittest import mock
import submission_branch as S

class FakeResponse:
    def __init__(self, raw): self.raw = raw
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def read(self, n): return self.raw

def opener(sequence):
    calls = []
    class O:
        def open(self, request, timeout=None):
            item = sequence[len(calls)]; calls.append(1)
            if isinstance(item, BaseException): raise item
            return FakeResponse(item)
    return O(), calls

ENV = dict(GITHUB_TOKEN='synthetic')
class RetryTests(unittest.TestCase):
    def run_read(self, sequence):
        o, calls = opener(sequence)
        with mock.patch.object(urllib.request, 'build_opener', return_value=o):
            try: return S.github_read('/x', ENV, sleep=lambda s: None), len(calls)
            except Exception as e: return e, len(calls)
    def test_truncated_body_then_good_succeeds(self):
        value, n = self.run_read([b'', b'{"ok": true}'])
        self.assertEqual((value, n), ({'ok': True}, 2))
    def test_transport_error_retries_but_is_bounded(self):
        value, n = self.run_read([urllib.error.URLError('x')] * 3)
        self.assertIsInstance(value, urllib.error.URLError); self.assertEqual(n, 3)
    def test_client_error_is_not_retried(self):
        err = urllib.error.HTTPError('u', 404, 'nf', {}, io.BytesIO(b''))
        value, n = self.run_read([err, b'{}'])
        self.assertIsInstance(value, urllib.error.HTTPError); self.assertEqual(n, 1)
    def test_valid_but_wrong_content_is_returned_not_retried(self):
        value, n = self.run_read([b'{"a": 1}', b'{"a": 2}'])
        self.assertEqual((value, n), ({'a': 1}, 1))
if __name__ == '__main__': unittest.main()
