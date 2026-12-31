"""Tests for the append e2e gate (issue 1213)."""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('require_append_e2e_ran',
                                              ROOT / 'scripts' / 'require_append_e2e_ran.py')
GATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GATE)


def raw(cls, test, code):
    return [
        f'INSTRUMENTATION_STATUS: class={cls}',
        f'INSTRUMENTATION_STATUS: test={test}',
        f'INSTRUMENTATION_STATUS_CODE: {code}',
    ]


class GateTest(unittest.TestCase):
    def test_passed_record_is_accepted(self):
        seen = GATE.outcomes(raw('a.Other', 'x', '0') + raw(GATE.TARGET_CLASS, GATE.TARGET_TEST, '1')
                             + raw(GATE.TARGET_CLASS, GATE.TARGET_TEST, '0'))
        ok, message = GATE.verdict(seen)
        self.assertTrue(ok, message)

    def test_assumption_failure_is_refused(self):
        seen = GATE.outcomes(raw(GATE.TARGET_CLASS, GATE.TARGET_TEST, '1')
                             + raw(GATE.TARGET_CLASS, GATE.TARGET_TEST, '-4'))
        ok, message = GATE.verdict(seen)
        self.assertFalse(ok)
        self.assertIn('assumption-failure', message)

    def test_started_without_a_terminal_record_is_refused(self):
        seen = GATE.outcomes(raw(GATE.TARGET_CLASS, GATE.TARGET_TEST, '1'))
        ok, message = GATE.verdict(seen)
        self.assertFalse(ok)
        self.assertIn('did not pass', message)

    def test_absent_test_is_refused(self):
        seen = GATE.outcomes(raw('a.Other', 'x', '0'))
        ok, message = GATE.verdict(seen)
        self.assertFalse(ok)
        self.assertIn('did not run', message)

    def test_other_class_with_the_same_test_name_is_not_accepted(self):
        seen = GATE.outcomes(raw('a.Other', GATE.TARGET_TEST, '0'))
        ok, _ = GATE.verdict(seen)
        self.assertFalse(ok)

    def test_missing_file_exits_two(self):
        self.assertEqual(GATE.main(['--instrumentation', '/nonexistent/instrumentation.txt']), 2)

    def test_file_with_a_pass_exits_zero(self):
        import os
        import tempfile
        with tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False) as handle:
            handle.write('\n'.join(raw(GATE.TARGET_CLASS, GATE.TARGET_TEST, '0')))
            path = handle.name
        self.addCleanup(os.unlink, path)
        self.assertEqual(GATE.main(['--instrumentation', path]), 0)

    def test_a_second_code_without_a_repeated_test_line_stays_with_that_test(self):
        # `am instrument -r` may emit the start and the terminal code for one test
        # without repeating its class and test lines; both belong to that test.
        lines = ['INSTRUMENTATION_STATUS: class=' + GATE.TARGET_CLASS,
                 'INSTRUMENTATION_STATUS: test=' + GATE.TARGET_TEST,
                 'INSTRUMENTATION_STATUS_CODE: 1',
                 'INSTRUMENTATION_STATUS_CODE: 0']
        seen = GATE.outcomes(lines)
        self.assertEqual(['1', '0'], seen[(GATE.TARGET_CLASS, GATE.TARGET_TEST)])
        self.assertEqual(1, len(seen))

    def test_a_finished_test_does_not_capture_a_later_code_of_its_own(self):
        # The record closes at its terminal code: a stray code with no test line of
        # its own must not be appended to the test that just finished.
        lines = raw(GATE.TARGET_CLASS, GATE.TARGET_TEST, '0') + [
            'INSTRUMENTATION_STATUS_CODE: -2']
        seen = GATE.outcomes(lines)
        self.assertEqual(['0'], seen[(GATE.TARGET_CLASS, GATE.TARGET_TEST)])
        ok, message = GATE.verdict(seen)
        self.assertTrue(ok, message)

    def test_a_new_class_does_not_inherit_the_previous_test_name(self):
        lines = ['INSTRUMENTATION_STATUS: class=com.Other',
                 'INSTRUMENTATION_STATUS: test=' + GATE.TARGET_TEST,
                 'INSTRUMENTATION_STATUS_CODE: 1',
                 'INSTRUMENTATION_STATUS: class=' + GATE.TARGET_CLASS,
                 'INSTRUMENTATION_STATUS_CODE: 0']
        seen = GATE.outcomes(lines)
        self.assertNotIn((GATE.TARGET_CLASS, GATE.TARGET_TEST), seen)
        ok, message = GATE.verdict(seen)
        self.assertFalse(ok)
        self.assertIn('did not run', message)


if __name__ == '__main__':
    unittest.main()
