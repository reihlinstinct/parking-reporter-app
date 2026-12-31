"""The emulator action runs each script line in its own sh.

Both emulator workflows say so where they record the instrumentation exit
code, and both scripts are written that way: one complete command per line,
state passed between lines through files. A multi-line `if` block therefore
breaks (the opening line is a syntax error on its own) and a gate that exits
non-zero aborts the evidence collection that follows it.

These tests hold the append gate (#1213) to that shape in both workflows, and
fail if either new test suite loses its CI wiring.
"""

import importlib.util
import re
import shlex
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = (
    ROOT / '.github' / 'workflows' / 'android.yml',
    ROOT / '.github' / 'workflows' / 'emulator-weekly.yml',
)

BLOCK_OPENERS = ('if ', 'for ', 'while ', 'case ')
BLOCK_CLOSERS = ('fi', 'done', 'esac')


def emulator_script_lines(workflow=WORKFLOWS[0]):
    """Return the stripped non-comment lines of the emulator runner's script."""
    lines = workflow.read_text(encoding='utf-8').splitlines()
    start = None
    for index, line in enumerate(lines):
        if 'android-emulator-runner@' in line:
            start = index
            break
    if start is None:
        raise AssertionError('emulator runner step not found in ' + workflow.name)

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
        raise AssertionError('emulator runner script not found in ' + workflow.name)
    return [line for line in script if not line.startswith('#')]


class EmulatorScriptShapeTest(unittest.TestCase):
    def test_every_block_opens_and_closes_on_one_line(self):
        for workflow in WORKFLOWS:
            for line in emulator_script_lines(workflow):
                with self.subTest(workflow=workflow.name, line=line[:70]):
                    if line.startswith(BLOCK_OPENERS):
                        self.assertIn(
                            ';', line,
                            'multi-line shell block: the action gives each line its own sh')
                        self.assertTrue(
                            line.rstrip().endswith(BLOCK_CLOSERS) or
                            re.search(r'\b(fi|done|esac)\s*;', line),
                            'block is not closed on the same line')

    def test_append_gate_records_its_exit_code_instead_of_failing_early(self):
        for workflow in WORKFLOWS:
            with self.subTest(workflow=workflow.name):
                lines = emulator_script_lines(workflow)
                gate = [line for line in lines if 'require_append_e2e_ran.py' in line]
                self.assertEqual(len(gate), 1, 'expected exactly one append gate line')
                self.assertIn('append-gate.rc', gate[0])
                # The gate runs on some legs only, so every other leg still
                # writes a passing code for the check that reads the file.
                self.assertIn('else true', gate[0])

    def test_android_yml_keeps_its_explicit_screenshot_copies_after_the_gate(self):
        # The per-PR script copies eight named screenshots one by one; the generic
        # run-as loop is not the whole evidence set, so pin the explicit copies.
        lines = emulator_script_lines(WORKFLOWS[0])
        gate_index = next(
            i for i, line in enumerate(lines) if 'require_append_e2e_ran.py' in line)
        explicit = [
            i for i, line in enumerate(lines)
            if 'screenshots/' in line and 'cat' in line and line.startswith('adb shell run-as')]
        self.assertGreaterEqual(len(explicit), 8, 'expected the eight explicit copies')
        self.assertTrue(all(i > gate_index for i in explicit))

    def test_append_gate_code_is_checked_after_evidence_collection(self):
        for workflow in WORKFLOWS:
            with self.subTest(workflow=workflow.name):
                lines = emulator_script_lines(workflow)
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
                    i for i, line in enumerate(lines)
                    if 'screenshots/' in line and line.startswith('for f in'))
                self.assertGreater(screenshots, gate_index)
                self.assertGreater(check_index, screenshots)


class CIWiringTest(unittest.TestCase):
    """A test nobody runs protects nothing.

    tests/ suites are not covered by test_script_ci_coverage.py, which reads
    only scripts/test_*.py, so each new tests/ file has to be wired by hand.
    These two are the gate's own tests: wire them, and keep them wired.

    Recognition is the coverage script's own, imported rather than re-derived:
    only `run:` bodies, only a real python invocation, and the suite has to be
    one of that command's arguments. A line that merely mentions python and
    unittest in a name, a comment or a path filter wires nothing.
    """

    WIRED = ('test_require_append_e2e_ran.py', 'test_emulator_script_shape.py')

    def coverage(self):
        spec = importlib.util.spec_from_file_location(
            'test_script_ci_coverage', ROOT / 'tests' / 'test_script_ci_coverage.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def suite_arguments(self):
        """Every file name a workflow's `run:` steps pass to a real python command."""
        coverage = self.coverage()
        found = set()
        for workflow in sorted((ROOT / '.github' / 'workflows').glob('*.yml')):
            for line in coverage.run_lines(workflow.read_text(encoding='utf-8')):
                if not coverage.PYTHON.match(line):
                    continue
                try:
                    command = shlex.split(line, comments=True)
                except ValueError:
                    continue
                if not command or not coverage.PYTHON.fullmatch(command[0]):
                    continue
                found.update(Path(argument).name for argument in command[1:])
        return found

    def test_both_suites_are_run_by_a_workflow(self):
        found = self.suite_arguments()
        for suite in self.WIRED:
            with self.subTest(suite=suite):
                self.assertIn(suite, found, 'no workflow runs ' + suite)


class AppendGateDriftTest(unittest.TestCase):
    """A camera leg without the gate is the #1213 hole again.

    The gate is chosen by matrix data (`append_gate`), never by an API number
    written into the script: a hardcoded level silently stops covering the
    suite the day the matrix changes, and nobody notices because the leg still
    runs. These tests make the decision explicit per leg and keep the two
    settings paired.
    """

    CAMERA = '-camera-back emulated'
    ANDROID = WORKFLOWS[0]
    WEEKLY = WORKFLOWS[1]

    def workflow(self, path):
        import yaml
        return yaml.safe_load(path.read_text(encoding='utf-8'))

    def matrix_job(self, path):
        """The job that fans out over API levels (its key differs between the two files)."""
        for job in self.workflow(path)['jobs'].values():
            matrix = ((job or {}).get('strategy') or {}).get('matrix') or {}
            if 'api' in matrix:
                return job
        self.fail('no emulator matrix job in ' + path.name)

    def legs(self, path):
        """Every emulator matrix leg, its base settings merged with its include entry."""
        matrix = self.matrix_job(path)['strategy']['matrix']
        legs = {api: {'api': api} for api in matrix['api']}
        for entry in matrix.get('include', []):
            api = entry.get('api')
            self.assertIsNotNone(api, 'matrix include entry without an api: ' + repr(entry))
            legs.setdefault(api, {'api': api}).update(entry)
        return legs

    def job_camera(self, path):
        """True when the runner step itself asks for the back camera on every leg."""
        for step in self.matrix_job(path)['steps']:
            options = step.get('with', {}).get('emulator-options')
            if options:
                return self.CAMERA in options
        return False

    def has_camera(self, path, leg):
        return self.CAMERA in (leg.get('emu_features') or '') or self.job_camera(path)

    def test_a_leg_with_its_own_camera_carries_the_append_gate(self):
        # A per-leg camera is what made the append suite run on that leg; running it
        # without the gate is exactly the state #1213 was opened for.
        for path in WORKFLOWS:
            for api, leg in self.legs(path).items():
                if self.CAMERA in (leg.get('emu_features') or ''):
                    with self.subTest(workflow=path.name, api=api):
                        self.assertEqual('1', leg.get('append_gate'),
                                         'leg has a camera but no append gate')

    def test_a_gated_leg_has_a_camera(self):
        # The gate demands a passed record; without a camera the suite cannot pass,
        # so a gated leg with no camera is a leg that fails for the wrong reason.
        for path in WORKFLOWS:
            for api, leg in self.legs(path).items():
                if leg.get('append_gate') == '1':
                    with self.subTest(workflow=path.name, api=api):
                        self.assertTrue(self.has_camera(path, leg),
                                        'gated leg has no back camera')

    def test_every_android_leg_declares_its_gate(self):
        # The per-PR camera is job-wide, so adding a leg to `api:` must not silently
        # inherit the old hardcoded answer: each leg states its own append_gate.
        for api, leg in self.legs(self.ANDROID).items():
            with self.subTest(api=api):
                self.assertIn(leg.get('append_gate'), ('0', '1'),
                              'android leg does not declare append_gate')

    def test_the_gate_is_selected_by_matrix_data_not_by_an_api_number(self):
        for path in WORKFLOWS:
            gate = [line for line in emulator_script_lines(path)
                    if 'require_append_e2e_ran.py' in line]
            with self.subTest(workflow=path.name):
                self.assertEqual(len(gate), 1, 'expected exactly one append gate line')
                self.assertIn('matrix.append_gate', gate[0],
                              'the gate is not selected by matrix data')
                self.assertNotIn('matrix.api', gate[0],
                                 'the gate is selected by a hardcoded API level')

    def test_each_workflow_gates_at_least_one_leg(self):
        for path in WORKFLOWS:
            gated = [api for api, leg in self.legs(path).items()
                     if leg.get('append_gate') == '1']
            with self.subTest(workflow=path.name):
                self.assertTrue(gated, 'no leg of this workflow gates the append suite')


if __name__ == '__main__':
    unittest.main()
