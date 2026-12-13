import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fetch_live_batch import NoRedirect, stage


class Opener:
    def __init__(self, payload=b'synthetic zip bytes', error=None):
        self.payload, self.error = payload, error
        self.calls = []

    def open(self, request, timeout):
        self.calls.append((request, timeout))
        if self.error:
            raise self.error
        return io.BytesIO(self.payload)


class FetchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dest = Path(self.tmp.name) / 'private' / 'input.zip'
        self.env = dict(BATCH_PRIVATE_REF='a'*40, BATCH_PRIVATE_PATH='batches/synthetic/input.zip',
                        BATCH_APPROVED_OUTER_SHA256=hashlib.sha256(b'synthetic zip bytes').hexdigest(),
                        PRIVATE_LOOKUP_READ_TOKEN='synthetic-not-a-real-secret')

    def test_trial_encrypted_only_refuses_plain_before_network(self):
        opener = Opener()
        with self.assertRaises(ValueError): stage(self.dest, self.env, opener, encrypted_only=True)
        self.assertEqual([], opener.calls)
        self.env['BATCH_PRIVATE_PATH'] += '.enc'
        stage(self.dest, self.env, opener, encrypted_only=True)
        self.assertEqual(1, len(opener.calls))

    def test_default_refuses_plaintext_before_network(self):
        opener = Opener()
        with self.assertRaisesRegex(ValueError, 'encrypted trial input required'):
            stage(self.dest, self.env, opener)
        self.assertEqual([], opener.calls)
        self.assertFalse(self.dest.parent.exists())

    def test_pinned_fixed_private_endpoint(self):
        for suffix in ['', '.enc']:
            self.env['BATCH_PRIVATE_PATH'] = 'batches/synthetic/input.zip' + suffix
            opener = Opener()
            stage(self.dest, self.env, opener, encrypted_only=False)
            request, timeout = opener.calls[0]
            self.assertEqual(request.full_url, 'https://api.github.com/repos/reihlinstinct/parking-reports/contents/batches/synthetic/input.zip' + suffix + '?ref=' + 'a'*40)
            self.assertEqual(timeout, 60)
            self.assertEqual(request.get_header('Authorization'), 'Bearer synthetic-not-a-real-secret')
            self.assertEqual(self.dest.stat().st_mode & 0o777, 0o600)

    def test_bad_inputs_never_call_network(self):
        for key, value in [('BATCH_PRIVATE_REF', 'main'), ('BATCH_PRIVATE_REF', 'a'*39),
                           ('BATCH_PRIVATE_PATH', 'https://attacker.invalid/input.zip'),
                           ('BATCH_PRIVATE_PATH', 'batches/../input.zip'),
                           ('BATCH_PRIVATE_PATH', 'reports/synthetic/original.jpg'),
                           ('BATCH_PRIVATE_PATH', 'batches/id/input.zip?ref=main'),
                           ('BATCH_APPROVED_OUTER_SHA256', 'bad'), ('PRIVATE_LOOKUP_READ_TOKEN', '')]:
            with self.subTest(key=key, value=value):
                env = dict(self.env, **{key: value})
                opener = Opener()
                with self.assertRaises(ValueError):
                    stage(self.dest, env, opener, encrypted_only=False)
                self.assertEqual(opener.calls, [])

    def test_failure_preserves_prior_file_and_cleans_partial(self):
        self.dest.parent.mkdir(mode=0o700)
        self.dest.write_bytes(b'prior')
        for opener in [Opener(b''), Opener(b'wrong'), Opener(error=RuntimeError('sensitive fake URL'))]:
            with self.subTest(opener=opener), self.assertRaisesRegex(ValueError, '^private batch staging failed$'):
                stage(self.dest, self.env, opener, encrypted_only=False)
            self.assertEqual(self.dest.read_bytes(), b'prior')
            self.assertEqual(list(self.dest.parent.iterdir()), [self.dest])

    def test_size_limit(self):
        with patch('fetch_live_batch.MAX_BYTES', 2), self.assertRaises(ValueError):
            stage(self.dest, self.env, Opener(), encrypted_only=False)
        self.assertFalse(self.dest.exists())
        self.assertEqual(list(self.dest.parent.iterdir()), [])

    def test_existing_staging_directory_must_be_private(self):
        self.dest.parent.mkdir(mode=0o755)
        with self.assertRaisesRegex(ValueError, 'private staging directory required'):
            stage(self.dest, self.env, Opener(), encrypted_only=False)
        self.assertEqual(list(self.dest.parent.iterdir()), [])

    def test_redirect_http_error_never_publishes_or_retries_encrypted_input(self):
        import urllib.error
        self.env['BATCH_PRIVATE_PATH'] += '.enc'
        for code in (301, 302, 303, 307, 308):
            with self.subTest(code=code):
                failure = urllib.error.HTTPError('https://fixed.invalid/', code,
                    'synthetic redirect', {'Location': 'https://other.invalid/'}, None)
                opener = Opener(error=failure)
                with self.assertRaisesRegex(ValueError, '^private batch staging failed$'):
                    stage(self.dest, self.env, opener, encrypted_only=True)
                self.assertEqual(1, len(opener.calls))
                self.assertFalse(self.dest.exists())
                self.assertEqual([], list(self.dest.parent.iterdir()))
                request = opener.calls[0][0]
                self.assertEqual('Bearer synthetic-not-a-real-secret', request.get_header('Authorization'))
                with self.assertRaises(ValueError):
                    NoRedirect().redirect_request(request, None, code, '',
                        {'Location': 'https://other.invalid/'}, 'https://other.invalid/')
        # Offline refusal proof only. No approved private package was retrieved.

    def test_symlink_in_destination_or_any_ancestor_refuses_before_fetch(self):
        self.env['BATCH_PRIVATE_PATH'] += '.enc'
        actual = Path(self.tmp.name) / 'actual'
        actual.mkdir(mode=0o700)
        link = Path(self.tmp.name) / 'link'
        link.symlink_to(actual, target_is_directory=True)
        for destination in [link / 'input.zip', link / 'nested' / 'input.zip']:
            opener = Opener()
            with self.assertRaisesRegex(ValueError, 'symlinks'):
                stage(destination, self.env, opener)
            self.assertEqual([], opener.calls)
            self.assertEqual([], list(actual.iterdir()))
        self.dest.parent.mkdir(mode=0o700)
        self.dest.symlink_to(actual / 'not-created')
        with self.assertRaisesRegex(ValueError, 'symlinks'):
            stage(self.dest, self.env, Opener())
        self.assertFalse((actual / 'not-created').exists())

    def test_fetch_reason_tokens_split_validation(self):
        from fetch_live_batch import BatchFetchFailure
        # Redirect refused -> REDIRECT.
        redirect = Opener(error=ValueError('batch redirects are forbidden'))
        with self.assertRaises(BatchFetchFailure) as caught:
            stage(self.dest, self.env, redirect, encrypted_only=False)
        self.assertEqual(caught.exception.reason, 'REDIRECT')
        # Byte-count/sha mismatch, including a silent short read -> DIGEST.
        for payload in (b'wrong', b'', b'synthetic zip'):
            with self.subTest(payload=payload):
                with self.assertRaises(BatchFetchFailure) as caught:
                    stage(self.dest, self.env, Opener(payload), encrypted_only=False)
                self.assertEqual(caught.exception.reason, 'DIGEST')
        # Over limit -> SIZE.
        with patch('fetch_live_batch.MAX_BYTES', 2), self.assertRaises(BatchFetchFailure) as caught:
            stage(self.dest, self.env, Opener(), encrypted_only=False)
        self.assertEqual(caught.exception.reason, 'SIZE')
        # Transport faults keep their own tokens; an opaque ValueError stays VALIDATION.
        with self.assertRaises(BatchFetchFailure) as caught:
            stage(self.dest, self.env, Opener(error=ValueError('unexpected synthetic')), encrypted_only=False)
        self.assertEqual(caught.exception.reason, 'VALIDATION')

    def test_digest_metadata_is_bounded_and_does_not_change_admission(self):
        from contextlib import redirect_stdout
        from fetch_live_batch import BatchFetchFailure
        class Response(io.BytesIO):
            headers = {'Content-Type': 'application/json; secret-media-canary',
                       'Content-Encoding': 'secret-encoding-canary',
                       'Content-Length': '999'}
        class Fixture(Opener):
            def open(self, request, timeout):
                self.calls.append((request, timeout))
                return Response(b'secret-body-canary')
        out=io.StringIO();opener=Fixture()
        with redirect_stdout(out), self.assertRaises(BatchFetchFailure) as caught:
            stage(self.dest,self.env,opener,encrypted_only=False)
        self.assertEqual(caught.exception.reason,'DIGEST')
        self.assertEqual(len(opener.calls),3);self.assertFalse(self.dest.exists())
        self.assertEqual(out.getvalue().splitlines(),[
            f'BATCH_FETCH_DIGEST attempt={i} bytes=PRESENT media=JSON encoding=OTHER declared_length=MISMATCH'
            for i in range(1,4)])

    def test_closed_diagnostic_output_retains_digest_refusal_and_retries(self):
        from contextlib import redirect_stdout
        from fetch_live_batch import BatchFetchFailure
        output = io.StringIO()
        output.close()
        opener = Opener(payload=b'wrong synthetic fixture')
        with redirect_stdout(output), self.assertRaises(BatchFetchFailure) as caught:
            stage(self.dest, self.env, opener, encrypted_only=False)
        self.assertEqual(caught.exception.reason, 'DIGEST')
        self.assertEqual(len(opener.calls), 3)
        self.assertFalse(self.dest.exists())

    def test_unexpected_diagnostic_stream_error_keeps_digest_and_retries(self):
        from contextlib import redirect_stdout
        from fetch_live_batch import BatchFetchFailure

        class FailingStream(io.StringIO):
            def write(self, text):
                raise RuntimeError('synthetic output failure')

        opener = Opener(payload=b'wrong synthetic fixture')
        with redirect_stdout(FailingStream()), self.assertRaises(BatchFetchFailure) as caught:
            stage(self.dest, self.env, opener, encrypted_only=False)
        self.assertEqual(caught.exception.reason, 'DIGEST')
        self.assertEqual(len(opener.calls), 3)
        self.assertFalse(self.dest.exists())

    def test_private_byte_counts_reflect_actual_read_not_header(self):
        from contextlib import redirect_stdout
        from fetch_live_batch import BatchFetchFailure

        payload = b'x' * 12347
        class Response(io.BytesIO):
            headers = {'Content-Length': '900001', 'Content-Type': 'application/octet-stream'}
        class Fixture(Opener):
            def open(self, request, timeout):
                self.calls.append((request, timeout))
                return Response(payload)

        private_counts = []
        public = io.StringIO()
        with redirect_stdout(public), self.assertRaises(BatchFetchFailure) as caught:
            stage(self.dest, self.env, Fixture(), encrypted_only=False, private_counts=private_counts)
        self.assertEqual(caught.exception.reason, 'DIGEST')
        self.assertEqual(private_counts, [{'attempt': i, 'bytes_read': len(payload), 'read_state': 'complete'} for i in range(1, 4)])
        self.assertFalse(self.dest.exists())
        self.assertNotIn('12347', public.getvalue())
        self.assertNotIn('900001', public.getvalue())

    def test_private_byte_counts_mark_unavailable_partial_and_verified(self):
        from contextlib import redirect_stdout
        import urllib.error

        class Partial(io.BytesIO):
            calls = 0
            def read(self, *args):
                self.calls += 1
                if self.calls == 2:
                    raise TimeoutError()
                return super().read(*args)
        class Fixture(Opener):
            def open(self, request, timeout):
                self.calls.append((request, timeout))
                if len(self.calls) == 1:
                    raise urllib.error.URLError('synthetic')
                if len(self.calls) == 2:
                    return Partial(b'x' * 12347)
                return io.BytesIO(self.payload)
        private, public = [], io.StringIO()
        with redirect_stdout(public):
            stage(self.dest, self.env, Fixture(), encrypted_only=False, private_counts=private)
        self.assertEqual(private, [
            {'attempt': 1, 'bytes_read': None, 'read_state': 'unavailable'},
            {'attempt': 2, 'bytes_read': 12347, 'read_state': 'partial'},
            {'attempt': 3, 'bytes_read': len(b'synthetic zip bytes'), 'read_state': 'verified'},
        ])
        self.assertEqual(self.dest.read_bytes(), b'synthetic zip bytes')
        self.assertNotIn('12347', public.getvalue())

    def test_private_count_includes_incomplete_read_partial_without_staging(self):
        import http.client
        from fetch_live_batch import BatchFetchFailure

        class Incomplete(io.BytesIO):
            def read(self, *args):
                raise http.client.IncompleteRead(b'partial', 100)
        class Fixture(Opener):
            def open(self, request, timeout):
                self.calls.append((request, timeout))
                return Incomplete()
        counts = []
        opener = Fixture()
        with self.assertRaises(BatchFetchFailure) as caught:
            stage(self.dest, self.env, opener, encrypted_only=False, private_counts=counts)
        self.assertEqual(caught.exception.reason, 'INTERNAL')
        self.assertEqual(len(opener.calls), 1)
        self.assertEqual(counts, [{'attempt': 1, 'bytes_read': 7, 'read_state': 'partial'}])
        self.assertFalse(self.dest.exists())

    def test_bounded_retry_on_transient_failures(self):
        import urllib.error
        good = b'synthetic zip bytes'
        class Flaky:
            def __init__(self, failures):
                self.failures = list(failures); self.calls = 0
            def open(self, request, timeout):
                self.calls += 1
                if self.failures:
                    raise self.failures.pop(0)
                return io.BytesIO(good)
        # Fails once (TRANSPORT) then succeeds: two attempts, digest re-verified.
        opener = Flaky([urllib.error.URLError('synthetic')])
        stage(self.dest, self.env, opener, encrypted_only=False)
        self.assertEqual(opener.calls, 2)
        self.assertEqual(self.dest.read_bytes(), good)
        # Fails twice (HTTP_500, then a silent short read -> DIGEST) then succeeds.
        self.dest.unlink()
        class TwiceFlaky:
            def __init__(self): self.calls = 0
            def open(self, request, timeout):
                self.calls += 1
                if self.calls == 1:
                    raise urllib.error.HTTPError('https://fixed.invalid/', 500, 'x', {}, None)
                if self.calls == 2:
                    return io.BytesIO(b'short')
                return io.BytesIO(good)
        opener = TwiceFlaky()
        stage(self.dest, self.env, opener, encrypted_only=False)
        self.assertEqual(opener.calls, 3)
        self.assertEqual(self.dest.read_bytes(), good)  # Partial bytes never landed.

    def test_refusal_classes_and_budget_never_exceeded(self):
        import urllib.error
        class Always:
            def __init__(self, error): self.error = error; self.calls = 0
            def open(self, request, timeout):
                self.calls += 1
                raise self.error
        from fetch_live_batch import BatchFetchFailure
        # Never retried: REDIRECT, HTTP_4xx, and (via a tiny limit) SIZE.
        for error in (ValueError('batch redirects are forbidden'),
                      urllib.error.HTTPError('https://fixed.invalid/', 403, 'x', {}, None)):
            opener = Always(error)
            with self.assertRaises(BatchFetchFailure):
                stage(self.dest, self.env, opener, encrypted_only=False)
            self.assertEqual(opener.calls, 1)
        with patch('fetch_live_batch.MAX_BYTES', 2):
            opener = Always(AssertionError('unused'))  # limit trips inside the loop
            with self.assertRaises(BatchFetchFailure) as caught:
                stage(self.dest, self.env, Opener(), encrypted_only=False)
            self.assertEqual(caught.exception.reason, 'SIZE')
        # Budget: a persistently failing transport is attempted exactly 3 times.
        opener = Always(urllib.error.URLError('synthetic'))
        with self.assertRaises(BatchFetchFailure) as caught:
            stage(self.dest, self.env, opener, encrypted_only=False)
        self.assertEqual(caught.exception.reason, 'TRANSPORT')
        self.assertEqual(opener.calls, 3)
        self.assertFalse(self.dest.exists())

    def test_no_auth_redirect(self):
        with self.assertRaisesRegex(ValueError, 'redirects are forbidden'):
            NoRedirect().redirect_request(None, None, 302, '', {}, 'https://other.invalid/')


if __name__ == '__main__':
    unittest.main()
