import unittest
from test_approved_report import fixture
from supervised_api_trial import encrypt_record
from issue_claim_history import inspect
from report_issue_identity import issue_identity

class ClaimHistoryTests(unittest.TestCase):
 def setUp(self):
  self.m=fixture(count=1,category='1145')[0];self.m['report'].update(plate='1234567',plateClass='regular')
  self.sha=self.m['originals'][0]['sha256'];self.seed=bytes(range(32));self.pw=b'synthetic-password'
  self.record=dict(schemaVersion=1,noReplay=True,state='creating',manifest=self.m)
 def inspect(self,record,identity='f'*64):
  return inspect(encrypt_record(record,self.pw),self.pw,self.sha,identity,key_id='synthetic',seed=self.seed)
 def test_uncertain_old_vehicle_remains_held(self):
  identity=issue_identity(self.sha,key_id='synthetic',seed=self.seed,kind='vehicle',category='1145',real_plate='1234567')
  self.assertTrue(self.inspect(self.record,identity)['sameIssueHeld'])
 def test_distinct_issue_classification_is_only_evidence_not_admission(self):
  self.assertFalse(self.inspect(self.record)['sameIssueHeld'])
  self.assertTrue(self.inspect(self.record)['reused'])
 def test_nonparking_legacy_without_issue_never_guessed(self):
  self.m['report']['subjectCode']='1280';self.m['report'].pop('plate');self.m['report'].pop('plateClass')
  with self.assertRaises(ValueError):self.inspect(self.record)
 def test_unknown_state_and_schema_refuse(self):
  for change in [dict(state='unknown'),dict(noReplay=False),dict(schemaVersion=7)]:
   with self.assertRaises(ValueError):self.inspect(dict(self.record,**change))
 def test_aggregate_requires_every_member(self):
  aggregate=dict(schemaVersion=2,noReplay=True,sharedOriginalSha256=self.sha,cases={self.m['report']['reportId']:self.record,'other':{}})
  with self.assertRaises(ValueError):self.inspect(aggregate)

if __name__=='__main__':unittest.main()
