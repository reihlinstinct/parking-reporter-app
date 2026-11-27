"""Synthetic diagnostic admission and non-effect boundary tests."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import unittest
from unittest.mock import patch
import observed_batch_route as d
import saved_main_route as s

class ObservedRouteTests(unittest.TestCase):
 def setUp(self):
  self.env=dict(GITHUB_REPOSITORY=s.worker.REPOSITORY,GITHUB_REPOSITORY_ID=s.worker.REPOSITORY_ID,
   GITHUB_ACTOR_ID=s.worker.OWNER_ID,GITHUB_TRIGGERING_ACTOR='reihlinstinct',GITHUB_EVENT_NAME='workflow_dispatch',
   GITHUB_RUN_ATTEMPT='1',GITHUB_REF='refs/heads/'+d.BRANCH,GITHUB_SHA='a'*40,
   BATCH_CONFIRM='FILE_APPROVED_REPORT_BATCH_ONCE',TRIAL_OTHER_WRITERS_FENCED='CONFIRMED',
   SUBMISSION_EXPIRES_AT=(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat(),
   BATCH_PRIVATE_REF='b'*40,BATCH_PRIVATE_PATH='batches/synthetic/input.zip.enc',BATCH_APPROVED_OUTER_SHA256='c'*64)
  self.base={'unchanged.py':('100644','blob','d'*40)}
  self.head=dict(self.base,**{p:('100644','blob','f'*40)for p in d.ALLOWED})
  for p,blob in d.EXPECTED_BLOBS.items():self.head[p]=('100644','blob',blob)
  self.rows=[dict(name=n,status='completed',conclusion='success')for n in s.worker.REQUIRED_CHECKS]
 def read(self,path,env):
  if path == '/environments/submission-no-review':return dict(deployment_branch_policy=dict(protected_branches=False,custom_branch_policies=True),protection_rules=[dict(type='branch_policy')])
  if path.startswith('/environments/submission-no-review/deployment-branch-policies'):return dict(total_count=1,branch_policies=[dict(type='branch',name='submission/*')])
  if path.startswith('/git/ref/'):return dict(object=dict(sha=self.env['GITHUB_SHA']))
  if path.startswith('/compare/'):return dict(status='ahead',behind_by=0,merge_base_commit=dict(sha=d.BASE))
  if path.startswith('/git/trees/'):
   tree=self.base if d.BASE in path else self.head
   return dict(truncated=False,tree=[dict(path=p,mode=v[0],type=v[1],sha=v[2])for p,v in tree.items()])
  return dict(total_count=len(self.rows),check_runs=self.rows)
 def guard(self,changes=None):
  def saved(original,read):
   s.pins(original)
   self.assertEqual(original['GITHUB_SHA'],d.BASE)
   self.assertEqual(original['GITHUB_REF'],'refs/heads/'+s.BRANCH)
  with patch.object(s,'guard',side_effect=saved):d.guard(dict(self.env,**(changes or {})),self.read)
 def test_eligible_exact_source_and_original_owner_pins(self):self.guard()
 def test_actor_attempt_source_input_expiry_fence_rejected(self):
  for k,v in [('GITHUB_REF','refs/heads/main'),('GITHUB_ACTOR_ID','0'),('GITHUB_REPOSITORY','x/y'),
   ('GITHUB_REPOSITORY_ID','0'),('GITHUB_EVENT_NAME','pull_request'),('GITHUB_TRIGGERING_ACTOR','other'),
   ('GITHUB_RUN_ATTEMPT','2'),('BATCH_CONFIRM','FILE_APPROVED_ISSUE_BATCH_ONCE'),
   ('TRIAL_OTHER_WRITERS_FENCED','NO'),('BATCH_PRIVATE_REF','main'),('BATCH_PRIVATE_PATH','../input'),
   ('BATCH_APPROVED_OUTER_SHA256','wrong'),('SUBMISSION_EXPIRES_AT','2000-01-01T00:00:00+00:00'),
   ('GITHUB_SHA','bad')]:
   with self.subTest(k=k),self.assertRaises(ValueError):self.guard({k:v})
 def test_moved_head_and_modified_production_rejected(self):
  with self.assertRaises(ValueError):self.guard({'GITHUB_SHA':'e'*40})
  self.head['unchanged.py']=('100644','blob','e'*40)
  with self.assertRaises(ValueError):self.guard()
 def test_failed_pending_missing_or_incomplete_checks_rejected(self):
  for bad in [dict(name='extra',status='completed',conclusion='failure'),dict(name='extra',status='in_progress',conclusion=None)]:
   self.rows.append(bad)
   with self.assertRaises(ValueError):self.guard()
   self.rows.pop()
  self.rows.pop()
  with self.assertRaises(ValueError):self.guard()
 def test_saved_source_denial_propagates(self):
  with patch.object(s,'guard',side_effect=ValueError('synthetic')):
   with self.assertRaises(ValueError):d.guard(self.env,self.read)
 def test_environment_actual_branch_policy_required(self):
  config=dict(deployment_branch_policy=dict(protected_branches=False,custom_branch_policies=True),protection_rules=[dict(type='branch_policy')])
  for rows in [[],[dict(type='branch',name='main')],[dict(type='tag',name=d.BRANCH)],
               [dict(type='branch',name='diagnostic/*')]]:
   with self.subTest(rows=rows),self.assertRaises(ValueError):
    d.environment_eligible(self.env,lambda path,env: config if path.endswith('submission-no-review') else dict(total_count=len(rows),branch_policies=rows))
  with self.assertRaises(ValueError):
   d.environment_eligible(self.env,lambda path,env: config if path.endswith('submission-no-review') else dict(total_count=2,branch_policies=[dict(type='branch',name='submission/*')]))
  with self.assertRaises(ValueError):
   d.environment_eligible(self.env,lambda path,env:dict(deployment_branch_policy=None))
  for extra in ['required_reviewers','wait_timer','custom_deployment_protection_rule']:
   with self.assertRaises(ValueError):
    d.environment_eligible(self.env,lambda path,env:dict(config,protection_rules=[dict(type='branch_policy'),dict(type=extra)]))
  for name in [d.BRANCH,'submission/*']:
   d.environment_eligible(self.env,lambda path,env: config if path.endswith('submission-no-review') else dict(total_count=1,branch_policies=[dict(type='branch',name=name)]))
 def test_main_keeps_existing_worker_only_guard_adapted(self):
  with patch.object(d.saved.worker,'main',return_value=7)as worker,patch.object(d.saved.worker,'source_guard'):
   self.assertEqual(d.main(),7);worker.assert_called_once_with()
   self.assertIs(d.saved.worker.source_guard,d.guard)
 def test_effect_bearing_blob_pins_reject_changed_worker_or_workflow(self):
  for p in d.EXPECTED_BLOBS:
   original=self.head[p];self.head[p]=('100644','blob','0'*40)
   with self.assertRaises(ValueError):self.guard()
   self.head[p]=original
 def test_pending_guard_wait_signature_supported(self):
  with patch.object(d,'once')as once:
   d.guard(self.env,read=self.read,wait=0);once.assert_called_once_with(self.env,self.read)
 def test_workflow_has_only_fixed_successor_routing_and_same_boundaries(self):
  text=(Path(__file__).resolve().parents[1]/'.github/workflows/approved-case-batch.yml').read_text()
  for marker in ["github.ref == 'refs/heads/"+d.BRANCH+"'",'observed_batch_route.py --source-only','/tmp/api-trial-venv/bin/python scripts/observed_batch_route.py','group: live-emulator-e2e','cancel-in-progress: false','environment: submission-no-review','up-bounded','rm -rf /tmp/approved-case-batch']:
   self.assertIn(marker,text)

if __name__=='__main__':unittest.main()
