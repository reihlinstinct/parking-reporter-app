import unittest,tempfile,subprocess,json,base64,hashlib,io
from pathlib import Path
from audit_legacy_history import Snapshot
from supervised_api_trial import encrypt_record
from bound_issue_input import bind
from issue_key_derivation import identity_key
from report_issue_identity import warning
from issue_history_snapshot import scan
from ci_issue_batch import execute
from test_approved_report import fixture
from test_issue_reservation import Ports

class BatchTests(unittest.TestCase):
 def test_real_snapshot_decode_binding_warning_cas_and_no_replay(self):
  with tempfile.TemporaryDirectory() as root:
   root=Path(root);subprocess.run(['git','init','-q',str(root)],check=True)
   old=fixture(count=1,category='1145')[0];old['report']['plate']='1234567'
   sha=old['originals'][0]['sha256'];out=old['report']['photos'][0]['sha256'];pw=b'synthetic-password';seed=identity_key(pw)
   record=dict(schemaVersion=1,noReplay=True,manifest=old,state='creating')
   (root/'api-trials').mkdir();(root/'api-trials'/f'{sha}.aesgcm').write_bytes(encrypt_record(record,pw))
   (root/'ledger.json').write_text(json.dumps(dict(version=1,reports={},photos={})))
   subprocess.run(['git','-C',str(root),'add','.'],check=True);subprocess.run(['git','-C',str(root),'-c','user.name=Synthetic','-c','user.email=synthetic@example.invalid','commit','-qm','synthetic'],check=True)
   snap=Snapshot(root,subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip())
   p=Ports();p.manifest['originals']=old['originals'];p.manifest['report']['photos']=old['report']['photos']
   a=bind(p.manifest,key_id='synthetic',seed=seed,kind='nonvehicle',stable_issue_id='synthetic-issue')
   approval=dict(kind='nonvehicle',stableIssueId='synthetic-issue',admission=a)
   oids={sha:'a'*40,out:'b'*40};trees=[{k:v[2] for k,v in snap.entries.items()} for _ in range(2)]
   class Response(io.BytesIO):
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
   class Open:
    def open(self,request,timeout):
     body=json.loads(request.data);blob=base64.b64decode(body['content']);oid=hashlib.sha1(b'blob '+str(len(blob)).encode()+b'\0'+blob).hexdigest()
     path=request.full_url.split('/contents/')[1];current=trees[0].get(path)
     if current!=body.get('sha'):raise ValueError('synthetic CAS conflict')
     trees[0][path]=oid
     return Response(json.dumps(dict(content=dict(sha=oid))).encode())
   args=dict(snapshots=[snap,snap],photo_oids=oids,key_id='synthetic',seed=seed,password=pw,token='synthetic',api=p,guard=p.guard,current_trees=lambda:trees,run_id='synthetic',opener=Open())
   result=execute([p.manifest],[approval],**args)
   self.assertEqual('warning',result['outcome']);self.assertNotIn('preflight',p.events)
   state=scan([snap,snap],sha,out,a['issueIdentity'],pw,key_id='synthetic',seed=seed,photo_oids=oids)
   a['acknowledgment']=warning(sha,a['issueIdentity'],a['manifestSha256'],state['snapshot'])
   original_preflight=p.preflight
   preflights=[]
   def strict_preflight(reports):
    self.assertFalse(preflights,'actual bridge only permits one login')
    preflights.append(reports);original_preflight(reports)
   p.preflight=strict_preflight
   second=json.loads(json.dumps(p.manifest));second['report']['reportId']='synthetic-second'
   b=bind(second,key_id='synthetic',seed=seed,kind='nonvehicle',stable_issue_id='synthetic-second')
   state2=scan([snap,snap],sha,out,b['issueIdentity'],pw,key_id='synthetic',seed=seed,photo_oids=oids)
   b['acknowledgment']=warning(sha,b['issueIdentity'],b['manifestSha256'],state2['snapshot'])
   approval2=dict(kind='nonvehicle',stableIssueId='synthetic-second',admission=b)
   result=execute([p.manifest,second],[approval,approval2],**args)
   self.assertEqual('complete',result['outcome']);self.assertEqual(2,p.events.count('create'));self.assertEqual(2,len(preflights[0]))
   with self.assertRaises(ValueError):execute([p.manifest],[approval],**args)
   self.assertEqual(2,p.events.count('create'))

 def test_single_fresh_nonvehicle_photo_files_end_to_end(self):
  # A single fresh nonvehicle photo routes through the single-original controller
  # (ci_issue_controller.run -> issue_reservation.execute) and reaches claim creation
  # and attachment with no prior claim and no acknowledgment. Closes #976.
  with tempfile.TemporaryDirectory() as root:
   root=Path(root);subprocess.run(['git','init','-q',str(root)],check=True)
   (root/'ledger.json').write_text(json.dumps(dict(version=1,reports={},photos={})))
   subprocess.run(['git','-C',str(root),'add','.'],check=True);subprocess.run(['git','-C',str(root),'-c','user.name=Synthetic','-c','user.email=synthetic@example.invalid','commit','-qm','synthetic'],check=True)
   snap=Snapshot(root,subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip())
   pw=b'synthetic-password';seed=identity_key(pw)
   p=Ports();m=p.manifest
   sha=m['originals'][0]['sha256'];out=m['report']['photos'][0]['sha256']
   a=bind(m,key_id='synthetic',seed=seed,kind='nonvehicle',stable_issue_id='synthetic-fresh')
   approval=dict(kind='nonvehicle',stableIssueId='synthetic-fresh',admission=a)
   oids={sha:'a'*40,out:'b'*40};trees=[{k:v[2] for k,v in snap.entries.items()} for _ in range(2)]
   class Response(io.BytesIO):
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
   class Open:
    def open(self,request,timeout):
     body=json.loads(request.data);blob=base64.b64decode(body['content']);oid=hashlib.sha1(b'blob '+str(len(blob)).encode()+b'\0'+blob).hexdigest()
     path=request.full_url.split('/contents/')[1];current=trees[0].get(path)
     if current!=body.get('sha'):raise ValueError('synthetic CAS conflict')
     trees[0][path]=oid
     return Response(json.dumps(dict(content=dict(sha=oid))).encode())
   args=dict(snapshots=[snap,snap],photo_oids=oids,key_id='synthetic',seed=seed,password=pw,token='synthetic',api=p,guard=p.guard,current_trees=lambda:trees,run_id='synthetic',opener=Open())
   result=execute([m],[approval],**args)
   self.assertEqual('complete',result['outcome'])
   self.assertEqual(1,p.events.count('preflight'));self.assertEqual(1,p.events.count('create'));self.assertEqual(1,p.events.count('attach'))
   # The durable issue claim journal was persisted through the CAS fence.
   journal='api-issues/'+a['issueIdentity']+'.aesgcm'
   self.assertIn(journal,trees[0])
   # No replay: the same single-photo batch is refused by the held identity claim.
   with self.assertRaises(ValueError):execute([m],[approval],**args)
   self.assertEqual(1,p.events.count('create'))

if __name__=='__main__':unittest.main()
