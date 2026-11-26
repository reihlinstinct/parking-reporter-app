import unittest,tempfile,subprocess,json,hashlib
from pathlib import Path
from audit_legacy_history import Snapshot
from issue_history_snapshot import scan
from supervised_api_trial import encrypt_record
from test_approved_report import fixture

class SnapshotTests(unittest.TestCase):
 def test_issue_only_history_binds_original_and_keeps_same_issue_held(self):
  from bound_issue_input import bind
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);subprocess.run(['git','init','-q',str(root)],check=True)
   m=fixture(count=1,category='1280')[0];sha=m['originals'][0]['sha256'];out=m['report']['photos'][0]['sha256']
   seed=bytes(range(32));pw=b'synthetic-password';args=dict(key_id='synthetic',seed=seed,photo_oids={sha:'a'*40,out:'b'*40})
   b=bind(m,key_id='synthetic',seed=seed,kind='nonvehicle',stable_issue_id='synthetic-prior')
   journal=dict(schemaVersion=3,noReplay=True,issue=dict(b,keyId='synthetic',stableIssueId='synthetic-prior'),record=dict(schemaVersion=1,noReplay=True,manifest=m,state='creating'))
   (root/'api-issues').mkdir();(root/'api-issues'/(b['issueIdentity']+'.aesgcm')).write_bytes(encrypt_record(journal,pw))
   (root/'ledger.json').write_text(json.dumps(dict(version=1,reports={},photos={})))
   subprocess.run(['git','-C',str(root),'add','.'],check=True)
   subprocess.run(['git','-C',str(root),'-c','user.name=Synthetic','-c','user.email=synthetic@example.invalid','commit','-qm','synthetic'],check=True)
   snap=Snapshot(root,subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip())
   self.assertFalse(scan([snap,snap],sha,out,'f'*64,pw,**args)['sameIssueHeld'])
   self.assertTrue(scan([snap,snap],sha,out,b['issueIdentity'],pw,**args)['sameIssueHeld'])
   unrelated='c'*64
   with self.assertRaisesRegex(ValueError,'authenticated original claim missing'):
    scan([snap,snap],unrelated,out,'f'*64,pw,**dict(args,photo_oids={unrelated:'c'*40,out:'b'*40}))
 def test_complete_pair_and_unknown_alias_refuses(self):
  with tempfile.TemporaryDirectory() as root:
   root=Path(root);subprocess.run(['git','init','-q',str(root)],check=True)
   def commit():
    subprocess.run(['git','-C',str(root),'add','.'],check=True)
    subprocess.run(['git','-C',str(root),'-c','user.name=Synthetic','-c','user.email=synthetic@example.invalid','commit','-qm','synthetic'],check=True)
    return Snapshot(root,subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip())
   m=fixture(count=1,category='1145')[0];m['report']['plate']='1234567';sha=m['originals'][0]['sha256'];out=m['report']['photos'][0]['sha256'];pw=b'synthetic-password'
   receipt=dict(schemaVersion=1,noReplay=True,manifest=m,state='complete',photosAttached=True,case=dict(WebCaseIdInCRM='synthetic'))
   report=dict(original_sha256=sha,plate='1234567',municipal_subject=dict(code=1145),approved_description=m['report']['text'],status='submitted',submission=dict(status='accepted_photo_attached',case=receipt['case'],photo_attached=True))
   (root/'api-trials').mkdir();(root/'api-trials'/f'{sha}.aesgcm').write_bytes(encrypt_record(receipt,pw));folder=root/'reports/synthetic';folder.mkdir(parents=True)
   (folder/'report.json').write_text(json.dumps(report));(folder/'receipt.json').write_text(json.dumps(receipt));(root/'ledger.json').write_text(json.dumps(dict(version=1,reports={},photos={})))
   snap=commit();args=dict(key_id='synthetic',seed=bytes(range(32)),photo_oids={sha:'a'*40,out:'b'*40})
   result=scan([snap,snap],sha,out,'f'*64,pw,**args);self.assertTrue(result['reused']);self.assertFalse(result['sameIssueHeld'])
   from bound_issue_input import bind
   current=fixture(count=1,category='1280')[0]
   current['originals']=m['originals'];current['report']['photos']=m['report']['photos']
   binding=bind(current,key_id='synthetic',seed=bytes(range(32)),kind='nonvehicle',stable_issue_id='synthetic-issue')
   journal=dict(schemaVersion=3,noReplay=True,issue=dict(binding,stableIssueId='synthetic-issue',keyId='synthetic'),
                record=dict(schemaVersion=1,noReplay=True,manifest=current,state='creating'))
   (root/'api-issues').mkdir();(root/'api-issues'/(binding['issueIdentity']+'.aesgcm')).write_bytes(encrypt_record(journal,pw))
   with_issue=commit()
   self.assertTrue(scan([with_issue,with_issue],sha,out,binding['issueIdentity'],pw,**args)['sameIssueHeld'])
   self.assertFalse(scan([with_issue,with_issue],sha,out,'f'*64,pw,**args)['sameIssueHeld'])
   journal['issue']['stableIssueId']='other'
   (root/'api-issues'/(binding['issueIdentity']+'.aesgcm')).write_bytes(encrypt_record(journal,pw))
   corrupt_binding=commit()
   with self.assertRaises(ValueError):scan([corrupt_binding,corrupt_binding],sha,out,'f'*64,pw,**args)
   (folder/'unknown.json').write_text(json.dumps(dict(original_sha256=sha)))
   changed=commit()
   with self.assertRaises(ValueError):scan([changed,changed],sha,out,'f'*64,pw,**args)

if __name__=='__main__':unittest.main()
