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
SELECTED = {'approved-case-batch.yml', 'submission-branch.yml'}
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


class IsolationTest(unittest.TestCase):
    def test_every_unselected_job_is_original_only_including_schedules_and_always(self):
        workflows = sorted(WF.glob('*.yml')) + sorted(WF.glob('*.yaml'))
        self.assertGreaterEqual(len(workflows), 30, 'workflow set looks truncated')
        checked = 0
        for path in workflows:
            text = path.read_text()
            found = list(jobs(text))
            # A workflow whose jobs this scanner cannot read must fail loudly, not
            # silently contribute zero jobs and let a reformat hide real ones.
            self.assertTrue(found, path.name + ': no jobs recognised; scanner or file shape changed')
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
                    checked += 1
        self.assertGreaterEqual(checked, 40, 'scanner found too few jobs')

    def test_selected_source_jobs_have_only_exact_org_pair_and_actor(self):
        for filename in SELECTED:
            text = (WF / filename).read_text()
            first = next(jobs(text))
            name, condition = first
            with self.subTest(workflow=filename, job=name):
                for marker in (NAME, ID, ORG, ORGID, ACTOR, TRIGGER, ATTEMPT):
                    self.assertIn(marker, condition)
                # The retained ref restriction is part of the same condition.
                self.assertTrue("github.ref == 'refs/heads/main'" in condition
                                or "startsWith(github.ref, 'refs/heads/submission/" in condition,
                                condition)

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
