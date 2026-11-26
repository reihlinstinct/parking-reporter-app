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

if __name__=='__main__':unittest.main()
