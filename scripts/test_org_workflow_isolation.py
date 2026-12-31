"""Workflow structure regression for the organization execution mirror. No GitHub, credentials or municipal effects.

Reads workflow text with a small line scanner instead of a YAML parser, so this suite runs in
every job that executes it without adding a dependency to jobs that install nothing.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / '.github/workflows'
NAME = "github.repository == 'reihlinstinct/parking-reporter-app'"
ID = "github.repository_id == '1411863751'"
ORG = "github.repository == 'civic-form-tools/parking-reporter-app'"
ORGID = "github.repository_id == '1475764912'"
GUARD = NAME + ' && ' + ID
PAIR = '((' + NAME + ' && ' + ID + ') || (' + ORG + ' && ' + ORGID + '))'
# Baseline is intentional: changes in the workflow inventory or job counts need review.
EXPECTED_JOB_COUNTS = {
    'android.yml': 5,
    'api-bridge.yml': 1,
    'api-vpn-login-proof.yml': 1,
    'api29-memory.yml': 2,
    'api29-recovery-proof.yml': 1,
    'approved-case-batch.yml': 2,
    'approved-photo-append.yml': 2,
    'case-readonly.yml': 1,
    'city-readonly-checks.yml': 1,
    'clusterfuzzlite.yml': 1,
    'codeql.yml': 1,
    'diagnose-batch-input.yml': 1,
    'ios-bridge-broker.yml': 1,
    'display-weekly.yml': 1,
    'emulator-rotating.yml': 2,
    'emulator-snapshot-benchmark.yml': 3,
    'emulator-snapshot-producer.yml': 1,
    'emulator-snapshot-restore-proof.yml': 1,
    'emulator-weekly.yml': 2,
    'gemini-review.yml': 1,
    'gitleaks.yml': 1,
    'layout.yml': 1,
    'live-batch-hybrid.yml': 1,
    'm0-engine-trial.yml': 1,
    'manual-gpg-signing.yml': 2,
    'namespace-upgrade-proof.yml': 1,
    'persistent-preview.yml': 1,
    'privacy-guard.yml': 1,
    'package-approved-report.yml': 1,
    'private-ocr-benchmark.yml': 1,
    'readme-dashboard.yml': 2,
    'release.yml': 2,
    'repository-checks.yml': 4,
    'review-gate-sweep-request.yml': 1,
    'review-gate.yml': 1,
    'review-notification.yml': 1,
    'scorecard.yml': 3,
    'side-by-side-preview.yml': 1,
    'submission-branch.yml': 2,
    'supervised-api-trial.yml': 1,
    'two-car-ci.yml': 1,
    'vuln-scan.yml': 2,
    'wiki-sync.yml': 2,
}
SELECTED_REFS = {
    'approved-case-batch.yml': "(github.ref == 'refs/heads/main' || startsWith(github.ref, 'refs/heads/submission/stable-main-'))",
    'submission-branch.yml': "startsWith(github.ref, 'refs/heads/submission/')",
}
SELECTED = SELECTED_REFS.keys()
ALLOWED_FALSE = {'api-vpn-login-proof.yml', 'live-batch-hybrid.yml'}
ACTOR = "github.actor_id == '337939899'"
TRIGGER = "github.triggering_actor == 'reihlinstinct'"
ATTEMPT = 'github.run_attempt == 1'
JOB = re.compile(r'^  ([A-Za-z0-9_.-]+):\s*$')


def jobs(text):
    """Yield (job name, its own if: condition) for every job in the workflow text."""
    lines = text.splitlines()
    try:
        start = lines.index('jobs:') + 1
    except ValueError:
        return
    spans, cur = [], None
    for i in range(start, len(lines)):
        line = lines[i]
        if line.strip() and not line.startswith(' '):
            break
        if JOB.match(line):
            if cur is not None:
                spans.append((cur, i))
            cur = i
    if cur is not None:
        spans.append((cur, len(lines)))
    for lo, hi in spans:
        name = JOB.match(lines[lo]).group(1)
        condition = ''
        for i in range(lo + 1, hi):
            if not lines[i].startswith('    if:'):
                continue
            value = lines[i][len('    if:'):].strip()
            if len(value) > 1 and value[0] == value[-1] == '"':
                value = value[1:-1].replace('\\"', '"')
            folded = value in ('>-', '|', '>', '|-')
            continued = value.startswith('${{') and not value.rstrip().endswith('}}')
            parts = [] if folded else [value]
            if folded or continued:
                j = i + 1
                while j < hi:
                    if folded and not lines[j].startswith('      '):
                        break
                    piece = lines[j].strip()
                    if continued and piece.endswith('}}'):
                        parts.append(piece)
                        break
                    parts.append(piece)
                    j += 1
            condition = ' '.join(p for p in parts if p)
            break
        yield name, condition


def violations(text, selected=False):
    """Reasons this workflow's jobs do not match the isolation contract. Empty means it holds."""
    found = []
    for name, condition in jobs(text):
        where = name
        if condition == '${{ false }}':
            found.append(where + ': deliberate false job outside the allowed set')
            continue
        if selected:
            found.append(where + ': a selected workflow job needs its own exact review')
            continue
        if GUARD not in condition:
            found.append(where + ': original-only guard missing')
        if ORG in condition or ORGID in condition:
            found.append(where + ': mirror identity must not appear on an unselected job')
        if condition != '${{ ' + GUARD + ' }}' and not condition.startswith('${{ (' + GUARD + ') && ('):
            found.append(where + ': guard is not the leading conjunction')
    return found


def has_expected_ref(filename, condition):
    expected = SELECTED_REFS[filename]
    # The complete ref expression must remain a conjunction, not an alternative route.
    return (' && ' + expected + ' && ' in condition or condition.endswith(' && ' + expected + ' }}')) and (
        condition.count('github.ref') == expected.count('github.ref'))


class IsolationTest(unittest.TestCase):
    def test_inventory_and_job_counts_are_pinned_per_workflow(self):
        workflows = sorted(WF.glob('*.yml')) + sorted(WF.glob('*.yaml'))
        self.assertEqual(set(EXPECTED_JOB_COUNTS), {path.name for path in workflows})
        for path in workflows:
            with self.subTest(workflow=path.name):
                self.assertEqual(EXPECTED_JOB_COUNTS[path.name], len(list(jobs(path.read_text()))))

    def test_every_unselected_job_is_original_only_including_schedules_and_always(self):
        workflows = sorted(WF.glob('*.yml')) + sorted(WF.glob('*.yaml'))
        for path in workflows:
            text = path.read_text()
            found = list(jobs(text))
            for name, condition in found:
                if path.name in SELECTED:
                    continue
                with self.subTest(workflow=path.name, job=name):
                    if condition == '${{ false }}':
                        self.assertIn(path.name, ALLOWED_FALSE)
                    else:
                        self.assertIn(GUARD, condition)
                        self.assertNotIn(ORG, condition)
                        self.assertNotIn(ORGID, condition)
                        self.assertTrue(
                            condition == '${{ ' + GUARD + ' }}' or condition.startswith('${{ (' + GUARD + ') && ('),
                            condition)

    def test_selected_source_jobs_have_only_exact_org_pair_and_actor(self):
        for filename in SELECTED:
            text = (WF / filename).read_text()
            first = next(jobs(text))
            name, condition = first
            with self.subTest(workflow=filename, job=name):
                for marker in (NAME, ID, ORG, ORGID, ACTOR, TRIGGER, ATTEMPT):
                    self.assertIn(marker, condition)
                self.assertTrue(has_expected_ref(filename, condition), condition)

    def test_swapping_the_selected_workflows_ref_clauses_is_refused(self):
        batch, submission = SELECTED_REFS
        for filename, other in ((batch, submission), (submission, batch)):
            with self.subTest(workflow=filename):
                _, condition = next(jobs((WF / filename).read_text()))
                changed = condition.replace(SELECTED_REFS[filename], SELECTED_REFS[other])
                self.assertNotEqual(condition, changed)
                self.assertFalse(has_expected_ref(filename, changed))

    def test_selected_submit_jobs_are_original_only(self):
        """The submit jobs are skipped by the unselected sweep, so assert them here."""
        for filename in SELECTED:
            text = (WF / filename).read_text()
            rest = list(jobs(text))[1:]
            self.assertTrue(rest, filename + ': expected a submit job after the source job')
            for name, condition in rest:
                with self.subTest(workflow=filename, job=name):
                    self.assertIn(GUARD, condition)
                    self.assertNotIn(ORG, condition)
                    self.assertNotIn(ORGID, condition)

    def test_flipping_the_original_id_is_refused(self):
        text = (WF / 'android.yml').read_text()
        self.assertEqual(violations(text), [])
        flipped = text.replace(ID, "github.repository_id == '1475764912'")
        self.assertNotEqual(text, flipped)
        self.assertTrue(violations(flipped))

    def test_dropping_the_guard_is_refused(self):
        text = (WF / 'layout.yml').read_text()
        stripped = re.sub(r'^    if: .*\n', '', text, count=1, flags=re.M)
        self.assertNotEqual(text, stripped)
        self.assertTrue(violations(stripped))


class TrialPinIsolationTest(unittest.TestCase):
    def test_exact_guarded_trial_pins_only(self):
        import check_repository
        text = (WF / 'supervised-api-trial.yml').read_text()
        self.assertTrue(check_repository.trial_job_pinned(text))
        for before, after in [("github.repository_id == '1411863751'", "github.repository_id == '1475764912'"),
                              ("&& (github.ref", "|| (github.ref"),
                              ("GPS_ONLY_ONCE", "OTHER"),
                              ("private_data_commit == '", "private_data_commit != '"),
                              ("approved_outer_sha256 == '", "approved_outer_sha256 != '")]:
            with self.subTest(change=before):
                self.assertNotEqual(text, text.replace(before, after))
                self.assertFalse(check_repository.trial_job_pinned(text.replace(before, after)))


if __name__ == '__main__':
    unittest.main()
