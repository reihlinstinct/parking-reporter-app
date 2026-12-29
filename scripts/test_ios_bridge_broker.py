"""Synthetic tests for the iOS bridge broker. No credential, no municipal call, no network."""
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
import zipfile

import ios_bridge_broker as b
from test_approved_report import fixture


def write_package(directory, manifest, entries):
    path = Path(directory) / 'ios-package.zip'
    with zipfile.ZipFile(path, 'w') as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return path


def base_env(path, pins, package_sha256, **overrides):
    env = {
        'GITHUB_REPOSITORY': b.REPOSITORY,
        'GITHUB_REPOSITORY_ID': b.REPOSITORY_ID,
        'GITHUB_EVENT_NAME': 'workflow_dispatch',
        'GITHUB_RUN_ATTEMPT': '1',
        'GITHUB_REF': 'refs/heads/main',
        'GITHUB_ACTOR_ID': b.OWNER_ID,
        'GITHUB_TRIGGERING_ACTOR': 'reihlinstinct',
        'BROKER_FEATURE_FLAG': 'VALIDATE_ONLY',
        'BROKER_CONFIRM': b.VALIDATE_CONFIRM,
        'BROKER_PACKAGE_PATH': str(path),
        'BROKER_PACKAGE_SHA256': package_sha256,
        'BROKER_TRIAL_SHA256': pins['trialSha256'],
        'BROKER_ORIGINAL_SHA256': pins['originalSha256'],
        'BROKER_OUTGOING_SHA256': pins['outgoingSha256'],
        'SUBMISSION_EXPIRES_AT': (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
    }
    env.update(overrides)
    return env


class BrokerTests(unittest.TestCase):
    def package(self, count=2):
        manifest, pins, entries = fixture(count=count)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        path = write_package(self.tmp.name, manifest, entries)
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        return path, pins, sha

    def refused(self, env):
        messages = []
        self.assertEqual(1, b.main(env, emit=messages.append))
        self.assertEqual(1, len(messages))
        self.assertIn('NO_MUNICIPAL_REQUEST', messages[0])
        return messages[0]

    def test_valid_package_validates_and_reports_counts_only(self):
        path, pins, sha = self.package(count=3)
        messages = []
        self.assertEqual(0, b.main(base_env(path, pins, sha), emit=messages.append))
        self.assertEqual(
            ['BROKER_VALIDATE_ONLY_OK_CASES_1_PHOTOS_3_ORIGINALS_3_SUBJECT_7654321_NO_MUNICIPAL_REQUEST'],
            messages)

    def test_gates_refuse_before_the_package_is_opened(self):
        path, pins, sha = self.package()
        missing = '/tmp/does-not-exist-ios-package.zip'
        cases = {
            'GATES': [
                dict(GITHUB_ACTOR_ID='1'),
                dict(GITHUB_TRIGGERING_ACTOR='someone-else'),
                dict(GITHUB_REF='refs/heads/submission/readonly-own-cases'),
                dict(GITHUB_RUN_ATTEMPT='2'),
                dict(GITHUB_EVENT_NAME='push'),
                dict(BROKER_CONFIRM='SOMETHING_ELSE'),
                dict(GITHUB_REPOSITORY_ID='999'),
                dict(BROKER_FEATURE_FLAG=''),
                dict(BROKER_FEATURE_FLAG='ENABLED'),
            ],
            'EXPIRY': [
                dict(SUBMISSION_EXPIRES_AT=(datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()),
                dict(SUBMISSION_EXPIRES_AT=(datetime.now(timezone.utc) + timedelta(hours=7)).isoformat()),
                dict(SUBMISSION_EXPIRES_AT='2026-12-28T06:00:00'),
                dict(SUBMISSION_EXPIRES_AT='not-a-date'),
            ],
            'PIN_INVALID': [
                dict(BROKER_PACKAGE_SHA256='abc'),
                dict(BROKER_TRIAL_SHA256=''),
                dict(BROKER_OUTGOING_SHA256='XYZ'),
            ],
        }
        for code, overrides in cases.items():
            for override in overrides:
                with self.subTest(code=code, override=override):
                    message = self.refused(base_env(missing, pins, sha, **override))
                    self.assertEqual('BROKER_REFUSED_' + code + '_NO_MUNICIPAL_REQUEST', message)

    def test_filing_confirm_is_not_enabled(self):
        path, pins, sha = self.package()
        message = self.refused(base_env(path, pins, sha, BROKER_CONFIRM=b.FILE_CONFIRM))
        self.assertEqual('BROKER_REFUSED_FILE_NOT_ENABLED_NO_MUNICIPAL_REQUEST', message)

    def test_changed_bytes_and_wrong_pins_refuse(self):
        path, pins, sha = self.package()
        self.assertEqual('BROKER_REFUSED_PACKAGE_DIGEST_NO_MUNICIPAL_REQUEST',
                         self.refused(base_env(path, pins, 'f' * 64)))
        wrong = dict(pins)
        wrong['trialSha256'] = 'e' * 64
        self.assertEqual('BROKER_REFUSED_PACKAGE_INVALID_NO_MUNICIPAL_REQUEST',
                         self.refused(base_env(path, wrong, sha)))
        # A byte changed inside the archive after the digest was pinned.
        with zipfile.ZipFile(path, 'a') as archive:
            archive.writestr('extra.bin', b'extra')
        self.assertEqual('BROKER_REFUSED_PACKAGE_DIGEST_NO_MUNICIPAL_REQUEST',
                         self.refused(base_env(path, pins, sha)))

    def test_missing_and_empty_package_refuse(self):
        path, pins, sha = self.package()
        self.assertEqual('BROKER_REFUSED_PACKAGE_MISSING_NO_MUNICIPAL_REQUEST',
                         self.refused(base_env('/tmp/nope-ios-package.zip', pins, sha)))
        empty = Path(self.tmp.name) / 'empty.zip'
        empty.write_bytes(b'')
        self.assertEqual('BROKER_REFUSED_PACKAGE_SIZE_NO_MUNICIPAL_REQUEST',
                         self.refused(base_env(empty, pins, hashlib.sha256(b'').hexdigest())))

    def test_summary_never_carries_private_values(self):
        path, pins, sha = self.package()
        summary = b.validate_package(path, pins, sha)
        self.assertEqual({'cases', 'photos', 'subject', 'originals'}, set(summary))
        self.assertEqual(1, summary['cases'])
        self.assertEqual(2, summary['photos'])
        self.assertEqual(2, summary['originals'])


if __name__ == '__main__':
    unittest.main()
