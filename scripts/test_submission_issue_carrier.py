"""Synthetic carrier admission and actual-worker probes. No external effects."""
from datetime import datetime,timezone,timedelta
from pathlib import Path
import copy
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import unittest
from unittest.mock import patch
import submission_issue_carrier as c
import approved_batch_worker as w

class GuardTests(unittest.TestCase):
 def setUp(self):
  self.now=datetime(2026,11,27,9,tzinfo=timezone.utc)
  self.env=dict(GITHUB_REPOSITORY=w.REPOSITORY,GITHUB_REPOSITORY_ID=w.REPOSITORY_ID,
    GITHUB_ACTOR_ID=w.OWNER_ID,GITHUB_TRIGGERING_ACTOR='reihlinstinct',
    GITHUB_REF=c.BRANCH,GITHUB_EVENT_NAME='workflow_dispatch',GITHUB_RUN_ATTEMPT='1',
    GITHUB_SHA='a'*40,ISSUE_CARRIER_SOURCE_SHA='a'*40,ISSUE_CARRIER_QUALIFIED_SHA='a'*40,
    BATCH_CONFIRM='FILE_APPROVED_ISSUE_BATCH_ONCE',TRIAL_OTHER_WRITERS_FENCED='CONFIRMED',
    APPROVED_BATCH_ROUTE_ENABLED='APPROVED_BATCH_V1',
    SUBMISSION_EXPIRES_AT=(self.now+timedelta(hours=1)).isoformat(),
    BATCH_PRIVATE_REF='b'*40,BATCH_PRIVATE_PATH='batches/synthetic/input.zip.enc',
    BATCH_APPROVED_OUTER_SHA256='c'*64)
  self.rows=[dict(name=n,status='completed',conclusion='success') for n in c.REQUIRED_CHECKS]
 def guard(self,changes=None,rows=None,total=None,branch=None,ancestor=None):
  rows=self.rows if rows is None else rows
  def read(path,env):
   if path=='/git/ref/heads/main':return {'object':{'sha':'d'*40}}
   if path.startswith('/git/ref/'):return {'object':{'sha':branch or 'a'*40}}
   if path.startswith('/compare/'):
    base=path.split('/compare/')[1].split('...')[0]
    return dict(behind_by=0,status='ahead',merge_base_commit={'sha':ancestor or base})
   if path.startswith('/commits/'):return dict(total_count=len(rows) if total is None else total,check_runs=rows)
   raise AssertionError(path)
  original=c.pin_inputs
  with patch.object(c,'pin_inputs',side_effect=lambda e:original(e,self.now)):
   c.source_guard(dict(self.env,**(changes or {})),read=read)
 def test_exact_qualified_source_admits_with_main_gate_still_failed(self):
  self.guard(rows=self.rows+[dict(name='Independent review gate',status='completed',conclusion='failure')])
 def test_unqualified_arbitrary_ref_or_changed_source_refuses(self):
  for change in [dict(ISSUE_CARRIER_QUALIFIED_SHA=''),dict(ISSUE_CARRIER_QUALIFIED_SHA='e'*40),
    dict(ISSUE_CARRIER_SOURCE_SHA='e'*40),dict(GITHUB_REF='refs/heads/main'),
    dict(GITHUB_REF='refs/heads/submission/other')]:
   with self.subTest(change=change),self.assertRaises(ValueError):self.guard(change)
  with self.assertRaises(ValueError):self.guard(branch='e'*40)
 def test_owner_new_dispatch_fence_and_mode_required(self):
  for key,value in [('GITHUB_ACTOR_ID','other'),('GITHUB_REPOSITORY_ID','other'),
    ('GITHUB_TRIGGERING_ACTOR','other'),('GITHUB_EVENT_NAME','pull_request'),
    ('GITHUB_RUN_ATTEMPT','2'),('TRIAL_OTHER_WRITERS_FENCED','NO'),
    ('BATCH_CONFIRM','FILE_APPROVED_REPORT_BATCH_ONCE'),('APPROVED_BATCH_ROUTE_ENABLED','')]:
   with self.subTest(key=key),self.assertRaises(ValueError):self.guard({key:value})
 def test_expiry_and_package_pins_required(self):
  for key,value in [('SUBMISSION_EXPIRES_AT',self.now.isoformat()),
    ('SUBMISSION_EXPIRES_AT',(self.now+timedelta(hours=7)).isoformat()),
    ('BATCH_PRIVATE_REF','main'),('BATCH_PRIVATE_PATH','../input.zip.enc'),
    ('BATCH_APPROVED_OUTER_SHA256','wrong')]:
   with self.subTest(key=key),self.assertRaises(ValueError):self.guard({key:value})
 def test_current_main_and_reviewed_base_must_be_ancestors(self):
  with self.assertRaises(ValueError):self.guard(ancestor='f'*40)
 def test_technical_ci_fail_pending_missing_truncated_refuse(self):
  for rows in [self.rows[:-1],self.rows+[dict(name='other',status='in_progress',conclusion=None)],
    self.rows+[dict(name='other',status='completed',conclusion='failure')]]:
   with self.assertRaises(ValueError):self.guard(rows=rows)
  with self.assertRaises(ValueError):self.guard(total=101)
 def test_own_running_checks_excluded_only_for_carrier(self):
  self.guard(rows=self.rows+[dict(name=n,status='in_progress',conclusion=None)for n in c.OWN_CHECKS])
  with self.assertRaises(ValueError):self.guard(rows=self.rows+[dict(name='submit-batch',status='in_progress',conclusion=None)])
 def test_global_main_contract_still_refuses_carrier(self):
  with self.assertRaises(ValueError):w.pin_inputs(self.env,self.now)
 def test_package_shape_one_multi_original_nonvehicle_only(self):
  m=dict(originals=[{},{}],report=dict(photos=[{},{}]));a=dict(kind='nonvehicle')
  c.issue_package_check([m],[a])
  for manifests,approvals in [([m,m],[a,a]),([] ,[]),
    ([dict(originals=[{}],report=dict(photos=[{}]))],[a]),
    ([dict(originals=[{},{}],report=dict(photos=[{}]))],[a]),([m],[dict(kind='vehicle')])]:
   with self.assertRaises(ValueError):c.issue_package_check(manifests,approvals)
 def test_refusal_before_identity_or_staging(self):
  with patch.dict('os.environ',{},clear=True),patch.object(w.sys,'argv',['carrier']),\
       patch.object(w,'take_bridge_identity') as identity,patch('fetch_live_batch.stage') as stage:
   self.assertEqual(1,c.main());identity.assert_not_called();stage.assert_not_called()
 def test_workflow_exact_source_and_secret_custody(self):
  text=(Path(__file__).resolve().parents[1]/'.github/workflows/approved-case-batch.yml').read_text()
  self.assertIn("github.ref == '"+c.BRANCH+"'",text)
  self.assertEqual(2,text.count('ISSUE_CARRIER_QUALIFIED_SHA: ${{ vars.ISSUE_CARRIER_QUALIFIED_SHA }}'))
  self.assertNotIn('inputs.qualified',text)
  import hashlib
  main_jobs='  batch-source:'+text.split('  batch-source:',1)[1]
  self.assertEqual(hashlib.sha256(main_jobs.encode()).hexdigest(), 'faaa08d3f8359d4966410c9840a5956622f1190ba16b1061eab406077170368e')
  for token in ['submission-no-review','cancel-in-progress: false','up-bounded','Always remove VPN and private staging','scripts/submission_issue_carrier.py --source-only']:
   self.assertIn(token,text)

class ControllerTests(unittest.TestCase):
 def test_carrier_actual_multi_original_complete_and_second_photo_uncertain(self):
  # Reuse the real worker integration fixture with one issue and the carrier's
  # real package boundary. External API/history/CAS ports remain synthetic.
  from test_ci_issue_worker_entrypoint import EntryTests
  for mode in ('carrier-multi','carrier-multi-fail'):
   EntryTests().exercise(mode)

if __name__=='__main__':unittest.main()
