"""Tests use a synthetic candidate checkout, no live reports or credentials."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import shutil
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / 'tools/privacy_vendor'
MAX_ORDINARY = 2 * 1024 * 1024
MAX_JSON = 4 * 1024 * 1024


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

    def scan(self, *, candidate=None, vendor=VENDOR):
        env = dict(os.environ, GITHUB_WORKSPACE=self.tmp.name, CHECK_ROOT=str(candidate or self.checkout),
                   PYTHONPATH=str(self.checkout))
        env.pop('GITHUB_OUTPUT', None)
        return subprocess.run(['python3', '-I', vendor / 'actions/privacy/bootstrap.py'],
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

    def test_document_caps_and_decoded_nested_keys_and_values(self):
        template = br'{"items":[{"\u0066ixture\u0040synthetic.test":"\u0066ixture\u0040synthetic.test"}],"pad":""}'
        for size in (len(template), MAX_ORDINARY - 1, MAX_ORDINARY,
                     MAX_ORDINARY + 1, MAX_JSON, MAX_JSON + 1):
            with self.subTest(size=size):
                self.tracked('candidate.json', template[:-2] + b' ' * (size - len(template)) + template[-2:])
                result = self.scan()
                self.assertNotIn('synthetic.test', result.stdout + result.stderr)
                if size <= MAX_JSON:
                    self.assertEqual(1, result.returncode)
                    self.assertEqual(1, json.loads(result.stdout)['counts']['email'])
                else:
                    self.assertEqual(2, result.returncode)
                    self.assertEqual('error', json.loads(result.stdout)['status'])

    def test_decoded_key_and_value_independently_detected_in_small_json(self):
        for payload in (br'[{"\u0066ixture\u0040synthetic.test":"benign"}]',
                        br'[{"benign":"\u0066ixture\u0040synthetic.test"}]'):
            with self.subTest(payload=payload):
                self.tracked('nested.json', payload)
                self.assertEqual(1, self.scan().returncode)

    def test_small_json_parse_failures_are_not_classified_as_unscanned_binary(self):
        for payload in (b'{', b'\xff', b'{"a":1,"a":2}', b'{"a":NaN}',
                        b'[' * 66 + b'0' + b']' * 66, b'"scalar"', b'{"a":"\x00"}'):
            with self.subTest(payload=payload):
                self.tracked('candidate.json', payload)
                result = self.scan()
                self.assertEqual(2, result.returncode)
                self.assertEqual('error', json.loads(result.stdout)['status'])

    def test_ordinary_boundary_and_unscanned_binary_accounting(self):
        self.tracked('ordinary.txt', b' ' * MAX_ORDINARY)
        self.tracked('unsupported.bin', b'\x00\xff')
        result = self.scan()
        self.assertEqual(0, result.returncode)
        report = json.loads(result.stdout)
        self.assertEqual((1, 1), (report['text_files'], report['binary_files_unscanned']))
        self.tracked('ordinary.txt', b' ' * (MAX_ORDINARY + 1))
        self.assertEqual(2, self.scan().returncode)

    def test_complete_trusted_checkout_must_be_disjoint(self):
        workspace = Path(self.tmp.name)
        trusted = workspace / 'trusted'
        vendor = trusted / 'tools/privacy_vendor'
        shutil.copytree(VENDOR, vendor, ignore=shutil.ignore_patterns('__pycache__'))
        subprocess.run(['git', 'init', '-q', trusted], check=True)
        child = trusted / 'child'
        child.mkdir()
        alias = workspace / 'alias'
        alias.symlink_to(self.checkout, target_is_directory=True)
        for candidate in (workspace, trusted, child, vendor / 'src', alias):
            with self.subTest(candidate=candidate.name):
                result = self.scan(candidate=candidate, vendor=vendor)
                self.assertEqual(2, result.returncode)
                self.assertEqual('action_unavailable', json.loads(result.stdout)['error_category'])
        self.tracked('small.json', b'{"fixture":"benign"}')
        self.assertEqual(0, self.scan(vendor=vendor).returncode)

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
