import copy
import unittest
from test_approved_report import fixture
from bound_issue_input import bind, verify

class BindingTests(unittest.TestCase):
 def setUp(self):
  self.manifest=fixture(count=1,category='1280')[0]
  self.args=dict(key_id='synthetic',seed=bytes(range(32)),kind='nonvehicle',stable_issue_id='synthetic-issue')
 def test_actual_nonparking_binding_and_text_changes(self):
  a=bind(self.manifest,**self.args);verify(self.manifest,a,**self.args)
  other=copy.deepcopy(self.manifest);other['report']['text']='Other synthetic wording'
  b=bind(other,**self.args)
  self.assertEqual(a['issueIdentity'],b['issueIdentity']);self.assertNotEqual(a['manifestSha256'],b['manifestSha256'])
  with self.assertRaises(ValueError):verify(other,a,**self.args)
 def test_admission_cannot_supply_identity_or_extra_fields(self):
  a=bind(self.manifest,**self.args)
  for change in [dict(issueIdentity='f'*64),dict(kind='vehicle'),dict(unexpected=True)]:
   with self.assertRaises(ValueError):verify(self.manifest,dict(a,**change),**self.args)
 def test_nonvehicle_has_no_plate_field(self):
  for plate in ['',None,'1234567']:
   other=copy.deepcopy(self.manifest);other['report']['plate']=plate
   with self.assertRaises(ValueError):bind(other,**self.args)
 def test_multi_original_vehicle_binding_refused(self):
  m=fixture(count=2,category='1145')[0];m['report']['plate']='1234567'
  with self.assertRaisesRegex(ValueError,'multi-original vehicle binding refused'):
   bind(m,**dict(self.args,kind='parking'))
 def test_parking_override_refuses(self):
  for category in ['1144','1145','01144']:
   other=copy.deepcopy(self.manifest);other['report']['subjectCode']=category
   with self.assertRaises(ValueError):bind(other,**self.args)
 def test_vehicle_bound_to_real_report_plate(self):
  other=copy.deepcopy(self.manifest);other['report'].update(subjectCode='1145',plate='1234567')
  args=dict(self.args,kind='vehicle',stable_issue_id=None);a=bind(other,**args)
  other['report']['plate']='1234568';b=bind(other,**args)
  self.assertNotEqual(a['issueIdentity'],b['issueIdentity'])
  with self.assertRaises(ValueError):verify(other,a,**args)

if __name__=='__main__':unittest.main()
