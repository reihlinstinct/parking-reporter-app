import copy
import importlib.util
import io
import json
from pathlib import Path
import unittest
import urllib.error
from unittest.mock import patch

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


def gql_review(inline=(), **changes):
    r = {'databaseId': 1, 'body': '**Verdict: PASS** (minors only).', 'state': 'COMMENTED',
         'author': {'login': 'reihl', '__typename': 'User'}, 'commit': {'oid': HEAD},
         'comments': {'pageInfo': {'hasNextPage': False}, 'nodes': list(inline)}}
    r.update(changes)
    return r


def gql_inline(**changes):
    c = {'databaseId': 99, 'body': 'Add test', 'path': 'synthetic.py', 'line': 1,
         'originalLine': 1, 'commit': {'oid': HEAD}}
    c.update(changes)
    return c


def gql_comment(**changes):
    c = {'databaseId': 200, 'body': '', 'author': {'login': 'reihlinstinct', '__typename': 'User'}}
    c.update(changes)
    return c


def gql_node(reviews=(), comments=(), contexts=(), head=HEAD):
    return {'number': 123, 'headRefOid': head,
            'author': {'login': 'reihlinstinct', '__typename': 'User'},
            'headRef': {'target': {'status': {'contexts': list(contexts)}}},
            'reviews': {'pageInfo': {'hasPreviousPage': False}, 'nodes': list(reviews)},
            'comments': {'pageInfo': {'hasPreviousPage': False}, 'nodes': list(comments)}}


def green_contexts(reason='A qualifying review exists (any head, any verdict)'):
    return [{'context': c, 'state': 'SUCCESS', 'description': reason,
             'createdAt': '2026-01-01T00:00:00Z'}
            for c in ('Qualified review completed', 'Review findings disposition', gate.CONTEXT)]


class MockClient:
    """update() reads PR data only from the batched snapshots; lazy REST reads are
    limited to decision-record issues and compares, which tests must allow explicitly."""
    def __init__(self, issues=None):
        self.statuses = []
        self.issues = issues or {}

    def api(self, path, data=None):
        if path.startswith('/issues/'):
            number = int(path.split('/issues/')[1])
            if number not in self.issues:
                raise AssertionError('unexpected issue read ' + path)
            return copy.deepcopy(self.issues[number])
        raise AssertionError('unexpected REST read ' + path)

    def status(self, head, state, description, context=gate.CONTEXT):
        self.statuses.append((head, state))


def run_update(client, first, second=None):
    second = second if second is not None else copy.deepcopy(first)
    return gate.update(client, gate.shape_node(first), gate.shape_node(second))


class ReviewGateTest(unittest.TestCase):
    def test_relaxed_native_review_requires_valid_revision_and_identity(self):
        legitimate = review(commit_id='b' * 40, body='Substantive source findings, not an approval.')
        self.assertTrue(gate.any_review_evaluate([legitimate], 'reihlinstinct')[0])
        for revision in (None, '', 'deadbeef', 'x' * 40, 42):
            with self.subTest(revision=revision):
                self.assertFalse(gate.any_review_evaluate(
                    [dict(legitimate, commit_id=revision)], 'reihlinstinct')[0])
        for identity in (None, 0, True, '12'):
            with self.subTest(identity=identity):
                self.assertFalse(gate.any_review_evaluate(
                    [dict(legitimate, id=identity)], 'reihlinstinct')[0])

    def test_relaxed_native_review_cannot_count_after_later_dismissal(self):
        original = review(commit_id='b' * 40)
        dismissed = review(id=2, state='DISMISSED', commit_id=HEAD)
        for rows in ([original, dismissed], [dismissed, original]):
            self.assertFalse(gate.any_review_evaluate(rows, 'reihlinstinct')[0])
        self.assertFalse(gate.any_review_evaluate(
            [original, dict(dismissed, id=None)], 'reihlinstinct')[0])
        fresh = review(id=3)
        self.assertTrue(gate.any_review_evaluate([original, dismissed, fresh], 'reihlinstinct')[0])
        unrelated = review(id=4, user={'login': 'reihl-tab', 'type': 'User'})
        self.assertTrue(gate.any_review_evaluate([original, dismissed, unrelated], 'reihlinstinct')[0])

    def test_tab_exact_head_pass_keeps_all_rejections(self):
        tab = review(user={'login': 'reihl-tab', 'type': 'User'})
        self.assertTrue(evaluate(HEAD, [tab])[0])
        self.assertFalse(evaluate('b' * 40, [tab])[0])
        self.assertFalse(evaluate(HEAD, [tab], author='reihl-tab')[0])
        self.assertFalse(evaluate(HEAD, [review(user={'login': 'reihl-tab', 'type': 'Bot'})])[0])
        self.assertFalse(evaluate(HEAD, [tab, review(id=2, user={'login': 'reihl-tab'}, state='DISMISSED')])[0])
        self.assertFalse(evaluate(HEAD, [tab, review(id=2, user={'login': 'reihl-poke'}, state='CHANGES_REQUESTED')])[0])
        workflow = (Path(__file__).resolve().parents[1] / '.github/workflows/review-gate.yml').read_text()
        for login in ('reihl', 'reihl-poke', 'reihl-folk', 'reihl-tab', 'reihl-pally',
                      'ayala-instinct', 'solbergay-dotcom', '0lorenzovonmatterhorn0-ctrl'):
            with self.subTest(login=login):
                self.assertIn(login, gate.REVIEWERS)
                self.assertIn(login, workflow)

    def test_base44_exact_head_pass_and_identity_boundaries(self):
        base44 = review(user={'login': 'solbergay-dotcom', 'type': 'User'})
        self.assertTrue(evaluate(HEAD, [base44])[0])
        self.assertFalse(evaluate('b' * 40, [base44])[0])
        self.assertFalse(evaluate(HEAD, [base44], author='solbergay-dotcom')[0])
        self.assertFalse(evaluate(HEAD, [review(user={'login': 'solbergay-dotcom', 'type': 'Bot'})])[0])
        for login in ('solbergay', 'solbergay-dotcom[bot]', 'Solbergay-Dotcom'):
            with self.subTest(login=login):
                self.assertFalse(evaluate(HEAD, [review(user={'login': login, 'type': 'User'})])[0])

    def test_muse_exact_head_pass_and_identity_boundaries(self):
        muse = review(user={'login': '0lorenzovonmatterhorn0-ctrl', 'type': 'User'})
        self.assertTrue(evaluate(HEAD, [muse])[0])
        self.assertFalse(evaluate('b' * 40, [muse])[0])
        self.assertFalse(evaluate(HEAD, [muse], author='0lorenzovonmatterhorn0-ctrl')[0])
        self.assertFalse(evaluate(HEAD, [review(user={'login': '0lorenzovonmatterhorn0-ctrl',
                                                      'type': 'Bot'})])[0])
        for login in ('0lorenzovonmatterhorn0', '0lorenzovonmatterhorn0-ctrl[bot]',
                      '0Lorenzovonmatterhorn0-Ctrl'):
            with self.subTest(login=login):
                self.assertFalse(evaluate(HEAD, [review(user={'login': login, 'type': 'User'})])[0])

    def test_n9_exact_head_pass_and_identity_boundaries(self):
        n9 = review(user={'login': 'ayala-instinct', 'type': 'User'})
        self.assertTrue(evaluate(HEAD, [n9])[0])
        self.assertFalse(evaluate('b' * 40, [n9])[0])
        self.assertFalse(evaluate(HEAD, [n9], author='ayala-instinct')[0])
        self.assertFalse(evaluate(HEAD, [review(user={'login': 'ayala-instinct', 'type': 'Bot'})])[0])
        for login in ('ayala', 'ayala-instinct[bot]', 'Ayala-Instinct'):
            with self.subTest(login=login):
                self.assertFalse(evaluate(HEAD, [review(user={'login': login, 'type': 'User'})])[0])

    def test_n9_latest_block_and_dismissal_cannot_be_masked(self):
        n9 = review(user={'login': 'ayala-instinct', 'type': 'User'})
        for state, body in [('DISMISSED', 'Verdict: PASS'),
                            ('CHANGES_REQUESTED', 'Fix material finding'),
                            ('COMMENTED', 'Verdict: FINDINGS')]:
            with self.subTest(state=state):
                later = review(id=2, user=n9['user'], state=state, body=body)
                self.assertFalse(evaluate(HEAD, [n9, later])[0])
        block = review(id=2, user=n9['user'], state='CHANGES_REQUESTED')
        self.assertFalse(evaluate(HEAD, [block, review(id=3)])[0])
        other_block = review(id=2, state='CHANGES_REQUESTED')
        self.assertFalse(evaluate(HEAD, [n9, other_block])[0])

    def test_n9_source_only_or_quoted_pass_does_not_approve(self):
        for body in ('Source reading only, not approval; no material blocker found.',
                     '> Verdict: PASS', 'Instinct task agent (not independent)\nVerdict: PASS'):
            with self.subTest(body=body):
                self.assertFalse(evaluate(HEAD, [review(user={'login': 'ayala-instinct', 'type': 'User'}, body=body)])[0])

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

    def test_independent_source_review_can_rely_on_ci(self):
        for wording in (
            'CI reports green. I did not independently rerun them.',
            'I did not independently rerun the tests: CI passed.',
            "I didn't independently re-run the checks; I reviewed the source.",
            'We did not independently execute the test suite.',
            'CI cannot independently confirm a private event.',
        ):
            with self.subTest(wording=wording):
                r = review(body='Verdict: PASS\n' + wording, state='APPROVED',
                           user={'login': 'reihl-pally', 'type': 'User'})
                self.assertTrue(gate.any_review_evaluate([r], 'reihlinstinct')[0])
                self.assertTrue(gate.eligible(r, 'reihlinstinct'))
                self.assertTrue(evaluate(HEAD, [r])[0])

    def test_independent_source_review_can_note_a_rendering_limit(self):
        body = (
            'Reviewed the complete synthetic vector diff. '
            'No vector renderer or resource compiler was run in this pass, '
            'so it is not independently reproduced here.'
        )
        checked = review(body=body, user={'login': 'reihl-pally', 'type': 'User'})
        self.assertTrue(gate.eligible(checked, 'reihlinstinct'))
        self.assertEqual(gate.any_review_evaluate([checked], 'reihlinstinct')[:2], (True, True))
        for disclaimer in (
            'I am not independent of the change author.',
            'I did not independently review the source.',
            'This is a non-independent review.',
        ):
            for combined in (body + ' ' + disclaimer, disclaimer + ' ' + body):
                with self.subTest(disclaimer=disclaimer, combined=combined):
                    disclaimed = dict(checked, body=combined)
                    self.assertEqual(
                        gate.any_review_evaluate([disclaimed], 'reihlinstinct')[:2],
                        (False, False),
                    )
        for unacceptable in (
            dict(checked, state='DISMISSED'),
            dict(checked, user={'login': 'reihl-pally', 'type': 'Bot'}),
            dict(checked, user={'login': 'reihlinstinct', 'type': 'User'}),
        ):
            self.assertFalse(gate.eligible(unacceptable, 'reihlinstinct'))

    def test_a_review_of_the_rule_can_quote_it_without_disclaiming(self):
        inline = ('Verdict: PASS\nReviewed the rule itself: '
                  '`NON_INDEPENDENT = re.compile(r"not independen(?:t|tly|ce)|non[- ]independent")` '
                  'is the pattern the gate runs over the body.')
        fenced = ('Verdict: PASS\n```python\nNON_INDEPENDENT = "not independently"\n```\n'
                  'That is the literal the rule looks for.')
        for body in (inline, fenced):
            with self.subTest(body=body[:40]):
                r = review(body=body, state='APPROVED',
                           user={'login': 'reihl-pally', 'type': 'User'})
                self.assertTrue(gate.eligible(r, 'reihlinstinct'))
                self.assertTrue(gate.any_review_evaluate([r], 'reihlinstinct')[0])
        # Prose still disclaims, with or without code around it, and a blockquote stays scanned.
        for body in ('Verdict: PASS\n`x` This review is not independent.',
                     'Verdict: PASS\n> This is a non-independent review.'):
            with self.subTest(body=body):
                r = review(body=body, state='APPROVED')
                self.assertFalse(gate.eligible(r, 'reihlinstinct'))

    def test_actual_disclaimers_still_block_with_or_without_test_limit(self):
        for wording in (
            'This review is not independent.',
            'I am not independent because I helped author this change.',
            'I did not independently review the source.',
            'The review was not independently authored.',
            'This is a non-independent source review.',
            'Instinct task agent. I did not independently rerun the tests.',
            'I did not independently rerun them. I am not independent of the author.',
            'I did not independently rerun the tests: this review is not independent.',
        ):
            with self.subTest(wording=wording):
                r = review(body='Verdict: PASS\n' + wording, state='APPROVED')
                self.assertFalse(gate.any_review_evaluate([r], 'reihlinstinct')[0])
                self.assertFalse(gate.eligible(r, 'reihlinstinct'))
                self.assertFalse(evaluate(HEAD, [r])[0])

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
        client = MockClient()
        run_update(client, gql_node(reviews=[gql_review()]))
        self.assertEqual(client.statuses, [(HEAD, 'success')] * 3)
        # Relaxed gate: any qualifying review passes, with or without a coordinator decision.

    def test_rate_limit_retry_honors_retry_after_and_succeeds(self):
        class Resp:
            def __init__(self, payload): self.payload = payload
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return self.payload
        body = json.dumps({'message': 'API rate limit exceeded for installation'}).encode()
        calls, sleeps = [], []
        def fake_urlopen(req, timeout=0):
            calls.append(req.full_url)
            if len(calls) == 1:
                raise urllib.error.HTTPError(req.full_url, 403, 'Forbidden', {'Retry-After': '7'}, io.BytesIO(body))
            return Resp(json.dumps({'ok': True}).encode())
        client = gate.Client('owner/repo', 'synthetic-token')
        with patch.object(gate.urllib.request, 'urlopen', fake_urlopen), patch.object(gate.time, 'sleep', sleeps.append):
            result = client.api('/pulls')
        self.assertEqual({'ok': True}, result)
        self.assertEqual([7], sleeps)
        self.assertEqual(2, len(calls))

    def test_graphql_rate_limited_errors_retry_then_fail_closed(self):
        class Resp:
            def __init__(self, payload): self.payload = payload
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return self.payload
        attempts, sleeps = [], []
        def fake_urlopen(req, timeout=0):
            attempts.append(1)
            if len(attempts) == 1:
                return Resp(json.dumps({'errors': [{'type': 'RATE_LIMITED'}]}).encode())
            return Resp(json.dumps({'data': {'ok': 1}}).encode())
        client = gate.Client('owner/repo', 'synthetic-token')
        with patch.object(gate.urllib.request, 'urlopen', fake_urlopen), patch.object(gate.time, 'sleep', sleeps.append):
            self.assertEqual({'ok': 1}, client.graphql('query {}', {}))
        self.assertEqual([gate.Client.RETRY_DELAYS[0]], sleeps)
        self.assertEqual(2, len(attempts))

    def test_non_rate_limit_403_never_sleeps_or_retries(self):
        calls, sleeps = [], []
        def fake_urlopen(req, timeout=0):
            calls.append(1)
            raise urllib.error.HTTPError(req.full_url, 403, 'Forbidden', {}, io.BytesIO(b'Resource not accessible'))
        client = gate.Client('owner/repo', 'synthetic-token')
        with patch.object(gate.urllib.request, 'urlopen', fake_urlopen), patch.object(gate.time, 'sleep', sleeps.append):
            with self.assertRaises(urllib.error.HTTPError):
                client.api('/pulls')
        self.assertEqual(1, len(calls))
        self.assertEqual([], sleeps)

    def test_sweep_refuses_silently_truncated_review_or_comment_evidence(self):
        class SweepClient:
            owner, name = 'o', 'n'
            def __init__(self, node):
                self.node = node
            def graphql(self, query, variables):
                return {'repository': {'pullRequests': {
                    'pageInfo': {'hasNextPage': False, 'endCursor': None}, 'nodes': [self.node]}}}
        for label, mutate in (
                ('reviews', lambda n: n['reviews']['pageInfo'].update(hasPreviousPage=True)),
                ('comments', lambda n: n['comments']['pageInfo'].update(hasPreviousPage=True)),
                ('inline', lambda n: n['reviews']['nodes'][0]['comments']['pageInfo'].update(hasNextPage=True))):
            with self.subTest(connection=label):
                node = gql_node(reviews=[gql_review(inline=[gql_inline()])])
                node['reviews']['nodes'][0]['comments']['pageInfo'] = {'hasNextPage': False}
                mutate(node)
                with self.assertRaisesRegex(RuntimeError, 'bounded GraphQL read budget'):
                    gate.sweep(SweepClient(node))

    def test_pending_pre_write_when_a_green_head_turns_red(self):
        client = MockClient()
        run_update(client, gql_node(contexts=green_contexts()))  # no reviews: verdict fails
        self.assertEqual(client.statuses, [(HEAD, 'pending')] * 3 + [(HEAD, 'failure')] * 3)

    def test_no_status_writes_when_published_verdict_matches(self):
        client = MockClient()
        run_update(client, gql_node(reviews=[gql_review()], contexts=green_contexts()))
        self.assertEqual(client.statuses, [])

    def test_push_during_evaluation_cannot_green_old_or_new_head(self):
        client = MockClient()
        first = gql_node(reviews=[gql_review()])
        second = gql_node(reviews=[gql_review()], head='b' * 40)
        run_update(client, first, second)
        self.assertTrue(client.statuses)
        self.assertNotIn((HEAD, 'success'), client.statuses)
        self.assertTrue(all(h == HEAD for h, _ in client.statuses))

    def test_dismissal_during_read_revokes_success(self):
        client = MockClient()
        first = gql_node(reviews=[gql_review()])
        second = gql_node(reviews=[gql_review(state='DISMISSED')])
        run_update(client, first, second)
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

    def test_n9_nonmaterial_review_requires_complete_issue_disposition(self):
        self.r['user'] = {'login': 'ayala-instinct', 'type': 'User'}
        self.assertTrue(self.result())
        self.record['findings'].pop()
        self.assertFalse(self.result())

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


class DispositionRevocationRegression(IssueLinkedReviewTest):
    def test_malformed_or_nonobject_trusted_record_revokes_earlier(self):
        good = dict(id=200, user=dict(login='reihlinstinct', type='User'),
            body=gate.DISPOSITION_PREFIX + self.json.dumps(self.record))
        for malformed in ['{bad', 'null', '[]', '"text"', '42']:
            bad = dict(id=201, user=good['user'], body=gate.DISPOSITION_PREFIX + malformed)
            self.assertFalse(gate.issue_linked(self.r, HEAD, self.inline, [good, bad], self.issues, self.repo))
            repaired = dict(good, id=202)
            self.assertTrue(gate.issue_linked(self.r, HEAD, self.inline, [good, bad, repaired], self.issues, self.repo))
            bad['user'] = dict(login='attacker', type='User')
            self.assertTrue(gate.issue_linked(self.r, HEAD, self.inline, [good, bad], self.issues, self.repo))

    def test_findings_inventory_101_refuses_and_100_accepts(self):
        first = self.record['findings'][0]
        self.record['findings'] = [dict(first, id='f' + str(n)) for n in range(99)] + [self.record['findings'][1]]
        self.assertTrue(self.result())
        self.record['findings'].append(dict(first, id='f100'))
        self.assertFalse(self.result())

    def test_live_snapshot_101_distinct_issues_refuses_before_issue_reads(self):
        record = dict(head=HEAD, reviews=[dict(review_id=1, findings=[dict(issue=n) for n in range(1, 102)])])
        attests = [gql_comment(body=gate.DECISION_PREFIX + self.json.dumps(record))]
        node = gql_node(reviews=[gql_review(state='CHANGES_REQUESTED', body='One nonmaterial test gap',
                                            inline=[gql_inline()])], comments=attests)
        client = MockClient()
        with self.assertRaisesRegex(RuntimeError, 'bounded read budget'):
            run_update(client, node)
        self.assertEqual(client.statuses[-1], (HEAD, 'failure'))


class DispositionLiveSnapshotTest(IssueLinkedReviewTest):
    def test_relaxed_gate_passes_without_any_decision_evidence_reads(self):
        client = MockClient()  # any lazy /issues/ or /compare/ REST read raises
        node = gql_node(reviews=[gql_review(state='CHANGES_REQUESTED', body='One nonmaterial test gap',
                                            inline=[gql_inline()])])
        run_update(client, node)
        self.assertEqual(client.statuses[-1], (HEAD, 'success'))
        # Relaxed gate: dispositions are no longer required, so no lazy REST reads happen.

