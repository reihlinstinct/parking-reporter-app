import unittest
from ci_issue_controller import run
from bound_issue_input import bind
from report_issue_identity import warning
from test_issue_reservation import Ports

class ControllerTests(unittest.TestCase):
 def setUp(self):
  self.p=Ports();self.seed=bytes(range(32));self.args=dict(key_id='synthetic',seed=self.seed,kind='nonvehicle',stable_issue_id='synthetic-issue')
  admission=bind(self.p.manifest,**self.args)
  self.approval=dict(kind='nonvehicle',stableIssueId='synthetic-issue',admission=admission)
  self.state=dict(snapshot='e'*64,reused=True,sameIssueHeld=False)
 def run_case(self):
  return run(self.p.manifest,self.approval,key_id='synthetic',seed=self.seed,history=lambda *args:dict(self.state),claim_factory=self.p.factory,api=self.p,guard=self.p.guard,run_id='synthetic')
 def ack(self):
  a=self.approval['admission'];a['acknowledgment']=warning(self.p.manifest['originals'][0]['sha256'],a['issueIdentity'],a['manifestSha256'],self.state['snapshot'])
 def test_reuse_warning_reserves_and_files(self):
  # Issue #1156: a non-vehicle reuse warns and still reserves and files; the warning is in the
  # claim record. Same-issue replay still refuses here; mismatched acknowledgments are pinned in
  # test_ci_issue_worker_entrypoint.py.
  result=self.run_case();self.assertTrue(self.p.slots);self.assertIn('preflight',self.p.events);self.assertTrue(result)
 def test_ack_then_sameissue_hold_refuses(self):
  self.ack();self.assertEqual('complete',self.run_case()['state'])
  self.state['sameIssueHeld']=True
  with self.assertRaises(ValueError):self.run_case()
  self.assertEqual(1,self.p.events.count('create'))
 def test_fake_caller_identity_refuses(self):
  self.approval['admission']['issueIdentity']='f'*64
  with self.assertRaises(ValueError):self.run_case()
  self.assertFalse(self.p.events)
 def test_missing_hold_field_refuses_before_preflight(self):
  self.state.pop('sameIssueHeld')
  with self.assertRaises(ValueError):self.run_case()
  self.assertNotIn('preflight',self.p.events)

if __name__=='__main__':unittest.main()
