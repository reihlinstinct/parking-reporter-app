"""The dispatch route and its preflight must read the package with the same reader (issue #1245).

The preflight's answer only stands for the filing run if both pick the same reader. The
preflight tests patch the reader out, so before this file an edit to the confirm values or
to the reader selection alone was invisible. These tests pin the mapping directly, and the
run path and the preflight path both go through package_route, so one mapping serves both.
"""
import hashlib
from pathlib import Path
import tempfile
from unittest.mock import Mock, patch
import unittest

import approved_batch_worker as w
import fenced_direct_case

ISSUE = 'FILE_APPROVED_ISSUE_BATCH_ONCE'
RECOVERY = w.RECOVERY_CONFIRM
REPORT_BATCH = 'FILE_APPROVED_REPORT_BATCH_ONCE'
DIRECT = fenced_direct_case.CONFIRM
LEGACY = 'FILE_APPROVED_BATCH_ONCE'
PIN = w.BATCH_LAYOUT_PIN


class PackageRouteTest(unittest.TestCase):
    def test_each_confirm_value_maps_to_its_documented_route(self):
        # (recovering, issue, direct, general) for every confirm the guard accepts, plus the
        # legacy single-batch value that falls through to the default reader.
        cases = (
            (ISSUE, (False, True, False, False)),
            (RECOVERY, (True, True, False, False)),
            (REPORT_BATCH, (False, False, False, True)),
            (DIRECT, (False, False, True, True)),
            (LEGACY, (False, False, False, False)),
        )
        for confirm, expected in cases:
            with self.subTest(confirm=confirm):
                self.assertEqual(w.package_route({'BATCH_CONFIRM': confirm}), expected)

    def test_a_missing_confirm_reads_as_the_default_route(self):
        self.assertEqual(w.package_route({}), (False, False, False, False))

    def test_each_route_reads_the_package_with_its_own_reader(self):
        # The batch route names its layout digest, so the staging file has to exist here.
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        (root / 'input.zip').write_bytes(b'synthetic-batch-layout')
        digest = hashlib.sha256(b'synthetic-batch-layout').hexdigest()
        issue_reader = Mock(return_value='issue')
        report_reader = Mock(return_value='report')
        legacy_reader = Mock(return_value='legacy')
        with patch('issue_batch_package.validate', issue_reader), \
                patch('approved_report_batch.validate_batch_package', report_reader), \
                patch.object(w, 'validate', legacy_reader):
            self.assertEqual(w.validate_package(root, {'BATCH_CONFIRM': ISSUE}), 'issue')
            issue_reader.assert_called_once_with(root / 'input.zip')
            issue_reader.reset_mock()

            self.assertEqual(w.validate_package(root, {'BATCH_CONFIRM': RECOVERY}), 'issue')
            issue_reader.assert_called_once_with(root / 'input.zip', recovery=True)
            issue_reader.reset_mock()

            for confirm in (REPORT_BATCH, DIRECT):
                with self.subTest(confirm=confirm):
                    self.assertEqual(w.validate_package(root, {'BATCH_CONFIRM': confirm, PIN: digest}), 'report')
                    report_reader.assert_called_once_with(root / 'input.zip')
                    report_reader.reset_mock()

            self.assertEqual(w.validate_package(root, {'BATCH_CONFIRM': LEGACY}), 'legacy')
            legacy_reader.assert_called_once_with(root / 'input.zip')
            self.assertEqual(issue_reader.call_count, 0)


class BatchLayoutPinTest(unittest.TestCase):
    """The batch digest the packager pins must be read by the lane that consumes the package."""

    def package(self, body=b'synthetic-batch-layout'):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / 'input.zip'
        path.write_bytes(body)
        return path, hashlib.sha256(body).hexdigest()

    def test_a_matching_digest_is_accepted_and_returned(self):
        path, digest = self.package()
        self.assertEqual(w.verify_batch_pin(path, {PIN: digest}), digest)

    def test_a_changed_package_is_refused(self):
        path, digest = self.package()
        path.write_bytes(b'synthetic-batch-layout with one byte more')
        with self.assertRaises(Exception) as caught:
            w.verify_batch_pin(path, {PIN: digest})
        self.assertIn('digest changed', str(caught.exception))

    def test_a_malformed_pin_is_refused_before_the_reader_runs(self):
        path, digest = self.package()
        for pin in ('not-a-digest', digest.upper(), digest[:63]):
            with self.subTest(pin=pin), self.assertRaises(Exception) as caught:
                w.verify_batch_pin(path, {PIN: pin})
            self.assertIn('pin refused', str(caught.exception))

    def test_the_batch_route_must_name_its_digest(self):
        path, digest = self.package()
        with self.assertRaises(Exception) as caught:
            w.verify_batch_pin(path, {'BATCH_CONFIRM': REPORT_BATCH})
        self.assertIn('batch layout pin required', str(caught.exception))
        self.assertEqual(w.verify_batch_pin(path, {'BATCH_CONFIRM': REPORT_BATCH, PIN: digest}), digest)

    def test_other_routes_may_omit_the_pin_but_are_still_checked_when_they_name_one(self):
        path, digest = self.package()
        for confirm in (ISSUE, RECOVERY, DIRECT, LEGACY):
            with self.subTest(confirm=confirm):
                self.assertIsNone(w.verify_batch_pin(path, {'BATCH_CONFIRM': confirm}))
                self.assertEqual(w.verify_batch_pin(path, {'BATCH_CONFIRM': confirm, PIN: digest}), digest)
                with self.assertRaises(Exception):
                    w.verify_batch_pin(path, {'BATCH_CONFIRM': confirm, PIN: '0' * 64})

    def test_the_preflight_reader_path_checks_the_pin_before_reading(self):
        path, digest = self.package()
        root = path.parent
        reader = Mock(return_value='report')
        with patch('approved_report_batch.validate_batch_package', reader):
            with self.assertRaises(Exception):
                w.validate_package(root, {'BATCH_CONFIRM': REPORT_BATCH, PIN: '0' * 64})
            self.assertEqual(reader.call_count, 0)
            self.assertEqual(w.validate_package(root, {'BATCH_CONFIRM': REPORT_BATCH, PIN: digest}), 'report')
            reader.assert_called_once_with(root / 'input.zip')


if __name__ == '__main__':
    unittest.main()
