"""The dispatch route and its preflight must read the package with the same reader (issue #1245).

The preflight's answer only stands for the filing run if both pick the same reader. The
preflight tests patch the reader out, so before this file an edit to the confirm values or
to the reader selection alone was invisible. These tests pin the mapping directly, and the
run path and the preflight path both go through package_route, so one mapping serves both.
"""
from pathlib import Path
from unittest.mock import Mock, patch
import unittest

import approved_batch_worker as w
import fenced_direct_case

ISSUE = 'FILE_APPROVED_ISSUE_BATCH_ONCE'
RECOVERY = w.RECOVERY_CONFIRM
REPORT_BATCH = 'FILE_APPROVED_REPORT_BATCH_ONCE'
DIRECT = fenced_direct_case.CONFIRM
LEGACY = 'FILE_APPROVED_BATCH_ONCE'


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
        root = Path('/nonexistent/synthetic-staging')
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
                    self.assertEqual(w.validate_package(root, {'BATCH_CONFIRM': confirm}), 'report')
                    report_reader.assert_called_once_with(root / 'input.zip')
                    report_reader.reset_mock()

            self.assertEqual(w.validate_package(root, {'BATCH_CONFIRM': LEGACY}), 'legacy')
            legacy_reader.assert_called_once_with(root / 'input.zip')
            self.assertEqual(issue_reader.call_count, 0)


if __name__ == '__main__':
    unittest.main()
