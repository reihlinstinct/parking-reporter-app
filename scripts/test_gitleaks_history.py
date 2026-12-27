"""Pinned real-CLI history regression. Synthetic fixtures, no external services."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BIN = os.environ.get('GITLEAKS_BIN')


class WorkflowContractTest(unittest.TestCase):
    def test_native_context_sentinels_full_history_and_pinned_policy_retained(self):
        workflow = (ROOT / '.github/workflows/gitleaks.yml').read_text()
        for text in ['name: Blocking secret scan', 'name: gitleaks', 'fetch-depth: 0',
                     'persist-credentials: false', 'python3 scripts/test_runtime_secret_boundaries.py',
                     'python3 scripts/test_safe_git_push.py',
                     'python3 scripts/test_secret_scan_allowances.py',
                     'python3 scripts/test_gitleaks_history.py',
                     'bash scripts/ci/scan_gitleaks_history.sh']:
            self.assertIn(text, workflow)
        for text in ['continue-on-error', 'GITLEAKS_LICENSE', 'GITHUB_TOKEN', 'gitleaks/gitleaks-action@']:
            self.assertNotIn(text, workflow)
        installer = (ROOT / 'scripts/ci/install_gitleaks.sh').read_text()
        self.assertIn('version=8.30.1', installer)
        self.assertIn('sha256=551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb', installer)
        self.assertLess(installer.index('sha256sum --check'), installer.index('tar -xzf'))
        scan = (ROOT / 'scripts/ci/scan_gitleaks_history.sh').read_text()
        for text in ["--log-opts='--all --full-history'", '--config .gitleaks.toml',
                     '--gitleaks-ignore-path .gitleaksignore', '--redact', '--exit-code=2',
                     '--is-shallow-repository']:
            self.assertIn(text, scan)


@unittest.skipUnless(BIN, 'Set GITLEAKS_BIN to the verified 8.30.1 binary')
class HistoryScanTest(unittest.TestCase):
    def test_deleted_and_noncurrent_branch_secrets_fail_without_echoing_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def git(*args):
                return subprocess.check_output(['git', *args], cwd=root, stderr=subprocess.DEVNULL)
            git('init', '-q', '-b', 'main')
            git('config', 'user.name', 'Synthetic')
            git('config', 'user.email', 'synthetic@example.invalid')
            for name in ['.gitleaks.toml', '.gitleaksignore']:
                (root / name).write_bytes((ROOT / name).read_bytes())
            (root / 'clean.md').write_text('Synthetic safe history\n')
            git('add', '.'); git('commit', '-qm', 'clean')
            def scan():
                return subprocess.run(['bash', str(ROOT / 'scripts/ci/scan_gitleaks_history.sh')],
                    cwd=root, env=dict(os.environ, GITLEAKS_BIN=BIN), capture_output=True, text=True)
            self.assertEqual(0, scan().returncode)
            # A secret reachable only on a different fetched branch must not be skipped.
            git('switch', '-qc', 'synthetic-side')
            token = 'gh' + 'p_' + 'Ab3Cd4Ef5Gh6Ij7Kl8Mn9Op0Qr1St2Uv3Wx4'
            (root / 'synthetic.txt').write_text('token = "' + token + '"\n')
            git('add', '.'); git('commit', '-qm', 'synthetic sentinel')
            git('switch', '-q', 'main')
            result = scan()
            self.assertEqual(2, result.returncode)
            self.assertNotIn(token, result.stdout + result.stderr)
            # Deleting the same file at HEAD cannot hide its earlier committed value.
            git('merge', '-q', '--ff-only', 'synthetic-side')
            git('rm', '-q', 'synthetic.txt'); git('commit', '-qm', 'remove sentinel')
            result = scan()
            self.assertEqual(2, result.returncode)
            self.assertNotIn(token, result.stdout + result.stderr)


@unittest.skipUnless(BIN, 'Set GITLEAKS_BIN to the verified 8.30.1 binary')
class PublicInventoryFingerprintTest(unittest.TestCase):
    def test_exact_old_inventory_only_not_new_commits_paths_or_rules(self):
        import json
        old = 'b6c39ad4dac7603eb0c348efbfa24b5e7c807ec8'
        path = 'scripts/stable_issue_pins.py'
        fingerprint = old + ':' + path + ':generic-api-key:4'
        ignores = [line for line in (ROOT / '.gitleaksignore').read_text().splitlines()
                   if line and not line.startswith('#')]
        self.assertEqual(ignores.count(fingerprint), 1)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def git(*args):
                return subprocess.check_output(['git', *args], cwd=root, stderr=subprocess.DEVNULL)
            git('init', '-q', '-b', 'main')
            git('config', 'user.name', 'Synthetic')
            git('config', 'user.email', 'synthetic@example.invalid')
            # Preserve the actual immutable old object. No fabricated commit ID,
            # copied credential, remote fetch, checkout hook or network request.
            git('-c', 'protocol.file.allow=always', 'fetch', '-q', '--no-tags', str(ROOT), old)
            git('checkout', '-q', '-B', 'main', old)
            report = root / 'findings.json'
            def scan(ignore, revision):
                result = subprocess.run([BIN, 'git', '.', '--config', str(ROOT / '.gitleaks.toml'),
                    '--gitleaks-ignore-path', str(ignore), '--log-opts='+revision+' --max-count=1',
                    '--redact', '--no-banner', '--report-format', 'json', '--report-path', str(report)],
                    cwd=root, capture_output=True, text=True)
                return result, json.loads(report.read_text())
            empty = root / 'empty-ignore'; empty.write_text('')
            result, findings = scan(empty, old)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(len(findings), 2)
            self.assertEqual({r['Fingerprint'] for r in findings}, {fingerprint})
            result, findings = scan(ROOT / '.gitleaksignore', old)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(findings, [])
            # Same path, new commit, actual generic sentinel must still fail.
            generic = 'syntheticOTHER' + 'key01234567890123456789'
            target = root / path
            target.write_text('api_key = "' + generic + '"\n')
            git('add', path); git('-c', 'commit.gpgsign=false', 'commit', '-qm', 'new generic sentinel')
            result, findings = scan(ROOT / '.gitleaksignore', 'HEAD')
            self.assertNotEqual(result.returncode, 0)
            self.assertTrue(any(r['File'] == path and r['RuleID'] == 'generic-api-key' for r in findings))
            self.assertNotIn(generic, result.stdout + result.stderr)
            # Different path and different rule are independently still detected.
            token = 'gh' + 'p_' + 'Ab3Cd4Ef5Gh6Ij7Kl8Mn9Op0Qr1St2Uv3Wx4'
            target.write_text('token = "' + token + '"\n')
            (root / 'outside.txt').write_text('api_key = "' + generic + '"\n')
            git('add', path, 'outside.txt')
            git('-c', 'commit.gpgsign=false', 'commit', '-qm', 'other path and rule sentinels')
            result, findings = scan(ROOT / '.gitleaksignore', 'HEAD')
            self.assertNotEqual(result.returncode, 0)
            pairs = {(r['File'], r['RuleID']) for r in findings}
            self.assertIn(('outside.txt', 'generic-api-key'), pairs)
            self.assertTrue(any(p == path and rule != 'generic-api-key' for p, rule in pairs))
            self.assertNotIn(token, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
