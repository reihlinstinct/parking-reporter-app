import unittest,copy
from test_approved_report import fixture
from issue_archive_alias import correlate

class ArchiveAliasTests(unittest.TestCase):
 def setUp(self):
  m=fixture(count=1,category='1145')[0];m['report']['plate']='1234567';self.sha=m['originals'][0]['sha256']
  self.receipt=dict(manifest=m,state='complete',photosAttached=True,case=dict(WebCaseIdInCRM='synthetic'))
  self.report=dict(original_sha256=self.sha,plate='1234567',municipal_subject=dict(code=1145),approved_description=m['report']['text'],status='submitted',submission=dict(status='accepted_photo_attached',case=self.receipt['case'],photo_attached=True))
 def test_exact_authenticated_alias(self):
  self.assertEqual(self.sha,correlate(self.report,self.receipt,self.receipt,self.sha)['originalSha256'])
 def test_metadata_and_receipt_conflicts_hold(self):
  for change in [dict(plate='1234568'),dict(approved_description='other'),dict(status='uncertain'),dict(municipal_subject=dict(code=1280))]:
   with self.assertRaises(ValueError):correlate(dict(self.report,**change),self.receipt,self.receipt,self.sha)
  changed=copy.deepcopy(self.receipt);changed['state']='creating'
  with self.assertRaises(ValueError):correlate(self.report,changed,self.receipt,self.sha)
 def test_uncertain_effect_never_classified_complete(self):
  changed=copy.deepcopy(self.receipt);changed['state']='creating'
  with self.assertRaises(ValueError):correlate(self.report,changed,changed,self.sha)


class AcceptedArchiveTests(unittest.TestCase):
 def setUp(self):
  from issue_archive_alias import correlate_accepted_archive
  self.correlate=correlate_accepted_archive
  m=fixture(count=1,category='1145')[0];m['report']['plate']='1234567';self.sha=m['originals'][0]['sha256'];r=m['report'];out=r['photos'][0]['sha256']
  self.receipt=dict(schemaVersion=1,noReplay=True,manifest=m,state='complete',municipalCreateAccepted=True,photosAttached=True,photos=[dict(sha256=out,state='attached')],runId='synthetic',case=dict(WebCaseIdInCRM='synthetic',CaseIdInCRM='synthetic-case'))
  self.report=dict(schema_version=1,id='synthetic',status='filed_photo_attached',photo='original.png',plate='1234567',subject_code='1145',approved_description=r['text'],photo_sha256=self.sha,outgoing_sha256=out,address=dict(street=r['streetName'],house_number=r['houseNumber']),web_case_id='synthetic',municipal_case_id='synthetic-case',municipalCreateAccepted=True,photosAttached=True,noReplay=True,run_url='https://github.com/reihlinstinct/parking-reporter-app/actions/runs/synthetic')
 def test_complete_authenticated_shape(self):
  self.assertEqual('synthetic',self.correlate(self.report,self.receipt,self.receipt,self.sha)['webCase'])
 def test_unusable_exact_case_pairs_remain_unresolved(self):
  zero='00000000-0000-0000-0000-000000000000'
  pairs=[dict(WebCaseIdInCRM='synthetic'),dict(CaseIdInCRM='',WebCaseIdInCRM='synthetic'),
         dict(CaseIdInCRM='   ',WebCaseIdInCRM='synthetic'),dict(CaseIdInCRM=None,WebCaseIdInCRM='synthetic'),
         dict(CaseIdInCRM=zero,WebCaseIdInCRM=zero),dict(CaseIdInCRM=zero,WebCaseIdInCRM='')]
  for case in pairs:
   receipt=copy.deepcopy(self.receipt);receipt['case']=case
   report=dict(self.report,web_case_id=case.get('WebCaseIdInCRM'),municipal_case_id=case.get('CaseIdInCRM'))
   with self.subTest(case=case),self.assertRaisesRegex(ValueError,'accepted archive effect binding differs'):
    self.correlate(report,receipt,receipt,self.sha)
 def test_zero_crm_with_usable_web_preserves_exact_pair(self):
  case=dict(CaseIdInCRM='00000000-0000-0000-0000-000000000000',WebCaseIdInCRM='synthetic-web')
  receipt=copy.deepcopy(self.receipt);receipt['case']=case
  report=dict(self.report,web_case_id=case['WebCaseIdInCRM'],municipal_case_id=case['CaseIdInCRM'])
  self.assertEqual('synthetic-web',self.correlate(report,receipt,receipt,self.sha)['webCase'])
 def test_every_binding_conflict_refuses(self):
  for key,value in dict(schema_version=2,plate='1234568',subject_code='1280',approved_description='other',photo_sha256='a'*64,outgoing_sha256='b'*64,address={},web_case_id='other',municipal_case_id='other',municipalCreateAccepted=False,photosAttached=False,noReplay=False,status='uncertain',run_url='other',submission={}).items():
   with self.subTest(key=key),self.assertRaises(ValueError):self.correlate(dict(self.report,**{key:value}),self.receipt,self.receipt,self.sha)
  for key,value in dict(schemaVersion=2,state='creating',municipalCreateAccepted=False,photosAttached=False,noReplay=False,photos=[]).items():
   changed=dict(self.receipt,**{key:value})
   with self.subTest(receipt_key=key),self.assertRaises(ValueError):self.correlate(self.report,changed,changed,self.sha)
  with self.assertRaises(ValueError):self.correlate(self.report,dict(self.receipt,runId='other'),self.receipt,self.sha)

class NestedAcceptedArchiveTests(AcceptedArchiveTests):
 def setUp(self):
  super().setUp()
  self.report.update(status='filed_photos_attached',photo=self.receipt['manifest']['originals'][0]['path'],
      originals=copy.deepcopy(self.receipt['manifest']['originals']),
      photos=copy.deepcopy(self.receipt['manifest']['report']['photos']),
      numeric_receipt_message_id='synthetic-message',numeric_receipt_city_time='2026-01-01T12:00:00+00:00')
  self.report['address']['location_description']=self.receipt['manifest']['report']['locationDescription']
 def test_nested_evidence_mutations_refuse(self):
  for key in ['photos','originals']:
   for field in ['path','sha256']:
    changed=copy.deepcopy(self.report);changed[key][0][field]='other'
    with self.subTest(key=key,field=field),self.assertRaises(ValueError):
     self.correlate(changed,self.receipt,self.receipt,self.sha)
  for key,value in [('photo','../original.png'),('photos',[]),('originals',[]),
                    ('numeric_receipt_message_id',{}),('numeric_receipt_city_time',123),
                    ('unknown',True),('status','filed_photo_attached')]:
   with self.subTest(key=key),self.assertRaises(ValueError):
    self.correlate(dict(self.report,**{key:value}),self.receipt,self.receipt,self.sha)
  changed=copy.deepcopy(self.report);changed['address']['location_description']='other'
  with self.assertRaises(ValueError):self.correlate(changed,self.receipt,self.receipt,self.sha)

class MultiNestedAcceptedArchiveTests(unittest.TestCase):
 def setUp(self):
  helper=NestedAcceptedArchiveTests();helper.setUp()
  self.report=helper.report;self.receipt=helper.receipt;self.correlate=helper.correlate
  m=fixture(count=2,category='1280')[0];r=m['report']
  self.receipt.update(manifest=m,photos=[dict(sha256=p['sha256'],state='attached') for p in r['photos']])
  self.report.update(plate=r.get('plate'),subject_code=r['subjectCode'],approved_description=r['text'],
      photo=m['originals'][0]['path'],originals=copy.deepcopy(m['originals']),photos=copy.deepcopy(r['photos']),
      photo_sha256=m['originals'][0]['sha256'],outgoing_sha256=r['photos'][0]['sha256'],
      address=dict(street=r['streetName'],house_number=r['houseNumber'],location_description=r['locationDescription']))
 def test_every_original_exact_complete_nonvehicle_archive(self):
  for original in self.receipt['manifest']['originals']:
   self.assertEqual(original['sha256'],self.correlate(self.report,self.receipt,self.receipt,original['sha256'])['originalSha256'])
 def test_missing_reordered_or_uncertain_progress_holds(self):
  sha=self.receipt['manifest']['originals'][0]['sha256']
  for photos in [self.receipt['photos'][:1],list(reversed(self.receipt['photos'])),[dict(p,state='pending') for p in self.receipt['photos']]]:
   changed=dict(self.receipt,photos=photos)
   with self.assertRaises(ValueError):self.correlate(self.report,changed,changed,sha)
 def test_other_original_mutation_and_unknown_original_hold(self):
  sha=self.receipt['manifest']['originals'][0]['sha256']
  changed=copy.deepcopy(self.report);changed['originals'][1]['sha256']='a'*64
  with self.assertRaises(ValueError):self.correlate(changed,self.receipt,self.receipt,sha)
  with self.assertRaises(ValueError):self.correlate(self.report,self.receipt,self.receipt,'e'*64)
 def test_flat_shape_and_multi_vehicle_remain_refused(self):
  sha=self.receipt['manifest']['originals'][0]['sha256']
  with self.assertRaises(ValueError):self.correlate(dict(self.report,status='filed_photo_attached'),self.receipt,self.receipt,sha)
  changed=copy.deepcopy(self.receipt);changed['manifest']['report']['plate']='1234567'
  with self.assertRaises(ValueError):self.correlate(dict(self.report,plate='1234567'),changed,changed,sha)

if __name__=='__main__':unittest.main()
