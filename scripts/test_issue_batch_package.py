import unittest,json,shutil
from test_approved_report_batch import case,package
from issue_batch_package import validate,stage_photos
from bound_issue_input import bind
class PackageTests(unittest.TestCase):
 def test_explicit_version_required_and_exact_case_bound(self):
  c=case(1,'1280',1);m=c[0];a=bind(m,key_id='synthetic',seed=bytes(range(32)),kind='nonvehicle',stable_issue_id='synthetic')
  def transform(entries):
   h=json.loads(entries['manifest.json']);h.update(schemaVersion=3,issueApprovals=[dict(kind='nonvehicle',stableIssueId='synthetic',admission=a)]);entries['manifest.json']=json.dumps(h).encode()
  p=package([c],tamper=transform)
  try:self.assertEqual(m,validate(p)[0][0])
  finally:shutil.rmtree(p.parent)
  p=package([c])
  try:
   with self.assertRaises(ValueError):validate(p)
  finally:shutil.rmtree(p.parent)
 def test_shared_evidence_stages_distinct_report_directories(self):
  import tempfile,copy,os
  from pathlib import Path
  c=case(1,'1280',1);m=c[0];second=copy.deepcopy(m);second['report']['reportId']='second'
  photos={k:v for k,v in c[2].items() if k.startswith('photos/')}
  with tempfile.TemporaryDirectory() as root:
   os.chmod(root,0o700);stage_photos(root,[m,second],[photos,photos])
   self.assertEqual((Path(root)/'reports'/m['report']['reportId']/'photos/approved-1.jpg').read_bytes(),
                    (Path(root)/'reports/second/photos/approved-1.jpg').read_bytes())
class MixedEnvelopeTests(unittest.TestCase):
 def test_vehicle_needs_explicit_kind_null_stable_id_and_real_plate(self):
  import copy,hashlib
  for kind,stable,plate,ok in [('vehicle',None,'1234567',True),('vehicle','invented','1234567',False),('nonvehicle','synthetic','1234567',False)]:
   c=case(1,'1145',1);m,pin,files=c;m['report']['plate']=plate
   raw=json.dumps(m).encode();pin['trialSha256']=hashlib.sha256(raw).hexdigest();files['trial.json']=raw
   from bound_issue_input import bind
   a=bind(m,key_id='synthetic',seed=bytes(range(32)),kind='vehicle')
   def change(entries):
    h=json.loads(entries['manifest.json']);h.update(schemaVersion=3,issueApprovals=[dict(kind=kind,stableIssueId=stable,admission=a)]);entries['manifest.json']=json.dumps(h).encode()
   p=package([c],tamper=change)
   try:
    if ok:self.assertEqual('vehicle',validate(p)[4][0]['kind'])
    elif kind=='vehicle':
     with self.assertRaises(ValueError):validate(p)
    else:
     from bound_issue_input import verify
     manifests,_,_,_,approvals=validate(p)
     with self.assertRaises(ValueError):verify(manifests[0],approvals[0]['admission'],key_id='synthetic',seed=bytes(range(32)),kind=kind,stable_issue_id=stable)
   finally:shutil.rmtree(p.parent)

if __name__=='__main__':unittest.main()
