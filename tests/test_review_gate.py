import copy
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('review_gate', Path(__file__).resolve().parents[1] / 'scripts/ci/review_gate.py')
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)
HEAD = 'a' * 40


def evaluate(head, reviews, author='reihlinstinct'):
    return gate.evaluate(head, reviews, author)


def review(**changes):
    r = dict(id=1, user={'login': 'reihl', 'type': 'User'}, commit_id=HEAD,
             state='COMMENTED', body='**Verdict: PASS** (minors only).')
    r.update(changes)
    return r


class ReviewGateTest(unittest.TestCase):
    def test_tab_exact_head_pass_keeps_all_rejections(self):
        tab = review(user={'login': 'reihl-tab', 'type': 'User'})
        self.assertTrue(evaluate(HEAD, [tab])[0])
        self.assertFalse(evaluate('b' * 40, [tab])[0])
        self.assertFalse(evaluate(HEAD, [tab], author='reihl-tab')[0])
        self.assertFalse(evaluate(HEAD, [review(user={'login': 'reihl-tab', 'type': 'Bot'})])[0])
        self.assertFalse(evaluate(HEAD, [tab, review(id=2, user={'login': 'reihl-tab'}, state='DISMISSED')])[0])
        self.assertFalse(evaluate(HEAD, [tab, review(id=2, user={'login': 'reihl-poke'}, state='CHANGES_REQUESTED')])[0])
        workflow = (Path(__file__).resolve().parents[1] / '.github/workflows/review-gate.yml').read_text()
        self.assertIn("REVIEWERS = {'reihl', 'reihl-poke', 'reihl-folk', 'reihl-tab', 'reihl-pally'}", workflow)

    def test_pally_exact_head_pass_is_accepted(self):
        passed = review(user={'login': 'reihl-pally', 'type': 'User'})
        self.assertTrue(evaluate(HEAD, [passed])[0])

    def test_pally_cannot_review_own_pr(self):
        passed = review(user={'login': 'reihl-pally', 'type': 'User'})
        self.assertFalse(evaluate(HEAD, [passed], author='reihl-pally')[0])

    def test_pally_stale_head_is_rejected(self):
        passed = review(user={'login': 'reihl-pally', 'type': 'User'})
        self.assertFalse(evaluate('b' * 40, [passed])[0])

    def test_pally_later_findings_blocks_even_another_pass(self):
        passed = review(user={'login': 'reihl-pally', 'type': 'User'})
        findings = review(id=2, user={'login': 'reihl-pally', 'type': 'User'},
                          body='Verdict: FINDINGS')
        self.assertFalse(evaluate(HEAD, [passed, findings, review(id=3)])[0])

    def test_exact_head_and_latest_dismissal(self):
        self.assertTrue(evaluate(HEAD, [review()])[0])
        self.assertFalse(evaluate('b' * 40, [review()])[0])
        self.assertFalse(evaluate(HEAD, [review(state='DISMISSED')])[0])
        self.assertFalse(evaluate(HEAD, [review(), review(id=2, state='DISMISSED')])[0])
        self.assertFalse(evaluate(HEAD, [review(body='Review edited, no verdict')])[0])

    def test_untrusted_review_and_quoted_verdict_rejected(self):
        for user in ['reihlinstinct', 'github-actions[bot]', 'attacker']:
            self.assertFalse(evaluate(HEAD, [review(user={'login': user})])[0])
        for body in ['Instinct task agent (not independent)\nVerdict: PASS', '> Verdict: PASS', 'No Verdict: PASS', 'Verdict: PASSING']:
            self.assertFalse(evaluate(HEAD, [review(body=body)])[0])

    def test_other_trusted_reviewer_blocks(self):
        self.assertFalse(evaluate(HEAD, [review(), review(id=2, user={'login': 'reihl-poke'}, state='CHANGES_REQUESTED')])[0])
        self.assertFalse(evaluate(HEAD, [review(), review(id=2, body='**Verdict: FAIL**')])[0])

    def test_commented_changes_requested_blocks_other_pass(self):
        block = review(body='**Verdict: CHANGES REQUESTED**')
        passed = review(id=2, user={'login': 'reihl-poke'}, body='**Verdict: PASS**')
        self.assertFalse(evaluate(HEAD, [block, passed])[0])

    def test_author_cannot_self_review_in_comment(self):
        self.assertFalse(evaluate(HEAD, [review()], author='reihl')[0])
        self.assertTrue(evaluate(HEAD, [review()], author='reihl-poke')[0])

    def test_fenced_verdict_is_not_review(self):
        self.assertFalse(evaluate(HEAD, [review(body='Example:\n```\nVerdict: PASS\n```')])[0])
        self.assertFalse(evaluate(HEAD, [review(body='Example:\n~~~\nVerdict: PASS\n~~~')])[0])

    def test_verdictless_note_cannot_mask_own_block(self):
        for state in ['COMMENTED', 'CHANGES_REQUESTED']:
            rows = [review(state=state, body='Verdict: CHANGES REQUESTED'),
                    review(id=2, user={'login': 'reihl-poke'}),
                    review(id=3, body='A follow-up note with no decision')]
            self.assertFalse(evaluate(HEAD, rows)[0])
            rows.append(review(id=4))
            self.assertTrue(evaluate(HEAD, rows)[0])

    def test_block_markdown_variants_fail_closed(self):
        for body in ['- **Verdict:** CHANGES REQUESTED', '**Verdict**: CHANGES REQUESTED',
                     'Verdict - CHANGES REQUESTED', 'Verdict: UNKNOWN', 'Verdict: FAIL',
                     'Summary\n- Findings\n    - **Verdict:** CHANGES REQUESTED',
                     '\t**Verdict:** CHANGES REQUESTED', '> Verdict: BLOCK']:
            self.assertFalse(evaluate(HEAD, [review(body=body),
                review(id=2, user={'login': 'reihl-poke'})])[0])
        self.assertTrue(evaluate(HEAD, [review(body='**Verdict:** PASS')])[0])

    def test_non_prose_verdicts_never_pass(self):
        for body in ['```\nVerdict: PASS', '    Verdict: PASS', '<!--\nVerdict: PASS\n-->',
                     '~~~python\nVerdict: PASS\n~~~~', '```\nx\n```python\nVerdict: PASS']:
            self.assertFalse(evaluate(HEAD, [review(body=body)])[0])

    def test_status_response_uses_real_github_contract_without_sha_field(self):
        client = gate.Client('owner/repo', 'synthetic-token')
        result = {'url': client.base + '/statuses/' + HEAD,
                  'context': gate.CONTEXT, 'state': 'pending', 'id': 123}
        client.api = lambda path, data: result
        client.status(HEAD, 'pending', 'synthetic')
        for field, wrong in [('url', client.base + '/statuses/' + 'b' * 40),
                             ('context', 'unrelated'), ('state', 'success')]:
            with self.subTest(field=field):
                original = result[field]
                result[field] = wrong
                with self.assertRaises(RuntimeError):
                    client.status(HEAD, 'pending', 'synthetic')
                result[field] = original

    def test_writer_always_uses_current_head_not_event_sha(self):
        client = Fake()
        gate.update(client, 123)
        self.assertEqual(client.statuses, [(HEAD, 'pending'), (HEAD, 'success')])

    def test_push_during_evaluation_cannot_green_old_or_new_head(self):
        client = Fake(move=True)
        gate.update(client, 123)
        self.assertNotIn((HEAD, 'success'), client.statuses)
        self.assertTrue(all(h == HEAD for h, _ in client.statuses))

    def test_dismissal_during_read_revokes_success(self):
        client = Fake(dismiss=True)
        gate.update(client, 123)
        self.assertEqual(client.statuses[-1], (HEAD, 'failure'))

    def test_canonical_source_renderer_detects_any_allowlist_drift(self):
        import importlib.util
        root = Path(__file__).resolve().parents[1]
        spec = importlib.util.spec_from_file_location("renderer", root / "scripts/ci/render_review_gate.py")
        renderer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(renderer)
        workflow = (root / ".github/workflows/review-gate.yml").read_text()
        source = (root / "scripts/ci/review_gate.py").read_text()
        self.assertEqual(workflow, renderer.render(workflow, source))
        changed = source.replace("'reihl-pally'", "'synthetic-untrusted'")
        self.assertNotEqual(workflow, renderer.render(workflow, changed))
        with self.assertRaises(ValueError): renderer.render(workflow, source + "\nPYCODE\n")

    def test_workflow_has_no_pr_checkout_or_pr_script_import(self):
        root = Path(__file__).resolve().parents[1]
        workflow = (root / '.github/workflows/review-gate.yml').read_text()
        self.assertNotIn('pull_request.head', workflow)
        self.assertNotIn('actions/checkout', workflow)
        embedded = workflow.split("python3 - <<'PYCODE'\n", 1)[1].rsplit('          PYCODE', 1)[0]
        source = '\n'.join(line[10:] for line in embedded.splitlines()) + '\n'
        self.assertEqual(source, (root / 'scripts/ci/review_gate.py').read_text())
        self.assertNotIn('pull_request:', workflow)
        notifier = (root / '.github/workflows/review-notification.yml').read_text()
        self.assertIn('permissions: {}', notifier)
        self.assertNotIn('uses:', notifier)


class IssueLinkedReviewTest(unittest.TestCase):
    def setUp(self):
        import json
        self.json = json
        self.r = review(state='CHANGES_REQUESTED', body='One nonmaterial test gap')
        self.inline = [dict(id=99, pull_request_review_id=1, body='Add test', path='synthetic.py', line=1)]
        self.fix = 'Add a deterministic synthetic regression for the documented edge case.'
        self.repo = 'reihlinstinct/parking-reporter-app'
        self.issues = {42: dict(number=42, state='open', body=self.fix,
            repository_url='https://api.github.com/repos/' + self.repo)}
        self.record = dict(head=HEAD, review_id=1, evidence_sha256=gate.evidence_hash(self.r, self.inline),
            complete_inventory=True, all_nonmaterial=True, findings=[dict(id='body-1', source='body',
                summary='Test coverage note', material=False, issue=42, proposed_fix=self.fix),
                dict(id='inline-1', source='99', summary='Inline test coverage note', material=False,
                     issue=42, proposed_fix=self.fix)])

    def result(self, login='reihlinstinct', reviews=None):
        comment = dict(id=200, user=dict(login=login, type='User'),
            body=gate.DISPOSITION_PREFIX + self.json.dumps(self.record))
        return gate.evaluate(HEAD, reviews or [self.r], 'reihlinstinct', self.inline,
            [comment], self.issues, self.repo)[0]

    def test_changes_requested_and_commented_accept_only_verified_mapping(self):
        self.assertTrue(self.result())
        self.r['state'] = 'COMMENTED'
        self.record['evidence_sha256'] = gate.evidence_hash(self.r, self.inline)
        self.assertTrue(self.result())

    def test_material_incomplete_or_stale_records_block(self):
        for field, value in [('all_nonmaterial', False), ('complete_inventory', False),
                             ('head', 'b' * 40), ('review_id', 2), ('evidence_sha256', 'stale')]:
            with self.subTest(field=field):
                old = self.record[field]; self.record[field] = value
                self.assertFalse(self.result()); self.record[field] = old
        self.record['findings'][0]['material'] = True
        self.assertFalse(self.result())

    def test_issue_without_review_or_untrusted_attestation_never_passes(self):
        self.assertFalse(self.result(login='attacker'))
        self.assertFalse(gate.evaluate(HEAD, [], 'reihlinstinct', [], [], self.issues, self.repo)[0])
        self.assertFalse(self.result(reviews=[review(user={'login': 'reihlinstinct'})]))
        self.assertFalse(self.result(reviews=[review(user={'login': 'attacker'})]))

    def test_every_inline_source_and_unique_finding_required(self):
        self.record['findings'].pop()
        self.assertFalse(self.result())
        self.record['findings'].append(copy.deepcopy(self.record['findings'][0]))
        self.assertFalse(self.result())

    def test_review_edit_or_new_inline_comment_invalidates_hash(self):
        self.r['body'] += ' New material concern'
        self.assertFalse(self.result())
        self.record['evidence_sha256'] = gate.evidence_hash(self.r, self.inline)
        self.inline.append(dict(id=100, pull_request_review_id=1, body='new concern'))
        self.assertFalse(self.result())

    def test_foreign_closed_pull_request_or_missing_fix_issue_rejected(self):
        for field, value in [('repository_url', 'https://api.github.com/repos/elsewhere/repo'),
                             ('state', 'closed'), ('pull_request', {}), ('body', 'No proposed correction'),
                             ('number', 43)]:
            with self.subTest(field=field):
                old = copy.deepcopy(self.issues[42]); self.issues[42][field] = value
                self.assertFalse(self.result()); self.issues[42] = old

    def test_another_unmapped_blocking_review_prevents_pass(self):
        rows = [self.r, review(id=2, user={'login': 'reihl-poke'}, state='CHANGES_REQUESTED')]
        self.assertFalse(self.result(reviews=rows))

    def test_plain_pass_cannot_turn_changes_requested_into_pass(self):
        self.r['body'] = 'Verdict: PASS'
        self.assertFalse(self.result())

    def test_no_arbitrary_url_empty_fix_or_invalid_issue_number(self):
        for field, value in [('issue', 'https://example.com/42'), ('issue', True),
                             ('proposed_fix', ''), ('summary', ''), ('source', 'made-up')]:
            with self.subTest(field=field):
                old = self.record['findings'][0][field]; self.record['findings'][0][field] = value
                self.assertFalse(self.result()); self.record['findings'][0][field] = old


class DispositionLiveSnapshotTest(IssueLinkedReviewTest):
    def test_live_mapping_reads_actual_issue_and_revokes_changed_fix(self):
        outer = self
        class Client:
            def __init__(self, mutate=False):
                self.statuses = []; self.issue_reads = 0; self.mutate = mutate
            def status(self, head, state, reason): self.statuses.append((head, state))
            def api(self, path):
                if path == '/issues/42':
                    self.issue_reads += 1
                    issue = copy.deepcopy(outer.issues[42])
                    if self.mutate and self.issue_reads > 1: issue['body'] = 'Changed fix'
                    return issue
                return dict(state='open', user={'login': 'reihlinstinct'}, base={'ref': 'main'}, head={'sha': HEAD})
            def pages(self, path):
                if path.endswith('/reviews'): return [outer.r]
                if path == '/pulls/123/comments': return outer.inline
                return [dict(id=200, user=dict(login='reihlinstinct', type='User'),
                    body=gate.DISPOSITION_PREFIX + outer.json.dumps(outer.record))]
        from unittest.mock import patch
        with patch.dict('os.environ', GITHUB_REPOSITORY=self.repo):
            stable = Client(); gate.update(stable, 123)
            self.assertEqual(stable.issue_reads, 2)
            self.assertEqual(stable.statuses[-1], (HEAD, 'success'))
            changed = Client(mutate=True); gate.update(changed, 123)
            self.assertEqual(changed.statuses[-1], (HEAD, 'failure'))


class Fake:
    def __init__(self, move=False, dismiss=False):
        self.move, self.dismiss = move, dismiss
        self.reads = 0
        self.review_reads = 0
        self.statuses = []

    def api(self, path):
        self.reads += 1
        return {'state': 'open', 'user': {'login': 'reihlinstinct'}, 'base': {'ref': 'main'}, 'head': {'sha': 'b' * 40 if self.move and self.reads > 1 else HEAD}}

    def pages(self, path):
        self.review_reads += 1
        return [review(state='DISMISSED' if self.dismiss and self.review_reads > 1 else 'COMMENTED')]

    def status(self, head, state, description):
        self.statuses.append((head, state))


class ApprovedStateFixture:
    def test_plain_pass_cannot_turn_changes_requested_into_pass(self):
        self.r['state'] = 'CHANGES_REQUESTED'
        super().test_plain_pass_cannot_turn_changes_requested_into_pass()


class ApprovedIssueLinkedReviewTest(ApprovedStateFixture, IssueLinkedReviewTest):
    """Formal approval does not waive a complete, current finding disposition."""
    def setUp(self):
        super().setUp()
        self.r['state'] = 'APPROVED'
        self.r['body'] = 'Verdict: APPROVE. Nonmaterial findings need issue follow-up.'
        self.record['evidence_sha256'] = gate.evidence_hash(self.r, self.inline)

    def test_approved_without_mapping_is_not_automatic_pass(self):
        for body in ['Verdict: APPROVE', 'Approved with notes', '',
                     'Verdict: APPROVE if the security finding is fixed', 'Verdict: FAIL']:
            with self.subTest(body=body):
                self.assertFalse(evaluate(HEAD, [review(state='APPROVED', body=body)])[0])

    def test_approved_trust_identity_and_complete_inventory_still_required(self):
        self.assertTrue(self.result())
        for user in [dict(login='attacker', type='User'),
                     dict(login='reihl', type='Bot'),
                     dict(login='reihlinstinct', type='User')]:
            with self.subTest(user=user):
                self.r['user'] = user
                self.assertFalse(self.result())

    def test_approved_body_and_inline_changes_require_new_evidence(self):
        self.assertTrue(self.result())
        self.r['state'] = 'COMMENTED'
        self.assertFalse(self.result())


class ApprovedDispositionLiveSnapshotTest(ApprovedStateFixture, DispositionLiveSnapshotTest):
    def setUp(self):
        super().setUp()
        self.r['state'] = 'APPROVED'
        self.r['body'] = 'Verdict: APPROVE. Follow up on nonmaterial findings.'
        self.record['evidence_sha256'] = gate.evidence_hash(self.r, self.inline)


class ConditionalPassKnownLimitationTest(unittest.TestCase):
    @unittest.expectedFailure
    def test_conditional_pass_requires_followup_896(self):
        # Existing PASS-prefix grammar, not introduced by APPROVED disposition support.
        # Keep the desired rejection visible until the separately reviewed grammar fix.
        self.assertFalse(evaluate(HEAD, [review(state='APPROVED',
            body='Verdict: PASS if the synthetic security finding is fixed')])[0])
