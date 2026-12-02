"""Synthetic saved-route source/activation tests, no network or municipal writes."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import unittest
from unittest.mock import patch
import saved_main_route as s


class RouteTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.env = dict(GITHUB_REPOSITORY=s.worker.REPOSITORY, GITHUB_REPOSITORY_ID=s.worker.REPOSITORY_ID,
            GITHUB_ACTOR_ID=s.worker.OWNER_ID, GITHUB_TRIGGERING_ACTOR='reihlinstinct',
            GITHUB_REF='refs/heads/'+s.BRANCH, GITHUB_EVENT_NAME='workflow_dispatch',
            GITHUB_RUN_ATTEMPT='1', GITHUB_SHA='a'*40, BATCH_CONFIRM='FILE_APPROVED_REPORT_BATCH_ONCE',
            TRIAL_OTHER_WRITERS_FENCED='CONFIRMED', SUBMISSION_EXPIRES_AT=(self.now+timedelta(hours=1)).isoformat(),
            BATCH_PRIVATE_REF='b'*40, BATCH_PRIVATE_PATH='batches/synthetic/input.zip.enc',
            BATCH_APPROVED_OUTER_SHA256='c'*64)
        self.rows = [dict(name=n, status='completed', conclusion='success') for n in s.worker.REQUIRED_CHECKS]
        self.base = {'production.py': ('100644','blob','d'*40)}
        self.current = dict(self.base, **{p:('100644','blob','f'*40) for p in s.ALLOWED})

    def guard(self, changes=None, rows=None, base_rows=None, current=None, head='a'*40,
              truncated=False, total=None, comparison=None):
        def read(path, env):
            if path.startswith('/git/ref/'): return dict(object=dict(sha=head))
            if path.startswith('/compare/'): return comparison or dict(status='ahead',behind_by=0,merge_base_commit=dict(sha=s.BASE))
            if path.startswith('/git/trees/'):
                values=self.base if s.BASE in path else (self.current if current is None else current)
                return dict(truncated=truncated,tree=[dict(path=p,mode=v[0],type=v[1],sha=v[2]) for p,v in values.items()])
            values=(self.rows if base_rows is None else base_rows) if s.BASE in path else (self.rows if rows is None else rows)
            return dict(total_count=len(values) if total is None else total,check_runs=values)
        s.guard(dict(self.env,**(changes or {})),read)

    def test_exact_pinned_main_derived_green_lane(self): self.guard()

    def test_all_original_operational_authority_checks_retained(self):
        for key,value in [('GITHUB_REPOSITORY','other/repo'),('GITHUB_REPOSITORY_ID','0'),
            ('GITHUB_ACTOR_ID','0'),('GITHUB_TRIGGERING_ACTOR','other'),('GITHUB_REF','refs/heads/main'),
            ('GITHUB_EVENT_NAME','pull_request'),('GITHUB_RUN_ATTEMPT','2'),('GITHUB_SHA','main'),
            ('BATCH_CONFIRM','wrong'),('TRIAL_OTHER_WRITERS_FENCED','NO'),('BATCH_PRIVATE_REF','main'),
            ('BATCH_PRIVATE_PATH','../bad'),('BATCH_APPROVED_OUTER_SHA256','wrong'),
            ('SUBMISSION_EXPIRES_AT',self.now.isoformat()),
            ('SUBMISSION_EXPIRES_AT',(self.now+timedelta(hours=7)).isoformat())]:
            with self.subTest(key=key),self.assertRaises(ValueError): self.guard({key:value})
        self.guard({'BATCH_CONFIRM':'FILE_APPROVED_ISSUE_BATCH_ONCE'})
        self.guard({'BATCH_CONFIRM':'FILE_APPROVED_BATCH_ONCE'})

    def test_unrelated_extra_deleted_mutated_production_and_moved_branch_refused(self):
        for cur in [dict(self.current,**{'production.py':('100644','blob','1'*40)}),
                    {p:v for p,v in self.current.items() if p!='production.py'},
                    dict(self.current,**{'extra.py':('100644','blob','1'*40)}),
                    {p:v for p,v in self.current.items() if p!=next(iter(s.ALLOWED))}]:
            with self.assertRaises(ValueError): self.guard(current=cur)
        with self.assertRaises(ValueError): self.guard(head='e'*40)
        with self.assertRaises(ValueError): self.guard(truncated=True)
        with self.assertRaises(ValueError): self.guard(comparison=dict(status='diverged',behind_by=1,merge_base_commit=dict(sha='e'*40)))

    def test_base_and_branch_full_health_fail_closed(self):
        for rows in [self.rows[:-1], self.rows+[dict(name='publish',status='completed',conclusion='failure')],
                     self.rows+[dict(name='gate',status='in_progress',conclusion=None)]]:
            with self.assertRaises(ValueError): self.guard(rows=rows)
            with self.assertRaises(ValueError): self.guard(base_rows=rows)
        for total in [True,False,101,0]:
            with self.assertRaises(ValueError): self.guard(total=total)
        self.guard(rows=self.rows+[dict(name='submit-batch',status='in_progress',conclusion=None)])

    def test_only_admission_is_adapted_and_existing_worker_unchanged(self):
        with patch.object(s.worker,'main',return_value=17) as execute,patch.object(s.worker,'source_guard'):
            self.assertEqual(s.main(),17); execute.assert_called_once_with()
        source=Path(s.__file__).read_text()
        for marker in ['worker.run =','worker.reconcile =','worker.history_snapshot =']:
            self.assertNotIn(marker,source)
        workflow=(Path(s.__file__).parents[1]/'.github/workflows/approved-case-batch.yml').read_text()
        for marker in ['group: live-emulator-e2e','environment: submission-no-review','up-bounded',
                       'rm -rf /tmp/approved-case-batch','saved_main_route.py --source-only',
                       "github.run_attempt == 1", "github.ref == 'refs/heads/main'"]:
            self.assertIn(marker,workflow)

    def test_successor_route_pins_and_allowed_set(self):
        self.assertEqual('submission/stable-main-20261130',s.BRANCH)
        self.assertEqual('655fab67949b075d5505bcb760895cb42fbc8a13',s.BASE)
        self.assertEqual(19,len(s.ALLOWED))
        for path in s.ALLOWED: self.assertFalse(path.startswith(('/','..')))
        for path in ['scripts/approved_batch_worker.py','scripts/approved_report.py',
                     'scripts/supervised_api_trial.py','scripts/live_batch_input.py']:
            self.assertNotIn(path,s.ALLOWED)
        workflow=(Path(s.__file__).parents[1]/'.github/workflows/approved-case-batch.yml').read_text()
        self.assertIn("github.ref == 'refs/heads/submission/stable-main-20261130'",workflow)


if __name__ == '__main__': unittest.main()
