"""Synthetic-only qualified batch admission. No network, dispatch or city writes."""
from copy import deepcopy
from datetime import datetime, timezone, timedelta
import unittest
from unittest.mock import patch
import approved_batch_worker as worker
import qualified_batch_source as qualified


class QualifiedBatchSourceTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 23, 20, tzinfo=timezone.utc)
        self.env = dict(GITHUB_REPOSITORY=worker.REPOSITORY, GITHUB_REPOSITORY_ID=worker.REPOSITORY_ID,
                        GITHUB_ACTOR_ID=worker.OWNER_ID, GITHUB_TRIGGERING_ACTOR='reihlinstinct',
                        GITHUB_REF='refs/heads/submission/batch-'+'c'*24, GITHUB_EVENT_NAME='workflow_dispatch',
                        GITHUB_RUN_ATTEMPT='1', GITHUB_SHA='a'*40, BATCH_SOURCE_SHA='a'*40,
                        BATCH_SOURCE_PIN='d'*40, BATCH_SOURCE_POLICY='pinned-qualified',
                        BATCH_CONFIRM='FILE_APPROVED_REPORT_BATCH_ONCE', TRIAL_OTHER_WRITERS_FENCED='CONFIRMED',
                        SUBMISSION_EXPIRES_AT=(self.now+timedelta(hours=1)).isoformat(),
                        BATCH_PRIVATE_REF='b'*40, BATCH_PRIVATE_PATH='batches/synthetic/input.zip.enc',
                        BATCH_APPROVED_OUTER_SHA256='c'*64)
        rows = [dict(name=name, status='completed', conclusion='success') for name in worker.REQUIRED_CHECKS]
        self.responses = {
            '/git/ref/heads/submission/batch-'+'c'*24: {'object': {'sha': 'a'*40}},
            '/git/tags/'+'d'*40: dict(sha='d'*40, tag=qualified.TAG_NAME, object=dict(type='commit', sha='a'*40)),
            '/commits/'+'a'*40+'/status?per_page=100': dict(total_count=1, statuses=[dict(context='Independent review gate', state='success')]),
            '/commits/'+'a'*40+'/check-runs?per_page=100': dict(total_count=len(rows), check_runs=rows)}
        self.seen = []

    def run_guard(self, changes=None, responses=None):
        data = self.responses if responses is None else responses
        def read(path, env):
            self.seen.append(path)
            self.assertNotIn('main', path)  # No moving-main dependency or fallback on refusal.
            return data[path]
        original = worker.pin_inputs
        with patch.object(worker, 'pin_inputs', side_effect=lambda e: original(e, self.now)):
            return worker.source_guard(dict(self.env, **(changes or {})), read)

    def test_exact_qualified_source_independent_of_main(self):
        self.run_guard()
        self.assertEqual(len(self.seen), 4)

    def test_bad_policy_identity_approval_expiry_and_ref_refused(self):
        for key, value in [('BATCH_SOURCE_POLICY', 'anything'), ('BATCH_SOURCE_POLICY', 'current-main'),
                           ('BATCH_SOURCE_SHA', ''), ('BATCH_SOURCE_SHA', 'b'*40), ('BATCH_SOURCE_PIN', ''),
                           ('GITHUB_REF', 'refs/heads/main'), ('GITHUB_REF', 'refs/heads/submission/batch-'+'f'*24),
                           ('GITHUB_RUN_ATTEMPT', '2'), ('GITHUB_ACTOR_ID', 'other'),
                           ('TRIAL_OTHER_WRITERS_FENCED', 'NO'), ('GITHUB_EVENT_NAME', 'pull_request'),
                           ('SUBMISSION_EXPIRES_AT', self.now.isoformat())]:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError): self.run_guard({key:value})

    def test_changed_branch_wrong_tag_object_source_or_name_refused(self):
        for endpoint, mutation in [
            ('/git/ref/heads/submission/batch-'+'c'*24, dict(object=dict(sha='b'*40))),
            ('/git/tags/'+'d'*40, dict(sha='e'*40)),
            ('/git/tags/'+'d'*40, dict(tag='unqualified')),
            ('/git/tags/'+'d'*40, dict(object=dict(type='tag', sha='a'*40))),
            ('/git/tags/'+'d'*40, dict(object=dict(type='commit', sha='b'*40)))]:
            data = deepcopy(self.responses); data[endpoint].update(mutation)
            with self.subTest(mutation=mutation), self.assertRaises(ValueError): self.run_guard(responses=data)

    def test_missing_pending_failed_duplicate_or_truncated_review_refused(self):
        endpoint='/commits/'+'a'*40+'/status?per_page=100'
        for statuses, total in [([],0), ([dict(context='other', state='success')],1),
                                ([dict(context='Independent review gate', state='pending')],1),
                                ([dict(context='Independent review gate', state='failure')],1),
                                ([dict(context='Independent review gate', state='success')]*2,2),
                                ([dict(context='Independent review gate', state='success')],101)]:
            data=deepcopy(self.responses); data[endpoint]=dict(statuses=statuses,total_count=total)
            with self.subTest(total=total, statuses=statuses), self.assertRaises(ValueError): self.run_guard(responses=data)

    def test_missing_red_pending_truncated_checks_refused_own_running_allowed(self):
        endpoint='/commits/'+'a'*40+'/check-runs?per_page=100'; good=self.responses[endpoint]['check_runs']
        for rows,total in [(good[:-1],len(good)-1),(good,len(good)+1),
                           (good+[dict(name='extra',status='completed',conclusion='failure')],len(good)+1),
                           (good+[dict(name='extra',status='in_progress',conclusion=None)],len(good)+1)]:
            data=deepcopy(self.responses);data[endpoint]=dict(check_runs=rows,total_count=total)
            with self.subTest(total=total), self.assertRaises(ValueError): self.run_guard(responses=data)
        data=deepcopy(self.responses)
        data[endpoint]['check_runs'] += [dict(name=name,status='in_progress',conclusion=None) for name in ('batch-source','submit-batch')]
        data[endpoint]['total_count'] += 2
        self.run_guard(responses=data)


if __name__ == '__main__': unittest.main()
