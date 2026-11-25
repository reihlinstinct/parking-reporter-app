"""Synthetic recovery admission tests, no network or city writes."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import unittest
from unittest.mock import patch
import stable_batch_recovery as s


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,11,24,9,tzinfo=timezone.utc)
        self.env=dict(GITHUB_REPOSITORY=s.worker.REPOSITORY,GITHUB_REPOSITORY_ID=s.worker.REPOSITORY_ID,
            GITHUB_ACTOR_ID=s.worker.OWNER_ID,GITHUB_TRIGGERING_ACTOR='reihlinstinct',
            GITHUB_EVENT_NAME='workflow_dispatch',GITHUB_RUN_ATTEMPT='1',
            GITHUB_REF='refs/heads/'+s.RECOVERY_BRANCH,GITHUB_SHA='a'*40,
            BATCH_SOURCE_POLICY='stable-recovery-v1',BATCH_CONFIRM='FILE_APPROVED_REPORT_BATCH_ONCE',
            TRIAL_OTHER_WRITERS_FENCED='CONFIRMED',BATCH_PRIVATE_REF='b'*40,
            BATCH_PRIVATE_PATH='batches/synthetic/input.zip.enc',BATCH_APPROVED_OUTER_SHA256='c'*64,
            SUBMISSION_EXPIRES_AT=(self.now+timedelta(hours=1)).isoformat())
        self.checks=[dict(name=n,status='completed',conclusion='success') for n in s.worker.REQUIRED_CHECKS]
        self.tag=dict(sha=s.STABLE_TAG_OBJECT,tag='Stable',object=dict(type='commit',sha=s.STABLE_SOURCE))
        self.review=dict(total_count=1,statuses=[dict(context='Independent review gate',state='success')])
        self.base={'scripts/approved_batch_worker.py':('100644','blob','d'*40),
                   'api-bridge/source':('100644','blob','e'*40)}
        self.current=dict(self.base,**{p:('100644','blob','f'*40) for p in s.ALLOWED})
        self.current.update({p:('100644','blob',oid) for p,oid in s.DIAGNOSTIC_BLOBS.items()})

    def run_guard(self,changes=None,checks=None,current=None,tag=None,review=None,truncated=False,head='a'*40,total=None):
        def read(path,env):
            if path.startswith('/git/tags/'):return self.tag if tag is None else tag
            if path.startswith('/git/ref/'):return dict(object=dict(sha=head))
            if path.startswith('/git/trees/'):
                rows=self.base if s.STABLE_SOURCE in path else (self.current if current is None else current)
                return dict(truncated=truncated,tree=[dict(path=p,mode=v[0],type=v[1],sha=v[2]) for p,v in rows.items()])
            if '/status?' in path:return self.review if review is None else review
            rows=self.checks if checks is None else checks
            return dict(total_count=len(rows) if total is None else total,check_runs=rows)
        real=s.pins
        with patch.object(s,'pins',side_effect=lambda env:real(env,self.now)):
            s.guard(dict(self.env,**(changes or {})),read)

    def test_exact_stable_production_bytes_and_reviewed_green_controller_pass(self):self.run_guard()

    def test_owner_manual_expiry_policy_and_pins_fail_closed(self):
        for k,v in [('GITHUB_REPOSITORY','other/repo'),('GITHUB_REPOSITORY_ID','0'),
                    ('GITHUB_ACTOR_ID','0'),('GITHUB_TRIGGERING_ACTOR','other'),
                    ('GITHUB_EVENT_NAME','push'),('GITHUB_RUN_ATTEMPT','2'),
                    ('GITHUB_REF','refs/heads/main'),('BATCH_SOURCE_POLICY','current'),
                    ('BATCH_CONFIRM','FILE_APPROVED_BATCH_ONCE'),('TRIAL_OTHER_WRITERS_FENCED','NO'),
                    ('GITHUB_SHA','main'),('BATCH_PRIVATE_REF','main'),
                    ('BATCH_APPROVED_OUTER_SHA256','bad'),('BATCH_PRIVATE_PATH','../input.zip.enc'),
                    ('SUBMISSION_EXPIRES_AT',self.now.isoformat()),
                    ('SUBMISSION_EXPIRES_AT',(self.now+timedelta(hours=7)).isoformat())]:
            with self.subTest(key=k),self.assertRaises(ValueError):self.run_guard({k:v})

    def test_mutated_deleted_or_extra_production_bytes_refused(self):
        for p in self.base:
            cur=dict(self.current);cur[p]=('100644','blob','1'*40)
            with self.assertRaises(ValueError):self.run_guard(current=cur)
            cur=dict(self.current);del cur[p]
            with self.assertRaises(ValueError):self.run_guard(current=cur)
        cur=dict(self.current);cur['scripts/unreviewed.py']=('100644','blob','1'*40)
        with self.assertRaises(ValueError):self.run_guard(current=cur)
        with self.assertRaises(ValueError):self.run_guard(truncated=True)
        with self.assertRaises(ValueError):self.run_guard(head='1'*40)

    def test_tag_and_technical_failures_and_missing_exact_review_refused(self):
        for tag in ({},dict(self.tag,tag='other'),dict(self.tag,object=dict(type='commit',sha='1'*40))):
            with self.assertRaises(ValueError):self.run_guard(tag=tag)
        for review in [dict(total_count=0,statuses=[]),dict(total_count=101,statuses=[]),
                       dict(total_count=1,statuses=[dict(context='Independent review gate',state='pending')])]:
            with self.assertRaises(ValueError):self.run_guard(review=review)
        for checks in (self.checks[:-1],self.checks+[dict(name='other',status='completed',conclusion='failure')],
                       self.checks+[dict(name='other',status='in_progress',conclusion=None)]):
            with self.assertRaises(ValueError):self.run_guard(checks=checks)
        with self.assertRaises(ValueError):self.run_guard(total=101)
        self.run_guard(checks=self.checks+[dict(name='submit-batch',status='in_progress',conclusion=None)])

    def test_adapter_does_not_replace_execution_or_history(self):
        source=Path(s.__file__).read_text()
        self.assertNotIn('worker.run =',source)
        self.assertNotIn('worker.history_snapshot =',source)
        self.assertNotIn('worker.reconcile =',source)
        with patch.object(s.worker,'main',return_value=17) as execute,patch.object(s.worker,'source_guard'):
            self.assertEqual(s.main(),17);execute.assert_called_once_with()
        workflow=(Path(s.__file__).parents[1]/'.github/workflows/approved-case-batch.yml').read_text()
        self.assertIn("github.ref == 'refs/heads/main'",workflow)
        self.assertIn("inputs.source_policy == 'stable-recovery-v1'",workflow)
        self.assertEqual(workflow.count('BATCH_SOURCE_POLICY:'),2)
        self.assertIn('up-bounded',workflow)
        self.assertIn('group: live-emulator-e2e',workflow)


if __name__=='__main__':unittest.main()
