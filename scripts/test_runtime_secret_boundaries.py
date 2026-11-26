"""Synthetic-only failure-path checks. No credentials or outside network."""
import contextlib
import hashlib
import io
import os
from pathlib import Path
import subprocess
import tempfile
import traceback
import unittest

from fetch_live_batch import stage
from live_batch_persistence import PrivateJournalContents
from safe_git_read import authenticated_git_read, GitOperationFailed


def sentinel():
    # Assembled at runtime so the test source contains no credential-like value.
    return 'github' + '_pat_' + 'SYNTHETIC_ONLY_' + ('x' * 68)


class SecretBoundaryTest(unittest.TestCase):
    def failure_output(self, call):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            try:
                call()
            except Exception:
                traceback.print_exc()
        value = output.getvalue()
        # Avoid unittest printing either actual or expected secret on failure.
        self.assertTrue(sentinel() not in value, 'Credential sentinel escaped failure boundary')
        self.assertTrue(bool(value), 'Expected a handled failure')

    def test_batch_staging_discards_server_error_and_cleans_private_partial(self):
        class Failing:
            def open(self, request, timeout):
                raise RuntimeError(sentinel())
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'private' / 'input.zip.enc'
            env = dict(BATCH_PRIVATE_REF='a' * 40,
                       BATCH_PRIVATE_PATH='batches/synthetic/input.zip.enc',
                       BATCH_APPROVED_OUTER_SHA256=hashlib.sha256(b'fixture').hexdigest(),
                       PRIVATE_LOOKUP_READ_TOKEN=sentinel())
            self.failure_output(lambda: stage(path, env, Failing()))
            self.assertFalse(path.exists())
            self.assertEqual([], list(path.parent.iterdir()))

    def test_private_journal_discards_server_error_on_read_and_write(self):
        class Failing:
            def open(self, request, timeout):
                raise RuntimeError(sentinel())
        remote = PrivateJournalContents(sentinel(), Failing())
        self.failure_output(remote.load)
        self.failure_output(lambda: remote.save('a' * 40, b'fixture'))

    def test_git_failure_has_no_secret_argv_stderr_or_exception(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'credential'
            path.write_text(sentinel())
            path.chmod(0o600)
            def failing(argv, **kwargs):
                self.assertTrue(all(sentinel() not in v for v in argv), 'Secret in child argv')
                self.assertEqual(subprocess.DEVNULL, kwargs['stderr'])
                self.assertEqual(subprocess.DEVNULL, kwargs['stdout'])
                self.assertFalse(kwargs['check'])
                self.assertEqual(str(path), kwargs['env']['PUBLISH_CREDENTIAL_FILE'])
                helper = Path(kwargs['env']['GIT_ASKPASS'])
                self.assertTrue(helper.exists())
                self.assertEqual(helper.parent, Path(kwargs['cwd']))
                self.assertFalse((Path(kwargs['cwd']) / '.git').exists())
                self.assertTrue(sentinel() not in helper.read_text(), 'Secret in askpass script')
                raise subprocess.CalledProcessError(1, ['git', sentinel()], stderr=sentinel())
            self.failure_output(lambda: authenticated_git_read(
                ['ls-remote', 'https://github.com/reihlinstinct/synthetic.git', 'HEAD'], path, run=failing))

    def test_git_rejects_credential_bearing_urls_without_running(self):
        def never(*args, **kwargs):
            self.fail('Refused Git input reached subprocess')
        self.failure_output(lambda: authenticated_git_read(
            ['ls-remote', 'https://' + sentinel() + '@github.com/reihlinstinct/synthetic.git'], '/unused', run=never))

    def test_git_refuses_write_and_environment_override_flags(self):
        for arguments in [['push', 'https://github.com/reihlinstinct/synthetic.git'],
                          ['fetch', 'https://github.com/reihlinstinct/synthetic.git'],
                          ['fetch', '--upload-pack=untrusted', 'https://github.com/reihlinstinct/synthetic.git']]:
            with self.assertRaises(GitOperationFailed):
                authenticated_git_read(arguments, '/unused')


if __name__ == '__main__':
    unittest.main()
