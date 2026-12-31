"""Synthetic: precise early source-guard reasons and a bounded wait that never loosens admission."""
from datetime import datetime, timezone, timedelta
import unittest
from unittest.mock import patch

import approved_batch_worker as w
import source_diagnostics as d
from live_batch_input import InvalidBatch


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 21, 16, tzinfo=timezone.utc)
        self.env = dict(GITHUB_REPOSITORY=w.REPOSITORY, GITHUB_REPOSITORY_ID=w.REPOSITORY_ID, GITHUB_ACTOR_ID=w.OWNER_ID,
                        GITHUB_TRIGGERING_ACTOR='reihlinstinct', GITHUB_REF='refs/heads/main',
                        GITHUB_EVENT_NAME='workflow_dispatch', GITHUB_RUN_ATTEMPT='1', GITHUB_SHA='a' * 40,
                        BATCH_CONFIRM='FILE_APPROVED_BATCH_ONCE', TRIAL_OTHER_WRITERS_FENCED='CONFIRMED',
                        SUBMISSION_EXPIRES_AT=(self.now + timedelta(hours=1)).isoformat(),
                        BATCH_PRIVATE_REF='b' * 40, BATCH_PRIVATE_PATH='batches/synthetic/input.zip.enc',
                        BATCH_APPROVED_OUTER_SHA256='c' * 64)
        self.green = [dict(name=n, status='completed', conclusion='success') for n in w.REQUIRED_CHECKS]
        self.sleeps, self.refs = [], []

    def reader(self, script):
        """script: list of check-row lists, one per guard attempt; the last repeats."""
        state = dict(attempt=-1)
        def read(path, env):
            if path == '/git/ref/heads/main':
                state['attempt'] += 1
                self.refs.append(state['attempt'])
                moved = getattr(self, 'move_main_at', None) == state['attempt']
                return {'object': {'sha': 'f' * 40 if moved else 'a' * 40}}
            rows = script[min(state['attempt'], len(script) - 1)]
            # GitHub assigns a unique positive ID to each returned check run.
            inventory = [dict(row, id=i) for i, row in enumerate(rows, 1)]
            return dict(total_count=len(inventory), check_runs=inventory)
        return read

    def run_guard(self, script, wait):
        original = w.pin_inputs
        with patch.object(w, 'pin_inputs', side_effect=lambda e: original(e, self.now)):
            return w.source_guard(self.env, self.reader(script), wait=wait, sleep=self.sleeps.append)

    def pending(self, name='Review gate'):
        return self.green + [dict(name=name, status='queued', conclusion=None)]

    def test_pending_only_reports_precise_reason_without_wait(self):
        with self.assertRaises(d.SourcePending) as caught: self.run_guard([self.pending()], 0)
        self.assertEqual(d.reason(caught.exception), 'reason=CHECKS_PENDING pending=1 names=Review gate')
        self.assertEqual(self.sleeps, [])

    def test_pending_then_green_is_admitted_after_rerunning_the_whole_guard(self):
        self.run_guard([self.pending(), self.pending(), self.green], 90)
        self.assertEqual(len(self.sleeps), 2)
        self.assertEqual(self.refs, [0, 1, 2])  # main re-read on every attempt, not only the checks

    def test_failure_refuses_immediately_even_if_others_pending(self):
        rows = self.pending() + [dict(name='emulator (36)', status='completed', conclusion='failure')]
        with self.assertRaises(d.SourceRefusal) as caught: self.run_guard([rows], 90)
        self.assertEqual(d.reason(caught.exception), 'reason=CHECKS_FAILED failed=1 pending=1 names=emulator (36)')
        self.assertEqual(self.sleeps, [])

    def test_missing_required_check_refuses_without_waiting(self):
        rows = [r for r in self.green if r['name'] != 'build'] + [dict(name='Review gate', status='queued')]
        with self.assertRaises(InvalidBatch) as caught: self.run_guard([rows], 90)
        self.assertNotIsInstance(caught.exception, d.SourcePending)
        self.assertEqual(d.reason(caught.exception), 'reason=BATCH_TECHNICAL_CHECKS_MISSING')
        self.assertEqual(self.sleeps, [])

    def test_main_moving_while_waiting_refuses(self):
        self.move_main_at = 1
        with self.assertRaises(InvalidBatch) as caught: self.run_guard([self.pending(), self.green], 90)
        self.assertEqual(d.reason(caught.exception), 'reason=BATCH_SOURCE_IS_NOT_THE_EXACT_CURRENT_FILING_BRANCH_HEAD')
        self.assertEqual(len(self.sleeps), 1)

    def test_expiry_while_waiting_refuses(self):
        calls = []
        original = w.pin_inputs
        def pin(env, now=None):
            calls.append(1)
            return original(env, self.now if len(calls) == 1 else self.now + timedelta(hours=2))
        with patch.object(w, 'pin_inputs', side_effect=pin):
            with self.assertRaises(InvalidBatch) as caught:
                w.source_guard(self.env, self.reader([self.pending(), self.green]), wait=90, sleep=self.sleeps.append)
        self.assertEqual(d.reason(caught.exception), 'reason=BATCH_APPROVAL_EXPIRED_OR_TOO_LONG')

    def test_wait_is_bounded_and_capped(self):
        clock = iter([0, 5, 10, 15, 20, 1000])
        with self.assertRaises(d.SourcePending):
            d.guard_with_wait(lambda: (_ for _ in ()).throw(d.SourcePending('x')), 600, self.sleeps.append,
                              lambda: next(clock), interval=10)
        self.assertLessEqual(sum(self.sleeps), d.MAX_WAIT_SECONDS)
        self.assertEqual(self.sleeps, [10, 10, 10, 10])

    def test_a_skipped_required_check_is_not_green(self):
        required = {'build', 'emulator (29)'}
        rows = [dict(name='build', status='completed', conclusion='skipped'),
                dict(name='Scorecard analysis', status='completed', conclusion='skipped')]
        with self.assertRaises(d.SourceRefusal) as caught:
            d.check_green(rows, 'm', required)
        self.assertEqual(d.reason(caught.exception), 'reason=CHECKS_FAILED failed=1 pending=0 names=build')
        # neutral is refused for any row, as it always was.
        with self.assertRaises(d.SourceRefusal):
            d.check_green([dict(name='emulator (29)', status='completed', conclusion='neutral')], 'm', required)
        # Outside the required set a deliberate skip still passes, and success still passes.
        d.check_green([dict(name='Scorecard analysis', status='completed', conclusion='skipped'),
                       dict(name='Run summary', status='completed', conclusion='skipped')], 'm', required)
        d.check_green([dict(name='build', status='completed', conclusion='success')], 'm', required)
        # A failure is still a failure, required or not.
        with self.assertRaises(d.SourceRefusal):
            d.check_green([dict(name='scan', status='completed', conclusion='failure')], 'm', required)

    def test_untrusted_names_and_messages_never_reach_the_log_line(self):
        rows = [dict(name='x\nSUBMISSION_STOPPED forged', status='completed', conclusion='failure'),
                dict(name={'a': 1}, status='completed', conclusion='failure')]
        with self.assertRaises(d.SourceRefusal) as caught: d.check_green(rows, 'm')
        line = d.reason(caught.exception)
        self.assertEqual(line, 'reason=CHECKS_FAILED failed=2 pending=0 names=other,other')
        self.assertNotIn('\n', line)
        self.assertEqual(d.reason(ValueError('private /tmp/path secret=1')), 'reason=UNEXPECTED_ValueError')
        self.assertEqual(d.reason(InvalidBatch('contains /private path or digits 123')), 'reason=UNEXPECTED_InvalidBatch')

    def test_a_transport_refusal_names_its_class_in_the_guard_vocabulary(self):
        import http.client
        import urllib.error
        for error in [ConnectionResetError('synthetic'), TimeoutError('synthetic'),
                      urllib.error.URLError('synthetic'), http.client.RemoteDisconnected('synthetic'),
                      http.client.IncompleteRead(b''), BrokenPipeError('synthetic')]:
            with self.subTest(cls=type(error).__name__):
                self.assertEqual(d.reason(error), 'reason=TRANSPORT_' + type(error).__name__)
        self.assertEqual(d.reason(ValueError('private /tmp/path secret=1')), 'reason=UNEXPECTED_ValueError')

    def test_a_lookalike_class_name_cannot_choose_the_transport_token(self):
        # Built with type() so the name matches without shadowing the builtin in this scope.
        lookalike = type('ConnectionResetError', (Exception,), {})
        self.assertEqual(d.reason(lookalike('synthetic')), 'reason=UNEXPECTED_ConnectionResetError')

    def test_adversarial_structured_attrs_are_not_trusted(self):
        for token, detail in [('CHECKS_PENDING\nprivate-canary', 'pending=1 names=gate'),
                              ('CHECKS_PENDING', 'pending=1 names=gate\nprivate-canary'),
                              ('CHECKS_PENDING', {'private-canary': 1}),
                              (['private-canary'], 'pending=1 names=gate'),
                              ('CHECKS_FAILED', 'failed=1 pending=0 names='+'x'*1000)]:
            error=d.SourceRefusal('private-canary', token, detail)
            self.assertEqual(d.reason(error), 'reason=INVALID_DIAGNOSTIC')
        error=ValueError('private-canary'); error.token='CHECKS_FAILED';error.detail='private-canary'
        self.assertEqual(d.reason(error), 'reason=UNEXPECTED_ValueError')

    def test_zero_wait_never_sleeps_and_malformed_env_disables_wait(self):
        with self.assertRaises(d.SourcePending): self.run_guard([self.pending()], 0)
        self.assertEqual(d.wait_from_env({}, 90), 90)
        self.assertEqual(d.wait_from_env({'SOURCE_PENDING_WAIT_SECONDS': '0'}, 90), 0)
        # Malformed explicit values disable the wait instead of silently waiting the default.
        for bad in ('abc', '-1', '1000', ' 0'):
            self.assertEqual(d.wait_from_env({'SOURCE_PENDING_WAIT_SECONDS': bad}, 90), 0)

    def test_wait_cap_leaves_room_inside_the_five_minute_job_timeout(self):
        self.assertEqual(d.MAX_WAIT_SECONDS, 180)
        clock = iter([0, 5, 10, 15, 20, 1000])
        with self.assertRaises(d.SourcePending):
            d.guard_with_wait(lambda: (_ for _ in ()).throw(d.SourcePending('x')), 600, self.sleeps.append,
                              lambda: next(clock), interval=10)
        self.assertLessEqual(sum(self.sleeps), d.MAX_WAIT_SECONDS)

    def test_wait_below_the_cap_is_honoured_and_above_it_is_clamped(self):
        # Equality, not "at most": a guard_with_wait that slept nothing at all would satisfy a
        # cap and pass a test named after honouring the wait. 45 is spent in 10s steps with a
        # 5s remainder, 180 divides exactly, and 600 is clamped to 180.
        for wait, budget in [(45, 45), (180, 180), (600, 180)]:
            with self.subTest(wait=wait):
                sleeps = []
                clock = iter(range(0, 10000, 10))
                with self.assertRaises(d.SourcePending):
                    d.guard_with_wait(lambda: (_ for _ in ()).throw(d.SourcePending('x')), wait,
                                      sleeps.append, lambda: next(clock), interval=10)
                # It must wait (a guard_with_wait that sleeps nothing satisfies any cap), it must
                # not overshoot the cap, and it must use the budget rather than a fraction of it.
                self.assertTrue(sleeps, 'the wait never happened')
                self.assertLessEqual(sum(sleeps), budget)
                self.assertGreaterEqual(sum(sleeps), budget - 10)

    def test_worker_main_source_only_prints_exact_lines(self):
        import io, sys, contextlib
        cases = [(None, 0, 'APPROVED_BATCH_SOURCE_VERIFIED\n'),
                 (d.SourceRefusal('m', 'CHECKS_FAILED', 'failed=1 pending=0 names=build'), 1,
                  'APPROVED_BATCH_SOURCE_REFUSED reason=CHECKS_FAILED failed=1 pending=0 names=build\n')]
        for side, code, line in cases:
            with patch.object(w, 'source_guard') as guard, \
                    patch.object(sys, 'argv', ['approved_batch_worker.py', '--source-only']):
                if side is not None:
                    guard.side_effect = side
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    self.assertEqual(w.main(), code)
                self.assertEqual(out.getvalue(), line)


if __name__ == '__main__': unittest.main()
