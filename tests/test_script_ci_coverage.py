"""Offline wiring check for top-level scripts/test_*.py files (issue #1084).

This is a static check, not proof that a workflow ran. It recognizes the
repository's direct Python runs, run_unittest_file.py, and unittest discovery.
"""

from fnmatch import fnmatchcase
from pathlib import Path
import re
import shlex
import unittest

ROOT = Path(__file__).resolve().parents[1]
RUN = re.compile(r"^( *)(?:- +)?run: *(.*)$")
PYTHON = re.compile(r"(?:[^\s]+/)?python(?:3(?:\.\d+)?)?")

# Already unwired on main when the guard was added. Don't silently add to this
# baseline; remove entries as the suites are wired. VPN admission is PR #1081.
LEGACY_UNWIRED = {
    "test_address_display_coverage.py",
    "test_build_adhoc_batch_package.py",
    "test_checkout_annotations.py",
    "test_diagnose_batch_input.py",
    "test_native_intent_contract.py",
    "test_native_intent_runner_import.py",
    "test_native_wire_contract.py",
    "test_review_main_confinement.py",
    "test_stage_issue_ack_owner.py",
    "test_vpn_login_admission.py",
}


def run_lines(workflow):
    """Yield lines from run: steps, not path filters, names or comments."""
    block_indent = None
    for line in workflow.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        if block_indent is not None and indent > block_indent:
            yield line.strip()
            continue
        block_indent = None
        match = RUN.fullmatch(line)
        if not match:
            continue
        body = match[2]
        if re.fullmatch(r"[|>][-+]? *(?:#.*)?", body):
            block_indent = indent + (2 if line.lstrip().startswith("- ") else 0)
        elif body:
            yield body


def unwired_suites(suites, workflows, *, exempt=()):
    """Find suite names without a recognized CI command."""
    explicit, patterns = set(), set()
    for workflow in workflows:
        for line in run_lines(workflow):
            if not PYTHON.match(line):
                continue
            try:
                python, *args = shlex.split(line, comments=True)
            except ValueError:
                continue
            if not PYTHON.fullmatch(python):
                continue
            if args[:1] == ["scripts/run_unittest_file.py"]:
                args = args[1:]
            if args and re.fullmatch(r"(?:\./)?scripts/test_[^/]+\.py", args[0]):
                explicit.add(Path(args[0]).name)
            elif args[:3] == ["-m", "unittest", "discover"] and "-s" in args:
                options = dict(zip(args, args[1:]))
                if options.get("-s") in {"scripts", "./scripts", "scripts/"}:
                    patterns.add(options.get("-p", "test*.py"))
    return sorted(
        suite
        for suite in set(suites) - explicit - set(exempt)
        if not any(fnmatchcase(suite, pattern) for pattern in patterns)
    )


class ScriptCICoverageTest(unittest.TestCase):
    def test_all_new_script_suites_have_ci_wiring(self):
        suites = {path.name for path in (ROOT / "scripts").glob("test_*.py") if path.is_file()}
        workflows = [
            path.read_text(encoding="utf-8")
            for path in sorted((ROOT / ".github/workflows").iterdir())
            if path.suffix in {".yml", ".yaml"}
        ]
        self.assertTrue(suites, "No scripts/test_*.py suites found")
        self.assertTrue(workflows, "No workflow files found")
        missing = unwired_suites(suites, workflows, exempt=LEGACY_UNWIRED)
        self.assertEqual(missing, [], "No CI command runs: " + ", ".join(missing))

    def test_detects_an_unwired_suite_even_when_mentioned_in_workflow(self):
        workflow = """
    paths:
      - scripts/test_unwired.py
    steps:
      - name: This mentions scripts/test_unwired.py but does not run it
        run: python3 scripts/test_direct.py
      - run: |
          /tmp/venv/bin/python scripts/run_unittest_file.py scripts/test_wrapped.py
          python3 -m unittest discover -s scripts -p 'test_issue_*.py'
          # python3 scripts/test_unwired.py
          python3 -m unittest discover -s tests -p 'test_unwired.py'
"""
        suites = {"test_direct.py", "test_wrapped.py", "test_issue_found.py", "test_unwired.py"}
        self.assertEqual(unwired_suites(suites, [workflow]), ["test_unwired.py"])

    def test_removed_command_or_discovery_pattern_exposes_orphans(self):
        workflow = "steps:\n  - run: python3 -m unittest discover -s scripts -p 'test_issue_*.py'\n"
        self.assertEqual(unwired_suites({"test_issue_a.py"}, [workflow]), [])
        self.assertEqual(
            unwired_suites({"test_issue_a.py"}, [workflow.replace("test_issue_", "test_other_")]),
            ["test_issue_a.py"],
        )
