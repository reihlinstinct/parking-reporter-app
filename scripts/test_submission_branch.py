"""Synthetic source-boundary tests. No accounts, secrets, or municipal calls."""
import copy
import io
from contextlib import redirect_stdout
from datetime import datetime, timezone, timedelta
import unittest
from unittest.mock import patch
import submission_branch as s


class SourceTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 18, 15, tzinfo=timezone.utc)
        self.env = dict(GITHUB_REPOSITORY=s.REPOSITORY, GITHUB_REPOSITORY_ID=s.REPOSITORY_ID,
            GITHUB_EVENT_NAME='workflow_dispatch', GITHUB_RUN_ATTEMPT='1', GITHUB_ACTOR_ID=s.OWNER_ID,
            GITHUB_TRIGGERING_ACTOR='reihlinstinct', GITHUB_SHA='a'*40,
            GITHUB_REF='refs/heads/submission/'+'b'*24, SUBMISSION_CONFIRM='FILE_ONE_APPROVED_CASE',
            TRIAL_OTHER_WRITERS_FENCED='CONFIRMED', APPROVED_ORIGINAL_SHA256='b'*64,
            SUBMISSION_EXPIRES_AT=(self.now+timedelta(hours=1)).isoformat(), BATCH_PRIVATE_REF='c'*40,
            BATCH_PRIVATE_PATH='batches/synthetic-input/input.zip.enc', BATCH_APPROVED_OUTER_SHA256='d'*64,
            APPROVED_TRIAL_JSON_SHA256='e'*64, APPROVED_OUTGOING_SHA256='f'*64)
        self.checks = [dict(name=n,status='completed',conclusion='success') for n in s.REQUIRED_CHECKS]

    def guard(self, env=None, branch=None, main=None, checks=None, total=None, comparison=None, review=None, tag=None, paths=None,
              wait=0, sleep=None):
        rows = self.checks if checks is None else checks
        def read(path, env):
            if paths is not None: paths.append(path)
            if path.startswith('/git/tags/'):
                return tag if tag is not None else dict(sha='9'*40,tag=s.KNOWN_GOOD_TAG,object=dict(type='commit',sha='a'*40))
            if path == '/git/ref/heads/main': return {'object':{'sha':main or 'a'*40}}
            if path.startswith('/compare/'):
                return comparison if comparison is not None else dict(behind_by=0,status='ahead',merge_base_commit={'sha':main or 'a'*40})
            if path.endswith('/status?per_page=100'):
                return review if review is not None else dict(total_count=1,statuses=[dict(context='Independent review gate',state='success')])
            if path.startswith('/git/ref/heads/submission/'): return {'object':{'sha':branch or 'a'*40}}
            return dict(total_count=len(rows) if total is None else total, check_runs=rows)
        with patch.object(s,'pin_inputs',wraps=lambda e:s._real_pin(e,self.now)):
            return s.source_guard(env or self.env,read,wait=wait,sleep=sleep)

    def test_exact_main_owner_new_dispatch_and_green_checks_pass(self):
        self.assertEqual(self.guard()['originalSha256'],'b'*64)

    def test_cable_confirmation_and_exact_bridge_mapping(self):
        env=dict(self.env,SUBMISSION_CONFIRM='FILE_ONE_APPROVED_CABLE_HAZARD')
        self.assertEqual(self.guard(env)['originalSha256'],'b'*64)
        self.assertEqual(s.bridge_mode(env['SUBMISSION_CONFIRM']),'CABLE_HAZARD_ONCE')
        self.assertEqual(s.bridge_mode('FILE_ONE_APPROVED_CASE'),'TWO_CAR_ONCE')
        for wrong in ('FILE_ONE_APPROVED_CABLE_HAZARD ', 'CABLE_HAZARD_ONCE', 'file_one_approved_cable_hazard'):
            with self.assertRaises(ValueError):self.guard(dict(env,SUBMISSION_CONFIRM=wrong))
            with self.assertRaises(ValueError):s.bridge_mode(wrong)

    def test_general_confirmation_keeps_source_and_identity_guards(self):
        env=dict(self.env,SUBMISSION_CONFIRM='FILE_ONE_APPROVED_REPORT')
        self.assertEqual(self.guard(env)['originalSha256'],'b'*64)
        self.assertEqual(s.bridge_mode(env['SUBMISSION_CONFIRM']),'APPROVED_REPORT_ONCE')
        for change in [dict(GITHUB_ACTOR_ID='other'),dict(GITHUB_RUN_ATTEMPT='2'),
                       dict(TRIAL_OTHER_WRITERS_FENCED='NO'),dict(APPROVED_ORIGINAL_SHA256='a'*64)]:
            with self.assertRaises(ValueError):self.guard(dict(env,**change))
        with self.assertRaises(ValueError):self.guard(env,checks=self.checks[:-1])

    def test_bicycle_confirmation_keeps_all_source_boundaries(self):
        env=dict(self.env,SUBMISSION_CONFIRM='FILE_ONE_APPROVED_ABANDONED_BICYCLE')
        self.assertEqual(self.guard(env)['originalSha256'],'b'*64)
        self.assertEqual(s.bridge_mode(env['SUBMISSION_CONFIRM']),'ABANDONED_BICYCLE_ONCE')
        for change in [dict(GITHUB_ACTOR_ID='other'),dict(GITHUB_RUN_ATTEMPT='2'),
                       dict(TRIAL_OTHER_WRITERS_FENCED='NO'),dict(APPROVED_ORIGINAL_SHA256='a'*64)]:
            with self.assertRaises(ValueError):self.guard(dict(env,**change))

    def test_wrong_actor_fork_pr_rerun_main_or_unbound_branch_refused(self):
        for change in [dict(GITHUB_ACTOR_ID='other'),dict(GITHUB_TRIGGERING_ACTOR='other'),
                       dict(GITHUB_REPOSITORY='other/fork'),dict(GITHUB_REPOSITORY_ID='other'),
                       dict(GITHUB_EVENT_NAME='pull_request_target'),dict(GITHUB_RUN_ATTEMPT='2'),
                       dict(GITHUB_REF='refs/heads/main'),dict(GITHUB_REF='refs/heads/submission/other'),
                       dict(SUBMISSION_CONFIRM='NO'),dict(TRIAL_OTHER_WRITERS_FENCED='NO')]:
            with self.assertRaises(ValueError):self.guard(dict(self.env,**change))

    def test_stale_diverged_or_moved_main_refused(self):
        for kw in [dict(main='d'*40),dict(branch='d'*40)]:
            with self.assertRaises(ValueError):self.guard(**kw)

    def test_explicit_green_source_does_not_wait_for_main(self):
        env=dict(self.env,SUBMISSION_SOURCE_SHA='a'*40)
        self.assertEqual('b'*64,self.guard(env,main='d'*40)['originalSha256'])
        for value in ('main','d'*40,'A'*40):
            with self.assertRaises(ValueError):self.guard(dict(env,SUBMISSION_SOURCE_SHA=value))
        with self.assertRaises(ValueError):self.guard(env,branch='d'*40)
        with self.assertRaises(ValueError):self.guard(env,checks=self.checks[:-1])
        with self.assertRaises(ValueError):
            self.guard(env,checks=self.checks+[dict(name='extra',status='completed',conclusion='failure')])

    def test_explicit_source_requires_current_main_ancestry_and_exact_review_gate(self):
        env=dict(self.env,SUBMISSION_SOURCE_SHA='a'*40)
        for comparison in [dict(behind_by=1,status='diverged',merge_base_commit={'sha':'d'*40}),
                           dict(behind_by=0,status='ahead',merge_base_commit={'sha':'d'*40}), {}]:
            with self.assertRaises(ValueError):self.guard(env,comparison=comparison)
        for review in [dict(total_count=0,statuses=[]),dict(total_count=101,statuses=[]),
                       dict(total_count=1,statuses=[dict(context='Independent review gate',state='pending')]),
                       dict(total_count=1,statuses=[dict(context='Independent review gate',state='failure')]),
                       dict(total_count=1,statuses=[dict(context='another check',state='success')])]:
            with self.assertRaises(ValueError):self.guard(env,review=review)

    def test_a_pending_review_gate_refuses_before_any_check_run_read(self):
        # The doc says the bounded wait covers unfinished check runs only and never a pending
        # explicit-source gate status. assertRaises(ValueError) cannot show that on its own:
        # SourcePending subclasses InvalidBatch, which subclasses ValueError, so a guard that
        # turned a pending gate into a wait-eligible SourcePending would pass. Assert the type,
        # and run it with a wait enabled to prove the guard refuses instead of sleeping.
        import source_diagnostics as d
        env = dict(self.env, SUBMISSION_SOURCE_SHA='a'*40)
        for state in ('pending', 'failure', ''):
            with self.subTest(state=state):
                paths, sleeps = [], []
                with self.assertRaises(ValueError) as raised:
                    self.guard(env, paths=paths, wait=90, sleep=sleeps.append,
                               review=dict(total_count=1, statuses=[dict(context='Independent review gate', state=state)]))
                self.assertNotIsInstance(raised.exception, d.SourcePending)
                self.assertEqual(sleeps, [], 'a refused gate must not be waited on')
                self.assertIn('/commits/' + 'a'*40 + '/status?per_page=100', paths)
                self.assertEqual([p for p in paths if '/check-runs' in p], [], paths)

    def test_the_wait_scope_sentence_in_the_docs_matches_the_guard(self):
        # #1159: the doc sentence and the guard must not drift apart again unnoticed.
        from pathlib import Path as _Path
        doc = _Path(__file__).resolve().parent.parent.joinpath('docs/SUBMISSION_BRANCH.md').read_text()
        self.assertIn('SOURCE_PENDING_WAIT_SECONDS', doc)
        self.assertIn('default 90', doc)
        self.assertIn('MAX_WAIT_SECONDS` = 180', doc)
        self.assertIn('only to unfinished check runs', doc)
        self.assertIn('Independent review gate', doc)
        # And the constant the sentence names is the one the guard uses.
        import source_diagnostics as d
        self.assertEqual(d.MAX_WAIT_SECONDS, 180)

    def test_combined_status_inventory_uses_full_explicit_page(self):
        paths=[]
        rows=[dict(context='other-'+str(i),state='failure') for i in range(40)]
        rows.append(dict(context='Independent review gate',state='success'))
        self.guard(dict(self.env,SUBMISSION_SOURCE_SHA='a'*40),review=dict(total_count=len(rows),statuses=rows),paths=paths)
        self.assertIn('/commits/'+'a'*40+'/status?per_page=100',paths)
        self.assertNotIn('/commits/'+'a'*40+'/status',paths)
        with self.assertRaises(ValueError):
            self.guard(dict(self.env,SUBMISSION_SOURCE_SHA='a'*40),review=dict(total_count=101,statuses=rows))

    def paged_guard(self, pages, total):
        def read(path, env):
            if path == '/git/ref/heads/main': return {'object':{'sha':'a'*40}}
            if path.startswith('/git/ref/heads/submission/'): return {'object':{'sha':'a'*40}}
            if path in pages:
                rows = pages[path]
                return dict(total_count=total, check_runs=rows)
            raise AssertionError('unexpected read ' + path)
        with patch.object(s,'pin_inputs',wraps=lambda e:s._real_pin(e,self.now)):
            return s.source_guard(self.env, read)

    def multi_page_pages(self):
        base = '/commits/'+'a'*40+'/check-runs?per_page=100'
        first = self.checks + [dict(name='extra-%03d' % i, status='completed', conclusion='success')
                               for i in range(100 - len(self.checks))]
        second = [dict(name='extra-1%03d' % i, status='completed', conclusion='success') for i in range(50)]
        return {base: first, base + '&page=2': second}

    def test_check_run_inventory_pages_beyond_first_hundred(self):
        # 150 check-runs over two pages: the >100 case no longer refuses by itself.
        self.assertEqual(self.paged_guard(self.multi_page_pages(), 150)['originalSha256'], 'b'*64)

    def test_check_run_inventory_refuses_empty_or_shifting_page(self):
        pages = self.multi_page_pages()
        base = '/commits/'+'a'*40+'/check-runs?per_page=100'
        with self.assertRaises(ValueError):
            self.paged_guard({base: pages[base], base + '&page=2': []}, 150)
        # A total that shifts between pages is incomplete evidence.
        def shifting(path, env):
            if path == '/git/ref/heads/main': return {'object':{'sha':'a'*40}}
            if path.startswith('/git/ref/heads/submission/'): return {'object':{'sha':'a'*40}}
            if path == base: return dict(total_count=150, check_runs=pages[base])
            if path == base + '&page=2': return dict(total_count=151, check_runs=pages[base + '&page=2'])
            raise AssertionError('unexpected read ' + path)
        with patch.object(s,'pin_inputs',wraps=lambda e:s._real_pin(e,self.now)):
            with self.assertRaises(ValueError):
                s.source_guard(self.env, shifting)

    def test_check_run_inventory_refuses_beyond_ten_pages(self):
        base = '/commits/'+'a'*40+'/check-runs?per_page=100'
        full = self.checks + [dict(name='extra-%03d' % i, status='completed', conclusion='success')
                              for i in range(100 - len(self.checks))]
        pages = {base: full}
        for n in range(2, 11):
            pages[base + '&page=' + str(n)] = full
        with self.assertRaises(ValueError):
            self.paged_guard(pages, 1500)

    def test_explicit_pinned_fallback_survives_advanced_main_without_reading_it(self):
        env=dict(self.env,SUBMISSION_SOURCE_SHA='a'*40,SUBMISSION_SOURCE_POLICY='pinned-known-good',SUBMISSION_FALLBACK_PIN='9'*40)
        paths=[]
        self.assertEqual(self.guard(env,main='d'*40,comparison=dict(behind_by=5,status='behind'),paths=paths)['originalSha256'],'b'*64)
        self.assertNotIn('/git/ref/heads/main',paths)
        self.assertFalse(any(p.startswith('/compare/') for p in paths))
        self.assertIn('/commits/'+'a'*40+'/status?per_page=100',paths)
        self.assertIn('/commits/'+'a'*40+'/check-runs?per_page=100',paths)
        self.assertFalse(any(p.startswith('/git/ref/tags/') for p in paths))


    def test_pinned_fallback_is_exact_opt_in_not_arbitrary_stale_source(self):
        env=dict(self.env,SUBMISSION_SOURCE_SHA='a'*40,SUBMISSION_SOURCE_POLICY='pinned-known-good',SUBMISSION_FALLBACK_PIN='9'*40)
        for change in [dict(SUBMISSION_SOURCE_SHA=''),dict(SUBMISSION_SOURCE_SHA='d'*40),dict(SUBMISSION_SOURCE_POLICY='unknown')]:
            with self.assertRaises(ValueError):self.guard(dict(env,**change))
        for pin in ('', 'main', '9'*39, 'A'*40):
            with self.assertRaises(ValueError):self.guard(dict(env,SUBMISSION_FALLBACK_PIN=pin))
        for tag in [{},dict(sha='9'*40,tag=s.KNOWN_GOOD_TAG,object=dict(type='commit',sha='d'*40)),dict(sha='9'*40,tag='other',object=dict(type='commit',sha='a'*40)),
                    dict(sha='8'*40,tag=s.KNOWN_GOOD_TAG,object=dict(type='commit',sha='a'*40)),
                    dict(sha='9'*40,tag=s.KNOWN_GOOD_TAG,object=dict(type='tag',sha='a'*40))]:
            with self.assertRaises(ValueError):self.guard(env,tag=tag)
        with self.assertRaises(ValueError):self.guard(dict(env,SUBMISSION_SOURCE_POLICY='current'))
        with self.assertRaises(ValueError):self.guard(env,branch='d'*40)
        with self.assertRaises(ValueError):self.guard(env,checks=self.checks[:-1])
        with self.assertRaises(ValueError):self.guard(env,review=dict(total_count=0,statuses=[]))
        with self.assertRaises(ValueError):self.guard(env,checks=self.checks+[dict(name='extra',status='completed',conclusion='failure')])
        # Ordinary explicit-source ancestry is unchanged even if the source happens to be pinned.
        with self.assertRaises(ValueError):self.guard(dict(env,SUBMISSION_SOURCE_POLICY='current',SUBMISSION_FALLBACK_PIN=''),comparison=dict(behind_by=1,status='behind'))
        for change in [dict(GITHUB_ACTOR_ID='other'),dict(GITHUB_RUN_ATTEMPT='2'),dict(TRIAL_OTHER_WRITERS_FENCED='NO'),dict(SUBMISSION_EXPIRES_AT=self.now.isoformat())]:
            with self.assertRaises(ValueError):self.guard(dict(env,**change))

    def test_pending_then_green_reruns_whole_submission_guard(self):
        pending = [dict(name='build', status='queued', conclusion=None) if row['name'] == 'build'
                   else dict(row) for row in self.checks]
        counts = dict(main=0, branch=0, checks=0)
        def read(path, env):
            if path == '/git/ref/heads/main':
                counts['main'] += 1
                return {'object': {'sha': 'a'*40}}
            if path.startswith('/git/ref/heads/submission/'):
                counts['branch'] += 1
                return {'object': {'sha': 'a'*40}}
            if path.startswith('/compare/'):
                return dict(behind_by=0, status='ahead', merge_base_commit={'sha': 'a'*40})
            if path.endswith('/status?per_page=100'):
                return dict(total_count=1, statuses=[dict(context='Independent review gate', state='success')])
            rows = pending if counts['checks'] == 0 else self.checks
            counts['checks'] += 1
            return dict(total_count=len(rows), check_runs=rows)
        sleeps = []
        with patch.object(s, 'pin_inputs', wraps=lambda e: s._real_pin(e, self.now)):
            result = s.source_guard(self.env, read, wait=90, sleep=sleeps.append)
        self.assertEqual(result['originalSha256'], 'b'*64)
        self.assertEqual(sleeps, [10])
        # The retry re-ran the WHOLE guard: main ref, branch ref and checks each read twice.
        self.assertEqual(counts, dict(main=2, branch=2, checks=2))

    def test_main_source_only_prints_exact_verified_and_refused_lines(self):
        import io, sys, contextlib
        import source_diagnostics as d
        cases = [(None, 0, 'SUBMISSION_SOURCE_VERIFIED\n'),
                 (d.SourceRefusal('m', 'CHECKS_FAILED', 'failed=1 pending=0 names=build'), 1,
                  'SUBMISSION_SOURCE_REFUSED reason=CHECKS_FAILED failed=1 pending=0 names=build\n')]
        for side, code, line in cases:
            with patch.object(s, 'source_guard') as guard, \
                    patch.object(sys, 'argv', ['submission_branch.py', '--source-only']):
                if side is not None:
                    guard.side_effect = side
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    self.assertEqual(s.main(), code)
                self.assertEqual(out.getvalue(), line)

    def test_red_pending_missing_or_truncated_main_evidence_refused(self):
        for kw in [dict(checks=self.checks[:-1]),dict(total=101),
                   dict(checks=self.checks+[dict(name='extra',status='in_progress',conclusion=None)]),
                   dict(checks=self.checks+[dict(name='extra',status='completed',conclusion='failure')])]:
            with self.assertRaises(ValueError):self.guard(**kw)

    def test_own_in_progress_checks_do_not_deadlock_source(self):
        rows=self.checks+[dict(name=n,status='in_progress',conclusion=None) for n in ['submission-source','submit-one']]
        self.guard(checks=rows)

    def test_packaging_rows_never_close_the_filing_route(self):
        # Packaging is dispatched on main, so its row lands on the head this lane files from.
        # A failed or still-running packaging attempt says nothing about the source's
        # technical CI and must not make the head unfilable.
        for row in [dict(name='package',status='completed',conclusion='failure'),
                    dict(name='package',status='in_progress',conclusion=None),
                    dict(name='package',status='completed',conclusion='success')]:
            self.guard(checks=self.checks+[row])

    def test_bad_expiry_digest_private_ref_path_and_fence_refused(self):
        for change in [dict(SUBMISSION_EXPIRES_AT=self.now.isoformat()),
                       dict(SUBMISSION_EXPIRES_AT=(self.now+timedelta(hours=7)).isoformat()),
                       dict(APPROVED_TRIAL_JSON_SHA256='bad'),dict(BATCH_PRIVATE_REF='main'),
                       dict(BATCH_PRIVATE_PATH='../../private')]:
            with self.assertRaises(ValueError):self.guard(dict(self.env,**change))


class ReadRetryTest(unittest.TestCase):
    """One bounded retry for a body that is not JSON, with a fixed public diagnostic."""

    class Response:
        def __init__(self, body, status=200, content_type='application/json; charset=utf-8'):
            self.status, self.headers, self.body = status, {'Content-Type': content_type}, body
        def read(self, size): return self.body
        def __enter__(self): return self
        def __exit__(self, *exc): return False

    class Opener:
        def __init__(self, *responses): self.responses, self.calls = list(responses), 0
        def open(self, request, timeout=None):
            self.calls += 1
            return self.responses.pop(0)

    env = {'GITHUB_TOKEN': 'credential-marker'}
    path = '/commits/' + 'a' * 40 + '/check-runs?per_page=100'

    def test_non_json_body_is_read_once_more_then_accepted(self):
        opener = self.Opener(self.Response(b'{"total_count":'), self.Response(b'{"total_count":0,"check_runs":[]}'))
        with patch.object(s.urllib.request, 'build_opener', return_value=opener), \
             patch.object(s.time, 'sleep') as sleep:
            self.assertEqual(s.github_read(self.path, self.env), dict(total_count=0, check_runs=[]))
        self.assertEqual(opener.calls, 2)
        sleep.assert_called_once_with(s.READ_BACKOFF_SECONDS)

    def test_a_recovered_non_json_read_names_the_blip_once(self):
        body = b'{"total_count":'
        opener = self.Opener(self.Response(body, content_type='text/html; charset=utf-8'),
                             self.Response(b'{"total_count":0,"check_runs":[]}'))
        sink = io.StringIO()
        with patch.object(s.urllib.request, 'build_opener', return_value=opener), \
             patch.object(s.time, 'sleep'), redirect_stdout(sink):
            self.assertEqual(s.github_read(self.path, self.env), dict(total_count=0, check_runs=[]))
        self.assertEqual(opener.calls, 2)
        where = (' endpoint=/repos/' + s.REPOSITORY + self.path +
                 ' status=200 content_type=text/html body_bytes=' + str(len(body)) + '\n')
        self.assertEqual(sink.getvalue(),
                         'GITHUB_READ_RETRY reason=INVALID_JSON attempt=1' + where +
                         'GITHUB_READ_RECOVERED reason=INVALID_JSON attempt=1 recovered_status=200' + where)
        self.assertNotIn('credential-marker', sink.getvalue())

    def test_a_clean_read_prints_no_recovered_line(self):
        opener = self.Opener(self.Response(b'{"total_count":0,"check_runs":[]}'))
        sink = io.StringIO()
        with patch.object(s.urllib.request, 'build_opener', return_value=opener), \
             patch.object(s.time, 'sleep'), redirect_stdout(sink):
            self.assertEqual(s.github_read(self.path, self.env), dict(total_count=0, check_runs=[]))
        self.assertEqual(sink.getvalue(), '')

    def test_persistent_non_json_body_refuses_with_endpoint_status_type_and_length(self):
        body = b'<html>gateway</html>'
        opener = self.Opener(*[self.Response(body, content_type='text/html; charset=utf-8')
                               for _ in range(s.READ_ATTEMPTS)])
        sink = io.StringIO()
        with patch.object(s.urllib.request, 'build_opener', return_value=opener), \
             patch.object(s.time, 'sleep'), redirect_stdout(sink):
            with self.assertRaises(ValueError):
                s.github_read(self.path, self.env)
        self.assertEqual(opener.calls, s.READ_ATTEMPTS)
        where = (' endpoint=/repos/' + s.REPOSITORY + self.path +
                 ' status=200 content_type=text/html body_bytes=' + str(len(body)) + '\n')
        self.assertEqual(
            sink.getvalue(),
            ''.join('GITHUB_READ_RETRY reason=INVALID_JSON attempt=' + str(attempt) + where
                    for attempt in range(1, s.READ_ATTEMPTS)) +
            'GITHUB_READ_REFUSED reason=INVALID_JSON' + where)
        self.assertNotIn('credential-marker', sink.getvalue())

    def test_a_well_formed_body_of_the_wrong_shape_is_not_retried(self):
        opener = self.Opener(self.Response(b'[]'))
        with patch.object(s.urllib.request, 'build_opener', return_value=opener), \
             patch.object(s.time, 'sleep') as sleep:
            self.assertEqual(s.github_read(self.path, self.env), [])
        self.assertEqual(opener.calls, 1)
        sleep.assert_not_called()

    def test_a_5xx_is_retried_and_then_succeeds(self):
        import urllib.error

        class Flaky:
            def __init__(self, status, body):
                self.status, self.body = status, body
                self.headers = {'Content-Type': 'application/json'}
            def read(self, size): return self.body
            def __enter__(self): return self
            def __exit__(self, *exc): return False

        class Opener:
            def __init__(self):
                self.calls = 0
            def open(self, request, timeout=None):
                self.calls += 1
                if self.calls == 1:
                    raise urllib.error.HTTPError(request.full_url, 503, 'synthetic', None, None)
                return Flaky(200, b'{"total_count":0,"check_runs":[]}')

        opener = Opener()
        sink = io.StringIO()
        with patch.object(s.urllib.request, 'build_opener', return_value=opener), \
             patch.object(s.time, 'sleep') as sleep, redirect_stdout(sink):
            self.assertEqual(s.github_read(self.path, self.env), dict(total_count=0, check_runs=[]))
        self.assertEqual(opener.calls, 2)
        sleep.assert_called_once_with(s.READ_BACKOFF_SECONDS)
        self.assertEqual(sink.getvalue(),
            'GITHUB_READ_RETRY reason=HTTP_503 attempt=1 endpoint=/repos/' + s.REPOSITORY + self.path +
            ' status=503 content_type=other body_bytes=unknown\n' +
            'GITHUB_READ_RECOVERED reason=HTTP_503 attempt=1 recovered_status=200 endpoint=/repos/' +
            s.REPOSITORY + self.path + ' status=503 content_type=other body_bytes=unknown\n')

    def test_a_recovered_read_names_the_last_failed_attempt_and_the_successful_status(self):
        # Issue #1184: two failures then a success must not read as one failed attempt, and the
        # trailing status= is the failed attempt's, so the successful read names its own status.
        import urllib.error

        class Opener:
            def __init__(self): self.calls = 0
            def open(self, request, timeout=None):
                self.calls += 1
                if self.calls < 3:
                    raise urllib.error.HTTPError(request.full_url, 503, 'synthetic', None, None)
                return ReadRetryTest.Response(b'{"total_count":0,"check_runs":[]}')

        opener, sink = Opener(), io.StringIO()
        with patch.object(s.urllib.request, 'build_opener', return_value=opener), \
             patch.object(s.time, 'sleep') as sleep, redirect_stdout(sink):
            self.assertEqual(s.github_read(self.path, self.env), dict(total_count=0, check_runs=[]))
        self.assertEqual(opener.calls, 3)
        self.assertEqual(sleep.call_count, 2)
        where = (' endpoint=/repos/' + s.REPOSITORY + self.path +
                 ' status=503 content_type=other body_bytes=unknown\n')
        self.assertEqual(sink.getvalue(),
            'GITHUB_READ_RETRY reason=HTTP_503 attempt=1' + where +
            'GITHUB_READ_RETRY reason=HTTP_503 attempt=2' + where +
            'GITHUB_READ_RECOVERED reason=HTTP_503 attempt=2 recovered_status=200' + where)

    def test_a_recovered_read_sanitizes_a_non_integer_success_status(self):
        # Issue #1193: the recovered line used str(status) raw, so a success response without a
        # usable status printed recovered_status=None next to a sanitized status=.
        import urllib.error

        class NoStatus:
            headers = {'Content-Type': 'application/json'}
            def read(self, size): return b'{"total_count":0,"check_runs":[]}'
            def __enter__(self): return self
            def __exit__(self, *exc): return False

        class Opener:
            def __init__(self): self.calls = 0
            def open(self, request, timeout=None):
                self.calls += 1
                if self.calls == 1:
                    raise urllib.error.HTTPError(request.full_url, 503, 'synthetic', None, None)
                return NoStatus()

        opener, sink = Opener(), io.StringIO()
        with patch.object(s.urllib.request, 'build_opener', return_value=opener), \
             patch.object(s.time, 'sleep'), redirect_stdout(sink):
            self.assertEqual(s.github_read(self.path, self.env), dict(total_count=0, check_runs=[]))
        self.assertIn('GITHUB_READ_RECOVERED reason=HTTP_503 attempt=1 recovered_status=unknown ',
                      sink.getvalue())
        self.assertNotIn('recovered_status=None', sink.getvalue())

    def test_a_5xx_that_never_recovers_stops_after_the_last_attempt(self):
        import urllib.error

        class Opener:
            def __init__(self): self.calls = 0
            def open(self, request, timeout=None):
                self.calls += 1
                raise urllib.error.HTTPError(request.full_url, 502, 'synthetic', None, None)

        opener = Opener()
        sink = io.StringIO()
        with patch.object(s.urllib.request, 'build_opener', return_value=opener), \
             patch.object(s.time, 'sleep'), redirect_stdout(sink):
            with self.assertRaises(urllib.error.HTTPError):
                s.github_read(self.path, self.env)
        self.assertEqual(opener.calls, s.READ_ATTEMPTS)
        self.assertEqual(sink.getvalue().count('GITHUB_READ_RETRY reason=HTTP_502'), s.READ_ATTEMPTS - 1)
        self.assertTrue(sink.getvalue().endswith(
            'GITHUB_READ_REFUSED reason=HTTP_502 endpoint=/repos/' + s.REPOSITORY + self.path +
            ' status=502 content_type=other body_bytes=unknown\n'))

    def test_a_4xx_is_an_answer_and_is_never_retried(self):
        import urllib.error

        class Opener:
            def __init__(self): self.calls = 0
            def open(self, request, timeout=None):
                self.calls += 1
                raise urllib.error.HTTPError(request.full_url, 404, 'synthetic', None, None)

        opener = Opener()
        sink = io.StringIO()
        with patch.object(s.urllib.request, 'build_opener', return_value=opener), \
             patch.object(s.time, 'sleep') as sleep, redirect_stdout(sink):
            with self.assertRaises(urllib.error.HTTPError):
                s.github_read(self.path, self.env)
        self.assertEqual(opener.calls, 1)
        sleep.assert_not_called()
        self.assertIn('GITHUB_READ_REFUSED reason=HTTP_404', sink.getvalue())

    def test_a_transport_failure_is_retried(self):
        import urllib.error

        class Opener:
            def __init__(self): self.calls = 0
            def open(self, request, timeout=None):
                self.calls += 1
                if self.calls < 2:
                    raise urllib.error.URLError('synthetic')
                return ReadRetryTest.Response(b'{"total_count":0,"check_runs":[]}')

        opener = Opener()
        sink = io.StringIO()
        with patch.object(s.urllib.request, 'build_opener', return_value=opener), \
             patch.object(s.time, 'sleep') as sleep, redirect_stdout(sink):
            self.assertEqual(s.github_read(self.path, self.env), dict(total_count=0, check_runs=[]))
        self.assertEqual(opener.calls, 2)
        sleep.assert_called_once_with(s.READ_BACKOFF_SECONDS)
        self.assertEqual(sink.getvalue(),
            'GITHUB_READ_RETRY reason=TRANSPORT class=URLError attempt=1 endpoint=/repos/' +
            s.REPOSITORY + self.path +
            ' status=unknown content_type=other body_bytes=unknown\n' +
            'GITHUB_READ_RECOVERED reason=TRANSPORT class=URLError attempt=1 recovered_status=200' +
            ' endpoint=/repos/' + s.REPOSITORY + self.path +
            ' status=unknown content_type=other body_bytes=unknown\n')

    def test_a_transport_failure_that_never_recovers_refuses_and_names_the_class(self):
        import urllib.error

        class Opener:
            def __init__(self): self.calls = 0
            def open(self, request, timeout=None):
                self.calls += 1
                raise urllib.error.URLError('synthetic')

        opener, sink = Opener(), io.StringIO()
        with patch.object(s.urllib.request, 'build_opener', return_value=opener), \
             patch.object(s.time, 'sleep'), redirect_stdout(sink):
            with self.assertRaises(urllib.error.URLError):
                s.github_read(self.path, self.env)
        self.assertEqual(opener.calls, s.READ_ATTEMPTS)
        self.assertEqual(sink.getvalue().count('GITHUB_READ_RETRY reason=TRANSPORT class=URLError'),
                         s.READ_ATTEMPTS - 1)
        self.assertTrue(sink.getvalue().endswith(
            'GITHUB_READ_REFUSED reason=TRANSPORT class=URLError endpoint=/repos/' + s.REPOSITORY +
            self.path + ' status=unknown content_type=other body_bytes=unknown\n'))

    def test_a_timeout_is_retried_like_any_other_transport_failure(self):
        class Opener:
            def __init__(self): self.calls = 0
            def open(self, request, timeout=None):
                self.calls += 1
                if self.calls < 2:
                    raise TimeoutError('synthetic')
                return ReadRetryTest.Response(b'{"total_count":0,"check_runs":[]}')

        opener, sink = Opener(), io.StringIO()
        with patch.object(s.urllib.request, 'build_opener', return_value=opener), \
             patch.object(s.time, 'sleep'), redirect_stdout(sink):
            self.assertEqual(s.github_read(self.path, self.env), dict(total_count=0, check_runs=[]))
        self.assertEqual(opener.calls, 2)
        self.assertIn('GITHUB_READ_RETRY reason=TRANSPORT class=TimeoutError attempt=1', sink.getvalue())

    def test_a_drop_while_the_body_is_read_is_retried(self):
        import http.client

        class Opener:
            def __init__(self): self.calls = 0
            def open(self, request, timeout=None):
                self.calls += 1
                if self.calls < 2:
                    raise http.client.RemoteDisconnected('synthetic')
                return ReadRetryTest.Response(b'{"total_count":0,"check_runs":[]}')

        opener, sink = Opener(), io.StringIO()
        with patch.object(s.urllib.request, 'build_opener', return_value=opener), \
             patch.object(s.time, 'sleep'), redirect_stdout(sink):
            self.assertEqual(s.github_read(self.path, self.env), dict(total_count=0, check_runs=[]))
        self.assertEqual(opener.calls, 2)
        self.assertIn('GITHUB_READ_RETRY reason=TRANSPORT class=RemoteDisconnected attempt=1',
                      sink.getvalue())

    def test_every_retryable_status_is_retried(self):
        import urllib.error

        for status in sorted(s.RETRYABLE_HTTP):
            with self.subTest(status=status):
                class Opener:
                    def __init__(self): self.calls = 0
                    def open(self, request, timeout=None):
                        self.calls += 1
                        if self.calls < 2:
                            raise urllib.error.HTTPError(request.full_url, status, 'synthetic', None, None)
                        return ReadRetryTest.Response(b'{"total_count":0,"check_runs":[]}')
                opener, sink = Opener(), io.StringIO()
                with patch.object(s.urllib.request, 'build_opener', return_value=opener), \
                     patch.object(s.time, 'sleep'), redirect_stdout(sink):
                    self.assertEqual(s.github_read(self.path, self.env),
                                     dict(total_count=0, check_runs=[]))
                self.assertEqual(opener.calls, 2)
                self.assertEqual(sink.getvalue(),
                    'GITHUB_READ_RETRY reason=HTTP_' + str(status) + ' attempt=1 endpoint=/repos/' +
                    s.REPOSITORY + self.path + ' status=' + str(status) +
                    ' content_type=other body_bytes=unknown\n' +
                    'GITHUB_READ_RECOVERED reason=HTTP_' + str(status) + ' attempt=1' +
                    ' recovered_status=200 endpoint=/repos/' + s.REPOSITORY + self.path +
                    ' status=' + str(status) + ' content_type=other body_bytes=unknown\n')

    def test_a_certificate_failure_is_refused_at_once_with_a_named_cause(self):
        import ssl
        import urllib.error

        class Opener:
            def __init__(self): self.calls = 0
            def open(self, request, timeout=None):
                self.calls += 1
                # The shape the real opener produces: urllib wraps the handshake OSError in
                # URLError and keeps the certificate error as .reason.
                raise urllib.error.URLError(ssl.SSLCertVerificationError(1, 'certificate verify failed'))

        opener, sink = Opener(), io.StringIO()
        with patch.object(s.urllib.request, 'build_opener', return_value=opener), \
             patch.object(s.time, 'sleep') as sleep, redirect_stdout(sink):
            with self.assertRaises(urllib.error.URLError):
                s.github_read(self.path, self.env)
        # One call: a certificate that does not verify will not verify on a second read.
        self.assertEqual(opener.calls, 1)
        sleep.assert_not_called()
        self.assertEqual(sink.getvalue(),
            'GITHUB_READ_REFUSED reason=TRANSPORT class=SSLCertVerificationError endpoint=/repos/' +
            s.REPOSITORY + self.path + ' status=unknown content_type=other body_bytes=unknown\n')

    def test_an_unwrapped_certificate_failure_is_refused_the_same_way(self):
        import ssl

        class Opener:
            def __init__(self): self.calls = 0
            def open(self, request, timeout=None):
                self.calls += 1
                raise ssl.SSLCertVerificationError(1, 'certificate verify failed')

        opener, sink = Opener(), io.StringIO()
        with patch.object(s.urllib.request, 'build_opener', return_value=opener), \
             patch.object(s.time, 'sleep') as sleep, redirect_stdout(sink):
            with self.assertRaises(ssl.SSLCertVerificationError):
                s.github_read(self.path, self.env)
        self.assertEqual(opener.calls, 1)
        sleep.assert_not_called()
        self.assertIn('GITHUB_READ_REFUSED reason=TRANSPORT class=SSLCertVerificationError', sink.getvalue())

    def test_a_plain_urlerror_is_still_retried_and_named_urlerror(self):
        import urllib.error

        class Opener:
            def __init__(self): self.calls = 0
            def open(self, request, timeout=None):
                self.calls += 1
                if self.calls < 2:
                    raise urllib.error.URLError(ConnectionResetError('synthetic'))
                return ReadRetryTest.Response(b'{"total_count":0,"check_runs":[]}')

        opener, sink = Opener(), io.StringIO()
        with patch.object(s.urllib.request, 'build_opener', return_value=opener), \
             patch.object(s.time, 'sleep'), redirect_stdout(sink):
            self.assertEqual(s.github_read(self.path, self.env), dict(total_count=0, check_runs=[]))
        self.assertEqual(opener.calls, 2)
        self.assertIn('GITHUB_READ_RETRY reason=TRANSPORT class=URLError attempt=1', sink.getvalue())

    def test_a_redirect_refusal_prints_no_read_line(self):
        class Opener:
            def __init__(self): self.calls = 0
            def open(self, request, timeout=None):
                self.calls += 1
                raise s.RedirectRefused('redirect refused')

        opener, sink = Opener(), io.StringIO()
        with patch.object(s.urllib.request, 'build_opener', return_value=opener), \
             patch.object(s.time, 'sleep') as sleep, redirect_stdout(sink):
            with self.assertRaises(s.RedirectRefused):
                s.github_read(self.path, self.env)
        self.assertEqual(opener.calls, 1)
        sleep.assert_not_called()
        self.assertEqual(sink.getvalue(), '')

    def test_a_drop_inside_read_is_retried_where_the_body_is_read(self):
        import http.client

        class Dropping(ReadRetryTest.Response):
            def read(self, size):
                raise http.client.IncompleteRead(b'partial', 10)

        class Opener:
            def __init__(self): self.calls = 0
            def open(self, request, timeout=None):
                self.calls += 1
                if self.calls < 2:
                    return Dropping(b'')
                return ReadRetryTest.Response(b'{"total_count":0,"check_runs":[]}')

        opener, sink = Opener(), io.StringIO()
        with patch.object(s.urllib.request, 'build_opener', return_value=opener), \
             patch.object(s.time, 'sleep'), redirect_stdout(sink):
            self.assertEqual(s.github_read(self.path, self.env), dict(total_count=0, check_runs=[]))
        self.assertEqual(opener.calls, 2)
        self.assertIn('GITHUB_READ_RETRY reason=TRANSPORT class=IncompleteRead attempt=1', sink.getvalue())

    def test_the_5xx_response_is_closed_before_the_retry(self):
        import urllib.error

        class Body:
            def __init__(self): self.closed = False
            def close(self): self.closed = True

        body = Body()
        error = urllib.error.HTTPError('https://api.github.com/x', 503, 'synthetic', {}, body)

        class Opener:
            def __init__(self): self.calls = 0
            def open(self, request, timeout=None):
                self.calls += 1
                if self.calls < 2:
                    raise error
                return ReadRetryTest.Response(b'{"total_count":0,"check_runs":[]}')

        opener = Opener()
        with patch.object(s.urllib.request, 'build_opener', return_value=opener), \
             patch.object(s.time, 'sleep'), redirect_stdout(io.StringIO()):
            s.github_read(self.path, self.env)
        self.assertEqual(opener.calls, 2)
        self.assertTrue(body.closed)

    def test_a_transport_class_outside_the_vocabulary_prints_no_class(self):
        self.assertEqual(s.transport_reason(ConnectionRefusedError()), 'TRANSPORT')
        self.assertEqual(s.transport_reason(TimeoutError()), 'TRANSPORT class=TimeoutError')

    def test_an_oversize_body_is_refused_without_a_retry(self):
        opener = self.Opener(self.Response(b'x' * (2 * 1024 * 1024 + 1)))
        with patch.object(s.urllib.request, 'build_opener', return_value=opener), \
             patch.object(s.time, 'sleep') as sleep:
            with self.assertRaises(ValueError):
                s.github_read(self.path, self.env)
        self.assertEqual(opener.calls, 1)
        sleep.assert_not_called()

    def test_diagnostic_keeps_only_public_shapes(self):
        self.assertEqual(s.read_diagnostic('a/b', '/x y', None, 'text/html;evil=1', 3),
                         'endpoint=other status=unknown content_type=text/html body_bytes=3')
        self.assertEqual(s.read_diagnostic('a/b', '/x', 200, 'not a media type', 3),
                         'endpoint=/repos/a/b/x status=200 content_type=other body_bytes=3')
        self.assertEqual(s.read_diagnostic('a/b', '/x', 999, '', -1),
                         'endpoint=/repos/a/b/x status=unknown content_type=other body_bytes=unknown')


s._real_pin=s.pin_inputs
if __name__=='__main__':unittest.main()
