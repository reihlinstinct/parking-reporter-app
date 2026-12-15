"""Tests use a synthetic candidate checkout, no live reports or credentials."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / 'tools/privacy_vendor'
MAX_ORDINARY = 2 * 1024 * 1024


class VendoredPrivacyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.checkout = Path(self.tmp.name) / 'candidate'
        subprocess.run(['git', 'init', '-q', self.checkout], check=True)

    def tracked(self, name, value):
        path = self.checkout / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value)
        subprocess.run(['git', '-C', self.checkout, 'add', '--', name], check=True)

    def scan(self):
        env = dict(os.environ, GITHUB_WORKSPACE=self.tmp.name, CHECK_ROOT=str(self.checkout),
                   PYTHONPATH=str(self.checkout))
        env.pop('GITHUB_OUTPUT', None)
        return subprocess.run(['python3', '-I', VENDOR / 'actions/privacy/bootstrap.py'],
                              cwd=self.checkout, env=env, capture_output=True, text=True, timeout=15)

    def test_license_and_frozen_inventory(self):
        notice = json.loads((VENDOR / 'NOTICE.json').read_text())
        actual = {str(p.relative_to(VENDOR)): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in VENDOR.rglob('*.py')}
        self.assertEqual(6, len(actual))
        files = notice['files']
        self.assertEqual(6, len(files))
        self.assertEqual(6, len({item['path'] for item in files}))
        self.assertEqual({item['path']: item['sha256'] for item in files}, actual)
        self.assertEqual('MIT', notice['license'])
        self.assertIn('Permission is hereby granted', notice['license_text'])

    def test_scans_escaped_tail_beyond_normal_bound_without_importing_candidate(self):
        marker = b'from pathlib import Path\nPath("candidate-imported").touch()\n'
        self.tracked('repo_checks/__init__.py', marker)
        self.tracked('sitecustomize.py', marker)
        self.tracked('large.json', b'{"pad":"' + b' ' * MAX_ORDINARY +
                     b'","tail":"\\u0066ixture\\u0040private.test"}')
        result = self.scan()
        self.assertEqual(1, result.returncode)
        self.assertFalse((self.checkout / 'candidate-imported').exists())
        self.assertEqual(1, json.loads(result.stdout)['counts']['email'])
        self.assertNotIn('private.test', result.stdout + result.stderr)

    def test_encrypted_envelopes_malformed_json_and_ordinary_oversize_refuse(self):
        for filename, payload in [('protected.enc', b'Salted__' + b'\0' * 60),
                                  ('large.json', b'{' + b' ' * MAX_ORDINARY),
                                  ('ordinary.txt', b' ' * (MAX_ORDINARY + 1))]:
            with self.subTest(name=filename):
                self.tracked(filename, payload)
                result = self.scan()
                self.assertEqual(2, result.returncode)
                self.assertEqual({'schema_version': 1, 'status': 'error'}, json.loads(result.stdout))
                subprocess.run(['git', '-C', self.checkout, 'rm', '-qf', filename], check=True)


if __name__ == '__main__':
    unittest.main()
