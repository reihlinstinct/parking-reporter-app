"""Synthetic source-policy refusals. No network, dispatch, secrets or municipal effects."""
from datetime import datetime, timezone, timedelta
from unittest.mock import patch
import unittest
import stable_general_recovery as s

class GeneralSourceTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 25, 7, tzinfo=timezone.utc)
        self.env = dict(GITHUB_REPOSITORY=s.worker.REPOSITORY,GITHUB_REPOSITORY_ID=s.worker.REPOSITORY_ID,
            GITHUB_ACTOR_ID=s.worker.OWNER_ID,GITHUB_TRIGGERING_ACTOR='reihlinstinct',
            GITHUB_EVENT_NAME='workflow_dispatch',GITHUB_RUN_ATTEMPT='1',
            GITHUB_REF='refs/heads/'+s.BRANCH,GITHUB_SHA='a'*40,
            BATCH_SOURCE_POLICY='stable-general-v1',BATCH_CONFIRM='FILE_APPROVED_REPORT_BATCH_ONCE',
            TRIAL_OTHER_WRITERS_FENCED='CONFIRMED',BATCH_PRIVATE_REF='b'*40,
            BATCH_PRIVATE_PATH='batches/synthetic/input.zip.enc',BATCH_APPROVED_OUTER_SHA256='c'*64,
            SUBMISSION_EXPIRES_AT=(self.now+timedelta(hours=1)).isoformat())
        self.base={'app/production.kt':('100644','blob','d'*40)}
        self.current=dict(self.base,**{p:('100644','blob',v) for p,v in s.BLOBS.items()},
                          **{p:('100644','blob','e'*40) for p in s.META})
        self.checks=[dict(name=n,status='completed',conclusion='success') for n in s.worker.REQUIRED_CHECKS|{'gitleaks'}]
        self.statuses=[dict(context='Independent review gate',state='success')]

    def run_guard(self,changes=None,current=None,head='a'*40,behind=0,base=None,checks=None,statuses=None,truncated=False,total=None):
        def read(path,env):
            if path.startswith('/git/ref/'): return dict(object=dict(sha=head))
            if path.startswith('/compare/'):return dict(behind_by=behind,status='ahead',merge_base_commit=dict(sha=base or s.BASELINE))
            if path.startswith('/git/trees/'):
                rows=self.base if s.BASELINE in path else (self.current if current is None else current)
                return dict(truncated=truncated,tree=[dict(path=p,mode=v[0],type=v[1],sha=v[2]) for p,v in rows.items()])
            if '/status?' in path:
                rows=self.statuses if statuses is None else statuses
                return dict(total_count=len(rows),statuses=rows)
            rows=self.checks if checks is None else checks
            return dict(total_count=len(rows) if total is None else total,check_runs=rows)
        original=s.pins
        with patch.object(s,'pins',side_effect=lambda env:original(env,self.now)):
            s.guard(dict(self.env,**(changes or {})),read)

    def test_exact_reviewed_green_child_passes(self):self.run_guard()

    def test_owner_ref_policy_expiry_fence_pins_refuse(self):
        for k,v in [('GITHUB_REPOSITORY','other/repo'),('GITHUB_REPOSITORY_ID','0'),
                    ('GITHUB_ACTOR_ID','0'),('GITHUB_TRIGGERING_ACTOR','other'),
                    ('GITHUB_EVENT_NAME','push'),('GITHUB_RUN_ATTEMPT','2'),
                    ('GITHUB_REF','refs/heads/main'),('BATCH_SOURCE_POLICY','stable-recovery-v1'),
                    ('BATCH_CONFIRM','FILE_APPROVED_ISSUE_BATCH_ONCE'),('TRIAL_OTHER_WRITERS_FENCED','NO'),
                    ('GITHUB_SHA','main'),('BATCH_PRIVATE_REF','main'),
                    ('BATCH_APPROVED_OUTER_SHA256','bad'),('BATCH_PRIVATE_PATH','../input.zip.enc'),
                    ('SUBMISSION_EXPIRES_AT',self.now.isoformat()),
                    ('SUBMISSION_EXPIRES_AT',(self.now+timedelta(hours=7)).isoformat())]:
            with self.subTest(key=k),self.assertRaises(ValueError):self.run_guard({k:v})

    def test_moved_head_wrong_ancestry_incomplete_tree_refuse(self):
        for kwargs in [dict(head='1'*40),dict(base='2'*40),dict(behind=1),dict(truncated=True)]:
            with self.assertRaises(ValueError):self.run_guard(**kwargs)

    def test_each_production_pin_mutation_deletion_and_extra_refuse(self):
        for p in self.base.keys()|s.BLOBS.keys():
            cur=dict(self.current);cur[p]=('100644','blob','1'*40)
            with self.subTest(path=p),self.assertRaises(ValueError):self.run_guard(current=cur)
            cur=dict(self.current);del cur[p]
            with self.assertRaises(ValueError):self.run_guard(current=cur)
        cur=dict(self.current);cur['scripts/unlisted.py']=('100644','blob','1'*40)
        with self.assertRaises(ValueError):self.run_guard(current=cur)

    def test_every_scanner_requires_completed_success_not_skip(self):
        for status,conclusion in [('completed','skipped'),('completed','failure'),
                                  ('completed','cancelled'),('queued',None),('in_progress',None)]:
            rows=[dict(r, status=status, conclusion=conclusion) if r['name']=='gitleaks' else r for r in self.checks]
            with self.subTest(status=status,conclusion=conclusion),self.assertRaises(ValueError):self.run_guard(checks=rows)
        with self.assertRaises(ValueError):self.run_guard(checks=self.checks+[dict(name='gitleaks',status='completed',conclusion='skipped')])
        self.run_guard(checks=self.checks+[dict(name='unrelated optional',status='completed',conclusion='skipped')])

    def test_absent_failed_duplicate_review_and_missing_failed_scanner_refuse(self):
        for statuses in [[],[dict(context='Independent review gate',state='failure')],self.statuses*2]:
            with self.assertRaises(ValueError):self.run_guard(statuses=statuses)
        for checks in [[r for r in self.checks if r['name']!='gitleaks'],self.checks[:-1],
                       self.checks+[dict(name='scan',status='completed',conclusion='failure')],
                       self.checks+[dict(name='scan',status='in_progress',conclusion=None)]]:
            with self.assertRaises(ValueError):self.run_guard(checks=checks)
        with self.assertRaises(ValueError):self.run_guard(total=101)
        self.run_guard(checks=self.checks+[dict(name='submit-batch',status='in_progress',conclusion=None)])

    def test_workflow_routes_general_policy_twice_without_replacing_production(self):
        from pathlib import Path
        source=Path(s.__file__).read_text()
        for forbidden in ['worker.run =','worker.history_snapshot =','worker.reconcile =']:
            self.assertNotIn(forbidden,source)
        workflow=(Path(s.__file__).parents[1]/'.github/workflows/approved-case-batch.yml').read_text()
        self.assertEqual(workflow.count('scripts/stable_general_recovery.py'),2)
        self.assertIn('up-bounded',workflow)
        self.assertIn('submission/stable-general-adapter-20261125',workflow)

if __name__=='__main__':unittest.main()
