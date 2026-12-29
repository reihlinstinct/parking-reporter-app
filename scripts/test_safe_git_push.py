"""Offline subprocess regression tests. No real credentials or network."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from safe_git_push import publish_head, PushRefused

SCRIPT = Path(__file__).with_name('safe_git_push.py')
ORIGIN = 'https://github.com/reihlinstinct/synthetic.git'
REF = 'refs/heads/fix/synthetic'
DUMMY = 'github' + '_pat_' + 'fixture_only_' + 'Q' * 64


class SafePush(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / 'repo'
        self.repo.mkdir()
        self.secret = self.root / 'private'
        self.secret.write_text(DUMMY + '\n')
        self.secret.chmod(0o600)
        self.git('init', '--quiet', '--template=')
        self.git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                 '-c', 'commit.gpgsign=false', 'commit', '--allow-empty', '-m', 'fixture')
        self.git('remote', 'add', 'origin', ORIGIN)

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.repo, stderr=subprocess.DEVNULL)

    def cli(self, origin=ORIGIN):
        env = dict(os.environ)
        env['GIT_TRACE_CURL'] = '1'
        env['GIT_CONFIG_COUNT'] = '1'
        env['GIT_CONFIG_KEY_0'] = 'url.https://wrong.invalid/.insteadOf'
        env['GIT_CONFIG_VALUE_0'] = ORIGIN
        return subprocess.run([sys.executable, str(SCRIPT), '--repo', str(self.repo),
                               '--origin', origin, '--branch-ref', REF, '--credential-file', str(self.secret)],
                              env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              check=False, timeout=20)

    def assert_safe_failure(self, out):
        self.assertNotEqual(out.returncode, 0)
        self.assertFalse(DUMMY.encode() in out.stdout or DUMMY.encode() in out.stderr,
                         'Synthetic token appeared in command output')
        self.assertTrue(out.stderr)

    def test_refuses_literal_credential_url_before_git(self):
        out = self.cli('https://' + DUMMY + '@github.com/reihlinstinct/synthetic.git')
        self.assert_safe_failure(out)

    def test_refuses_credential_bearing_config(self):
        for key in ('remote.origin.pushurl', 'branch.branch.remote', 'remote.backup.url'):
            with self.subTest(key=key):
                self.git('config', key, 'https://' + DUMMY + '@github.com/reihlinstinct/synthetic.git')
                self.assert_safe_failure(self.cli())
                self.git('config', '--unset', key)

    def test_refuses_rewrites_and_alternate_origin(self):
        self.git('config', 'url.https://wrong.invalid/.insteadOf', ORIGIN)
        self.assert_safe_failure(self.cli())
        self.git('config', '--unset', 'url.https://wrong.invalid/.insteadOf')
        self.git('config', 'remote.origin.pushurl', 'https://github.com/reihlinstinct/another.git')
        self.assert_safe_failure(self.cli())

    def test_refuses_credential_carrying_config_sections(self):
        # Issue #1133: a credential can reach Git through keys that are not remote URLs, so the
        # boundary refuses the key classes and any credential-bearing value, not just URLs.
        cases = [
            ('http.https://github.com/.extraheader', 'AUTHORIZATION: basic Zml4dHVyZQ=='),
            ('credential.helper', 'store --file=/tmp/synthetic-credentials'),
            ('lfs.https://github.com/reihlinstinct/synthetic.git.access', 'basic'),
            ('core.sshCommand', 'ssh -i /tmp/synthetic-key'),
            ('user.name', DUMMY),
            ('remote.origin.fetch', 'https://' + DUMMY + '@github.com/reihlinstinct/synthetic.git'),
        ]
        for key, value in cases:
            with self.subTest(key=key):
                self.git('config', key, value)
                self.assert_safe_failure(self.cli())
                self.git('config', '--unset', key)

    def test_credential_bearing_worktree_config_is_refused(self):
        self.git('config', 'extensions.worktreeConfig', 'true')
        self.git('config', '--worktree', 'http.https://github.com/.extraheader',
                 'AUTHORIZATION: basic Zml4dHVyZQ==')
        self.assert_safe_failure(self.cli())

    def test_credential_free_remote_keys_still_push(self):
        # The boundary must not refuse ordinary remote configuration: only credential material.
        self.git('config', 'remote.origin.fetch', '+refs/heads/*:refs/remotes/origin/*')
        self.git('config', 'branch.synthetic.remote', 'origin')
        reached = []

        def transport(args, **kw):
            if 'push' in args:
                reached.append(args[-2])
                return subprocess.CompletedProcess(args, 0)
            return subprocess.run(args, **kw)

        publish_head(self.repo, ORIGIN, REF, self.secret, run=transport)
        self.assertEqual([ORIGIN], reached)

    def test_linked_worktree_without_worktree_config_can_reach_push(self):
        linked = self.root / 'linked'
        self.git('worktree', 'add', '--quiet', '-b', 'synthetic-linked', str(linked))
        reached = []

        def transport(args, **kw):
            if 'push' in args:
                reached.append(args[-2])
                return subprocess.CompletedProcess(args, 0)
            return subprocess.run(args, **kw)

        publish_head(linked, ORIGIN, REF, self.secret, run=transport)
        self.assertEqual([ORIGIN], reached)

    def test_refuses_active_client_hook(self):
        hook = self.repo / '.git/hooks/pre-push'
        hook.parent.mkdir(exist_ok=True)
        hook.write_text('#!/bin/sh\nexit 1\n')
        hook.chmod(0o700)
        self.assert_safe_failure(self.cli())

    def test_success_and_subprocess_failure_never_echo_output_or_set_upstream(self):
        original = (self.repo / '.git/config').read_bytes()
        expected_sha = self.git('rev-parse', 'HEAD').decode().strip()
        calls = []
        failed = False

        def fake_transport(args, **kw):
            if 'push' not in args:
                return subprocess.run(args, **kw)
            calls.append(args)
            self.assertNotIn(DUMMY, ' '.join(args))
            self.assertNotIn(DUMMY, '\n'.join(kw['env'].values()))
            self.assertEqual((kw['stdout'], kw['stderr']), (subprocess.DEVNULL, subprocess.DEVNULL))
            self.assertNotEqual(Path(kw['cwd']), self.repo)
            self.assertNotIn('GIT_TRACE_CURL', kw['env'])
            self.assertNotIn('GIT_CONFIG_COUNT', kw['env'])
            self.assertEqual(args[-2:], [ORIGIN, expected_sha + ':' + REF])
            askpass = kw['env']['GIT_ASKPASS']
            # A different host gets no credential. Git's canonical prompt on
            # github.com does get the sentinel on the private askpass pipe.
            wrong = subprocess.run([askpass, "Password for 'https://x-access-token@wrong.invalid': "],
                                   env=kw['env'], capture_output=True)
            self.assertNotEqual(wrong.returncode, 0)
            self.assertFalse(DUMMY.encode() in wrong.stdout or DUMMY.encode() in wrong.stderr)
            right = subprocess.run([askpass, "Password for 'https://x-access-token@github.com': "],
                                   env=kw['env'], capture_output=True)
            self.assertTrue(right.returncode == 0 and right.stdout == (DUMMY + '\n').encode())
            if failed:
                raise subprocess.CalledProcessError(1, ['git', DUMMY], output=DUMMY, stderr=DUMMY)
            return subprocess.CompletedProcess(args, 0, DUMMY, DUMMY)

        publish_head(self.repo, ORIGIN, REF, self.secret, run=fake_transport)
        failed = True
        with self.assertRaises(PushRefused) as err:
            publish_head(self.repo, ORIGIN, REF, self.secret, run=fake_transport)
        self.assertFalse(DUMMY in str(err.exception))
        self.assertEqual(len(calls), 2)
        self.assertEqual(original, (self.repo / '.git/config').read_bytes())


if __name__ == '__main__':
    unittest.main()
