import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("test_summary", Path(__file__).parents[1] / "scripts/test_summary.py")
summary = importlib.util.module_from_spec(spec)
spec.loader.exec_module(summary)


class InstrumentationStatusTest(unittest.TestCase):
    def parse(self, code, reason=""):
        raw = ("INSTRUMENTATION_STATUS: class=example.Suite\n"
               "INSTRUMENTATION_STATUS: test=example\n"
               "INSTRUMENTATION_STATUS_CODE: 1\n")
        if reason:
            raw += "INSTRUMENTATION_STATUS: stack=" + reason + "\n"
        raw += "INSTRUMENTATION_STATUS_CODE: " + str(code) + "\n"
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "instrumentation.txt"
            p.write_text(raw)
            return summary.load_instrumentation(p)[0]

    def test_assumption_minus_four_is_skipped_with_reason(self):
        reason = "org.junit.AssumptionViolatedException: namespace upgrade opt-in missing"
        case = self.parse(-4, reason)
        self.assertEqual(case.status, "skipped")
        self.assertEqual(case.reason, reason)

    def test_ignored_minus_three_is_skipped(self):
        self.assertEqual(self.parse(-3).status, "skipped")

    def test_real_errors_assertions_and_unknown_codes_still_fail(self):
        for code in (-1, -2, -5, 2):
            with self.subTest(code=code):
                self.assertEqual(self.parse(code, "assertion failed").status, "failed")

    def test_success_still_passes(self):
        self.assertEqual(self.parse(0).status, "passed")


class IncompleteInstrumentationTest(unittest.TestCase):
    """A crashed run with passing tests above it must not pass the gate (API 29 crash seen on a PR run)."""
    def case(self, n, total, code=0):
        return (f"INSTRUMENTATION_STATUS: numtests={total}\nINSTRUMENTATION_STATUS: class=example.Suite\n"
                f"INSTRUMENTATION_STATUS: test=t{n}\nINSTRUMENTATION_STATUS_CODE: 1\n"
                f"INSTRUMENTATION_STATUS: numtests={total}\nINSTRUMENTATION_STATUS: class=example.Suite\n"
                f"INSTRUMENTATION_STATUS: test=t{n}\nINSTRUMENTATION_STATUS_CODE: {code}\n")
    OK_END = "INSTRUMENTATION_RESULT: stream=\n\nOK (2 tests)\n\nINSTRUMENTATION_CODE: -1\n"
    def gate(self, raw):
        import os, subprocess, sys
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "instrumentation.txt"
            p.write_text(raw)
            return subprocess.run([sys.executable, str(Path(__file__).parents[1] / "scripts/test_summary.py"), "--title", "t",
                                   "--instrumentation", str(p), "--check"], capture_output=True, text=True,
                                  env={**os.environ, "GITHUB_STEP_SUMMARY": ""})

    def test_complete_run_still_passes(self):
        r = self.gate(self.case(1, 2) + self.case(2, 2) + self.OK_END)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_process_crash_with_earlier_passes_fails(self):
        raw = self.case(1, 3) + self.case(2, 3) + "INSTRUMENTATION_RESULT: shortMsg=Process crashed.\nINSTRUMENTATION_CODE: 0\n"
        r = self.gate(raw)
        self.assertEqual(r.returncode, 1)
        self.assertIn("incomplete instrumentation run", r.stderr)
        self.assertIn("Process crashed", r.stderr)

    def test_system_crash_abort_marker_fails_even_with_all_tests_counted(self):
        # The marker seen on a real API 29 run: the system restarted and am instrument printed only this.
        raw = self.case(1, 1) + "onError: commandError=false message=INSTRUMENTATION_ABORTED: System has crashed.\nINSTRUMENTATION_ABORTED: System has crashed.\n"
        r = self.gate(raw)
        self.assertEqual(r.returncode, 1)
        self.assertIn("System has crashed", r.stderr)

    def test_missing_terminal_record_fails(self):
        r = self.gate(self.case(1, 2) + self.case(2, 2))
        self.assertEqual(r.returncode, 1)
        self.assertIn("did not finish", r.stderr)

    def test_started_test_that_never_finished_fails(self):
        started_only = ("INSTRUMENTATION_STATUS: numtests=2\nINSTRUMENTATION_STATUS: class=example.Suite\n"
                        "INSTRUMENTATION_STATUS: test=t2\nINSTRUMENTATION_STATUS_CODE: 1\n")
        r = self.gate(self.case(1, 2) + started_only + self.OK_END)
        self.assertEqual(r.returncode, 1)
        self.assertIn("1 of 2 tests finished", r.stderr)

    def test_ordinary_test_failure_still_fails_as_before(self):
        raw = self.case(1, 2) + self.case(2, 2, code=-2) + "INSTRUMENTATION_CODE: -1\n"
        r = self.gate(raw)
        self.assertEqual(r.returncode, 1)
        self.assertIn("1 failed", r.stderr)


class JacocoRequirementTest(unittest.TestCase):
    def run_main(self, xml, *flags):
        import os, subprocess, sys
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "report.xml"
            report.write_text(xml)
            junit = Path(tmp) / "junit"
            junit.mkdir()
            (junit / "TEST-a.xml").write_text('<testsuite name="s" tests="1"><testcase classname="s" name="t"/></testsuite>')
            return subprocess.run([sys.executable, str(Path(__file__).parents[1] / "scripts/test_summary.py"), "--title", "t",
                                   "--junit", str(junit), "--jacoco", str(report), *flags], capture_output=True, text=True, env={**os.environ, "GITHUB_STEP_SUMMARY": ""})

    EMPTY = '<?xml version="1.0"?><report name="app"><sessioninfo id="x" start="1" dump="2"/></report>'
    FULL = '<?xml version="1.0"?><report name="app"><counter type="LINE" missed="25" covered="75"/></report>'

    def test_empty_report_is_stated_as_not_measured_and_fails_when_required(self):
        plain = self.run_main(self.EMPTY)
        self.assertEqual(plain.returncode, 0)
        self.assertIn("not measured", plain.stdout)
        self.assertEqual(self.run_main(self.EMPTY, "--require-jacoco").returncode, 1)

    def test_report_with_line_counter_passes_and_states_the_percentage(self):
        result = self.run_main(self.FULL, "--require-jacoco")
        self.assertEqual(result.returncode, 0)
        self.assertIn("line 75.0%", result.stdout)

    def test_floor_passes_at_or_above_and_fails_below(self):
        self.assertEqual(self.run_main(self.FULL, "--min-line-coverage", "75").returncode, 0)
        below = self.run_main(self.FULL, "--min-line-coverage", "80")
        self.assertEqual(below.returncode, 1)
        self.assertIn("below the floor", below.stderr)

    def test_invalid_floor_cannot_bypass_gate_with_nan_or_out_of_range(self):
        for floor in ('nan', 'inf', '-inf', '-1', '101'):
            with self.subTest(floor=floor):
                result = self.run_main(self.FULL, '--min-line-coverage=' + floor)
                self.assertNotEqual(0, result.returncode)
                self.assertIn('finite percentage', result.stderr)

    def test_floor_fails_when_nothing_was_measured(self):
        result = self.run_main(self.EMPTY, "--min-line-coverage", "50")
        self.assertEqual(result.returncode, 1)
        self.assertIn("cannot check the floor", result.stderr)
