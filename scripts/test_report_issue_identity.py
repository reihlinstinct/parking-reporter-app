import unittest
from report_issue_identity import issue_identity as identify,admit,warning

def issue_identity(*args,**kwargs):return identify(*args,key_id="test-v1",seed=bytes(range(32)),**kwargs)

class IdentityTests(unittest.TestCase):
 def setUp(self):self.photo='a'*64;self.manifest='b'*64;self.snapshot='c'*64
 def vehicle(self,plate='1234567',**kw):return issue_identity(self.photo,kind='vehicle',category='1145',real_plate=plate,**kw)
 def issue(self,key='synthetic-issue',category='1280'):return issue_identity(self.photo,kind='nonvehicle',category=category,issue_id=key)
 def test_regular_vehicle_identity_matches_existing_helper_hmac(self):
  import hmac,hashlib,json
  value=dict(domain='parking-report/photo-vehicle/v1',key_id='test-v1',photo_sha256=self.photo,plate='1234567')
  expected=hmac.new(bytes(range(32)),json.dumps(value,sort_keys=True,separators=(',',':')).encode(),hashlib.sha256).hexdigest()
  self.assertEqual(self.vehicle(),expected)
 def test_vehicle_same_photo_same_plate_same_identity(self):self.assertEqual(self.vehicle(),self.vehicle('12-345-67'))
 def test_vehicle_distinct_real_plates_distinct_identity(self):self.assertNotEqual(self.vehicle(),self.vehicle('1234568'))
 def test_category_change_cannot_reidentify_same_vehicle(self):self.assertEqual(self.vehicle(),issue_identity(self.photo,kind='vehicle',category='1144',real_plate='1234567'))
 def test_nonvehicle_distinct_issues_same_category_allowed(self):self.assertNotEqual(self.issue(),self.issue('second-issue'))
 def test_nonvehicle_category_or_text_not_identity_escape(self):self.assertEqual(self.issue(),self.issue(category='17841'))
 def test_no_fake_plate_in_nonvehicle_identity(self):
  with self.assertRaises(ValueError):issue_identity(self.photo,kind='nonvehicle',category='1280',real_plate='1234567',issue_id='x')
 def test_new_plated_categories_admitted_at_identity(self):
  for category in ('1068','4418'):
   self.assertEqual(self.vehicle(),issue_identity(self.photo,kind='vehicle',category=category,real_plate='1234567'))
 def test_new_categories_cannot_choose_nonvehicle_route(self):
  for category in ('1068','4418'):
   with self.assertRaises(ValueError):
    self.issue(category=category)
 def test_parking_cannot_choose_nonvehicle_route(self):
  for category in ['1144','1145']:
   with self.assertRaises(ValueError):issue_identity(self.photo,kind='nonvehicle',category=category,issue_id='x')
 def test_missing_vehicle_plate_or_issue_id_refuses(self):
  for plate in [None,'','fake','123']:
   with self.assertRaises(ValueError):self.vehicle(plate)
  with self.assertRaises(ValueError):issue_identity(self.photo,kind='nonvehicle',category='1280')
 def admission(self,kind='nonvehicle',reused=True,held=False,ack=None):return admit(kind=kind,original_sha=self.photo,identity=self.issue() if kind=='nonvehicle' else self.vehicle(),manifest_sha=self.manifest,evidence_snapshot=self.snapshot,evidence_reused=reused,same_issue_held=held,acknowledgment=ack)
 def test_reused_nonvehicle_warns_and_still_reserves(self):
  # Issue #1156: a non-vehicle request is its own issue, so a reused photo is a Warning that
  # reserves and files. The binding cannot be computed before the run, so it cannot be required.
  r=self.admission();self.assertEqual(r['outcome'],'warning');self.assertTrue(r['mayReserve'])
  r=self.admission(ack=r['warning']);self.assertTrue(r['mayReserve']);self.assertEqual(r['outcome'],'acknowledged-warning')
 def test_warning_binds_issue_manifest_photo_and_snapshot(self):
  ack=self.admission()['warning']
  for field in ['originalSha256','issueIdentity','manifestSha256','evidenceSnapshot']:
   modified=dict(ack);modified[field]='d'*64;self.assertFalse(self.admission(ack=modified)['mayReserve'])
 def test_same_issue_hold_never_downgraded_to_warning(self):
  ack=self.admission()['warning']
  for kind in ['nonvehicle','vehicle']:
   with self.assertRaises(ValueError):self.admission(kind=kind,held=True,ack=ack)
 def test_distinct_vehicle_same_photo_ready_without_warning(self):self.assertEqual(self.admission(kind='vehicle')['outcome'],'ready')
 def test_fresh_nonvehicle_ready(self):self.assertEqual(self.admission(reused=False)['outcome'],'ready')
 def test_identity_domains_do_not_collide(self):self.assertNotEqual(self.vehicle(),self.issue('1234567'))

class CanonicalCategoryRegression(unittest.TestCase):
 def test_aliases_refused_before_identity(self):
  from report_issue_identity import issue_identity
  for category in ['01144','001145','01280','0','00','١٢٨٠','1280\n']:
   with self.subTest(category=category), self.assertRaises(ValueError):
    issue_identity('a'*64,key_id='synthetic',seed=b'x'*32,kind='nonvehicle',category=category,issue_id='synthetic')

class CrossLanguageRegression(unittest.TestCase):
 def test_fixed_nonvehicle_vector(self):
  from report_issue_identity import issue_identity
  self.assertEqual('34fe6e36f0c00981ebe71958c247b3345769ebe7d8a7d25becbb8426d1b08b69',
   issue_identity('a'*64,key_id='test-v1',seed=bytes(range(32)),kind='nonvehicle',category='1280',issue_id='synthetic-issue'))
 def test_malformed_inputs_refuse(self):
  from report_issue_identity import issue_identity
  good=dict(original_sha='a'*64,key_id='test-v1',seed=bytes(range(32)),kind='nonvehicle',category='1280',issue_id='synthetic-issue')
  for change in [dict(original_sha='a'*63),dict(key_id='bad key'),dict(issue_id='bad/issue'),dict(category='12x')]:
   with self.subTest(change=change), self.assertRaises(ValueError): issue_identity(**dict(good,**change))

if __name__=='__main__':unittest.main()
