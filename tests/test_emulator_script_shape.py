"""The emulator action runs each script line in its own sh.

The workflow says so where it records the instrumentation exit code, and the
whole script is written that way: one complete command per line, state passed
between lines through files. A multi-line `if` block therefore breaks (the
opening line is a syntax error on its own) and a gate that exits non-zero
aborts the evidence collection that follows it.

These tests hold the append gate (#1213) to that shape.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / '.github' / 'workflows' / 'android.yml'

BLOCK_OPENERS = ('if ', 'for ', 'while ', 'case ')
BLOCK_CLOSERS = ('fi', 'done', 'esac')


def emulator_script_lines():
    """Return the stripped non-comment lines of the emulator runner's script."""
    lines = WORKFLOW.read_text(encoding='utf-8').splitlines()
    start = None
    for index, line in enumerate(lines):
        if 'android-emulator-runner@' in line:
            start = index
            break
    if start is None:
        raise AssertionError('emulator runner step not found in android.yml')

    script = None
    for line in lines[start:]:
        if line.strip() == 'script: |':
            script = []
            indent = len(line) - len(line.lstrip())
            continue
        if script is None:
            continue
        if not line.strip():
            continue
        if len(line) - len(line.lstrip()) <= indent:
            break
        script.append(line.strip())
    if not script:
        raise AssertionError('emulator runner script not found in android.yml')
    return [line for line in script if not line.startswith('#')]


class EmulatorScriptShapeTest(unittest.TestCase):
    def test_every_block_opens_and_closes_on_one_line(self):
        for line in emulator_script_lines():
            with self.subTest(line=line[:70]):
                if line.startswith(BLOCK_OPENERS):
                    self.assertIn(
                        ';', line,
                        'multi-line shell block: the action gives each line its own sh')
                    self.assertTrue(
                        line.rstrip().endswith(BLOCK_CLOSERS) or
                        re.search(r'\b(fi|done|esac)\s*;', line),
                        'block is not closed on the same line')

    def test_append_gate_records_its_exit_code_instead_of_failing_early(self):
        lines = emulator_script_lines()
        gate = [line for line in lines if 'require_append_e2e_ran.py' in line]
        self.assertEqual(len(gate), 1, 'expected exactly one append gate line')
        self.assertIn('append-gate.rc', gate[0])
        # The gate runs on one leg only, so every other leg still writes a
        # passing code for the presence check that reads the file.
        self.assertIn('else true', gate[0])

    def test_append_gate_code_is_checked_after_evidence_collection(self):
        lines = emulator_script_lines()
        gate_index = next(
            i for i, line in enumerate(lines) if 'require_append_e2e_ran.py' in line)
        check_index = next(
            (i for i, line in enumerate(lines)
             if 'append-gate.rc' in line and line.startswith('test ')),
            None)
        self.assertIsNotNone(check_index, 'append gate code is never checked')
        self.assertGreater(check_index, gate_index)
        # Everything the run keeps as evidence is collected before the checks.
        screenshots = next(
            i for i, line in enumerate(lines) if 'screenshots/m0-synthetic.png' in line)
        self.assertGreater(screenshots, gate_index)
        self.assertGreater(check_index, screenshots)


class CIWiringTest(unittest.TestCase):
    """A test nobody runs protects nothing.

    tests/ suites are not covered by test_script_ci_coverage.py, which reads
    only scripts/test_*.py, so each new tests/ file has to be wired by hand.
    These two are the gate's own tests: wire them, and keep them wired.
    """

    WIRED = ('test_require_append_e2e_ran.py', 'test_emulator_script_shape.py')

    def run_lines(self):
        lines = []
        for workflow in sorted((ROOT / '.github' / 'workflows').glob('*.yml')):
            for line in workflow.read_text(encoding='utf-8').splitlines():
                stripped = line.strip()
                if stripped.startswith('#'):
                    continue
                if 'python' in stripped and 'unittest' in stripped:
                    lines.append(stripped)
        return lines

    def test_both_suites_are_run_by_a_workflow(self):
        lines = self.run_lines()
        for suite in self.WIRED:
            with self.subTest(suite=suite):
                self.assertTrue(
                    any(suite in line for line in lines),
                    'no workflow runs ' + suite)


if __name__ == '__main__':
    unittest.main()
