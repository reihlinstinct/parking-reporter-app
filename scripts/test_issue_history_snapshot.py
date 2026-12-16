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
   # A fresh original whose hash appears in an unrelated issue journal only as that
   # journal's outgoing photo is an unmatched evidence alias, not a fresh issue: refuse
   # in default mode and in fresh-issue mode alike.
   for extra in ({},dict(allow_unclaimed=True)):
    with self.assertRaisesRegex(ValueError,'authenticated original claim missing: unmatched issue evidence alias'):
     scan([snap,snap],out,out,'f'*64,pw,**dict(args,photo_oids={out:'b'*40},**extra))
 def test_owner_release_lifts_only_named_issue_hold_and_keeps_evidence(self):
  from bound_issue_input import bind
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);subprocess.run(['git','init','-q',str(root)],check=True)
   m=fixture(count=1,category='1280')[0];sha=m['originals'][0]['sha256'];out=m['report']['photos'][0]['sha256']
   seed=bytes(range(32));pw=b'synthetic-password';args=dict(key_id='synthetic',seed=seed,photo_oids={sha:'a'*40,out:'b'*40})
   b=bind(m,key_id='synthetic',seed=seed,kind='nonvehicle',stable_issue_id='synthetic-prior')
   journal=dict(schemaVersion=3,noReplay=True,issue=dict(b,keyId='synthetic',stableIssueId='synthetic-prior'),record=dict(schemaVersion=1,noReplay=True,manifest=m,state='creating'))
   (root/'api-issues').mkdir();(root/'api-issues'/(b['issueIdentity']+'.aesgcm')).write_bytes(encrypt_record(journal,pw))
   (root/'ledger.json').write_text(json.dumps(dict(version=1,reports={},photos={})))
   def snap_now():
    subprocess.run(['git','-C',str(root),'add','.'],check=True)
    subprocess.run(['git','-C',str(root),'-c','user.name=Synthetic','-c','user.email=synthetic@example.invalid','commit','-qm','synthetic'],check=True)
    return Snapshot(root,subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip())
   held=snap_now()
   self.assertTrue(scan([held,held],sha,out,b['issueIdentity'],pw,**args)['sameIssueHeld'])
   other=dict(schemaVersion=1,kind='claim-release',claimSha256='e'*64,runId='synthetic-run')
   (root/'api-issues'/('e'*64+'.release.aesgcm')).write_bytes(encrypt_record(other,pw))
   still_held=snap_now()
   self.assertTrue(scan([still_held,still_held],sha,out,b['issueIdentity'],pw,**args)['sameIssueHeld'])
   release=dict(schemaVersion=1,kind='claim-release',claimSha256=b['issueIdentity'],runId='synthetic-run')
   (root/'api-issues'/(b['issueIdentity']+'.release.aesgcm')).write_bytes(encrypt_record(release,pw))
   lifted=snap_now()
   result=scan([lifted,lifted],sha,out,b['issueIdentity'],pw,**args)
   self.assertFalse(result['sameIssueHeld'])
   self.assertTrue(result['reused'])
   for raw in (b'corrupt',encrypt_record(dict(release,kind='claim-hold'),pw),
               encrypt_record(dict(release,claimSha256='e'*64),pw)):
    (root/'api-issues'/(b['issueIdentity']+'.release.aesgcm')).write_bytes(raw)
    bad=snap_now()
    with self.assertRaises(ValueError):scan([bad,bad],sha,out,b['issueIdentity'],pw,**args)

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


class AcceptedArchiveSnapshotTests(unittest.TestCase):
 def test_actual_tracked_photo_authenticated_pair_and_refusals(self):
  from test_issue_archive_alias import AcceptedArchiveTests
  test=AcceptedArchiveTests();test.setUp();record=test.receipt;report=test.report
  photo=b'synthetic original bytes';sha=hashlib.sha256(photo).hexdigest();record['manifest']['originals'][0]['sha256']=sha;report['photo_sha256']=sha
  out=record['manifest']['report']['photos'][0]['sha256'];pw=b'synthetic-password'
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);subprocess.run(['git','init','-q',str(root)],check=True)
   folder=root/'reports/synthetic';folder.mkdir(parents=True);(folder/'original.png').write_bytes(photo)
   (root/'api-trials').mkdir();(root/'api-trials'/f'{sha}.aesgcm').write_bytes(encrypt_record(record,pw))
   (root/'ledger.json').write_text(json.dumps(dict(version=1,reports={},photos={})))
   (folder/'report.json').write_text(json.dumps(report));(folder/'accepted-claim.json').write_text(json.dumps(record))
   def snapshot():
    subprocess.run(['git','-C',td,'add','.'],check=True)
    subprocess.run(['git','-C',td,'-c','user.name=Synthetic','-c','user.email=synthetic@example.invalid','commit','--allow-empty','-qm','synthetic'],check=True)
    return Snapshot(root,subprocess.check_output(['git','-C',td,'rev-parse','HEAD'],text=True).strip())
   oid=hashlib.sha1(b'blob '+str(len(photo)).encode()+b'\0'+photo).hexdigest()
   def scan_now():
    s=snapshot();return scan([s,s],sha,out,'f'*64,pw,key_id='synthetic',seed=bytes(range(32)),photo_oids={sha:oid,out:'b'*40})
   self.assertFalse(scan_now()['sameIssueHeld'])
   # Authenticated malformed pair is still unresolved through the real scanner.
   import copy
   zero='00000000-0000-0000-0000-000000000000'
   original_record=copy.deepcopy(record);original_report=copy.deepcopy(report)
   for case in [dict(WebCaseIdInCRM='synthetic'),dict(CaseIdInCRM='',WebCaseIdInCRM='synthetic'),
                dict(CaseIdInCRM='   ',WebCaseIdInCRM='synthetic'),dict(CaseIdInCRM=zero,WebCaseIdInCRM=zero)]:
    record['case']=case
    report.update(web_case_id=case.get('WebCaseIdInCRM'),municipal_case_id=case.get('CaseIdInCRM'))
    (root/'api-trials'/f'{sha}.aesgcm').write_bytes(encrypt_record(record,pw))
    (folder/'accepted-claim.json').write_text(json.dumps(record));(folder/'report.json').write_text(json.dumps(report))
    with self.subTest(case=case),self.assertRaisesRegex(ValueError,'accepted archive effect binding differs'):scan_now()
   record['case']=dict(CaseIdInCRM=zero,WebCaseIdInCRM='synthetic-web')
   report.update(web_case_id='synthetic-web',municipal_case_id=zero)
   (root/'api-trials'/f'{sha}.aesgcm').write_bytes(encrypt_record(record,pw))
   (folder/'accepted-claim.json').write_text(json.dumps(record));(folder/'report.json').write_text(json.dumps(report))
   self.assertFalse(scan_now()['sameIssueHeld'])
   record.clear();record.update(original_record);report.clear();report.update(original_report)
   (root/'api-trials'/f'{sha}.aesgcm').write_bytes(encrypt_record(record,pw))
   (folder/'accepted-claim.json').write_text(json.dumps(record));(folder/'report.json').write_text(json.dumps(report))
   (folder/'receipt.json').write_text(json.dumps(record))
   with self.assertRaisesRegex(ValueError,'ambiguous'):scan_now()
   (folder/'receipt.json').unlink();(folder/'unknown.json').write_text(json.dumps(dict(original_sha256=sha)))
   with self.assertRaisesRegex(ValueError,'ancillary archive alias unresolved'):scan_now()
   (folder/'unknown.json').unlink();changed=dict(record,runId='other');(folder/'accepted-claim.json').write_text(json.dumps(changed))
   with self.assertRaisesRegex(ValueError,'not authenticated'):scan_now()
   (folder/'accepted-claim.json').write_text(json.dumps(record));report['photo']='../original.png';(folder/'report.json').write_text(json.dumps(report))
   with self.assertRaisesRegex(ValueError,'photo binding'):scan_now()
   report['photo']='original.png';(folder/'report.json').write_text(json.dumps(report));(folder/'original.png').write_bytes(b'changed')
   with self.assertRaisesRegex(ValueError,'photo binding'):scan_now()

 def test_nested_tracked_photo_authenticated_pair_and_refusals(self):
  from test_issue_archive_alias import NestedAcceptedArchiveTests as AcceptedArchiveTests
  test=AcceptedArchiveTests();test.setUp();record=test.receipt;report=test.report
  photo=b'synthetic original bytes';sha=hashlib.sha256(photo).hexdigest();record['manifest']['originals'][0]['sha256']=sha;report['photo_sha256']=sha;report['originals'][0]['sha256']=sha
  out=record['manifest']['report']['photos'][0]['sha256'];pw=b'synthetic-password'
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);subprocess.run(['git','init','-q',str(root)],check=True)
   folder=root/'reports/synthetic';folder.mkdir(parents=True);(folder/'originals').mkdir();(folder/'originals/photo-1.jpg').write_bytes(photo)
   (root/'api-trials').mkdir();(root/'api-trials'/f'{sha}.aesgcm').write_bytes(encrypt_record(record,pw))
   (root/'ledger.json').write_text(json.dumps(dict(version=1,reports={},photos={})))
   (folder/'report.json').write_text(json.dumps(report));(folder/'accepted-claim.json').write_text(json.dumps(record))
   def snapshot():
    subprocess.run(['git','-C',td,'add','.'],check=True)
    subprocess.run(['git','-C',td,'-c','user.name=Synthetic','-c','user.email=synthetic@example.invalid','commit','--allow-empty','-qm','synthetic'],check=True)
    return Snapshot(root,subprocess.check_output(['git','-C',td,'rev-parse','HEAD'],text=True).strip())
   oid=hashlib.sha1(b'blob '+str(len(photo)).encode()+b'\0'+photo).hexdigest()
   def scan_now():
    s=snapshot();return scan([s,s],sha,out,'f'*64,pw,key_id='synthetic',seed=bytes(range(32)),photo_oids={sha:oid,out:'b'*40})
   self.assertFalse(scan_now()['sameIssueHeld'])
   (folder/'originals/unlisted.jpg').write_bytes(photo)
   with self.assertRaisesRegex(ValueError,'nested archive photo not authenticated'):scan_now()
   (folder/'originals/unlisted.jpg').unlink()
   (folder/'photos').mkdir();(folder/'photos/approved-1.jpg').write_bytes(b'wrong outgoing')
   with self.assertRaisesRegex(ValueError,'nested archive photo not authenticated'):scan_now()
   (folder/'photos/approved-1.jpg').unlink()
   # Authenticated malformed pair is still unresolved through the real scanner.
   import copy
   zero='00000000-0000-0000-0000-000000000000'
   original_record=copy.deepcopy(record);original_report=copy.deepcopy(report)
   for case in [dict(WebCaseIdInCRM='synthetic'),dict(CaseIdInCRM='',WebCaseIdInCRM='synthetic'),
                dict(CaseIdInCRM='   ',WebCaseIdInCRM='synthetic'),dict(CaseIdInCRM=zero,WebCaseIdInCRM=zero)]:
    record['case']=case
    report.update(web_case_id=case.get('WebCaseIdInCRM'),municipal_case_id=case.get('CaseIdInCRM'))
    (root/'api-trials'/f'{sha}.aesgcm').write_bytes(encrypt_record(record,pw))
    (folder/'accepted-claim.json').write_text(json.dumps(record));(folder/'report.json').write_text(json.dumps(report))
    with self.subTest(case=case),self.assertRaisesRegex(ValueError,'accepted archive effect binding differs'):scan_now()
   record['case']=dict(CaseIdInCRM=zero,WebCaseIdInCRM='synthetic-web')
   report.update(web_case_id='synthetic-web',municipal_case_id=zero)
   (root/'api-trials'/f'{sha}.aesgcm').write_bytes(encrypt_record(record,pw))
   (folder/'accepted-claim.json').write_text(json.dumps(record));(folder/'report.json').write_text(json.dumps(report))
   self.assertFalse(scan_now()['sameIssueHeld'])
   record.clear();record.update(original_record);report.clear();report.update(original_report)
   (root/'api-trials'/f'{sha}.aesgcm').write_bytes(encrypt_record(record,pw))
   (folder/'accepted-claim.json').write_text(json.dumps(record));(folder/'report.json').write_text(json.dumps(report))
   (folder/'receipt.json').write_text(json.dumps(record))
   with self.assertRaisesRegex(ValueError,'ambiguous'):scan_now()
   (folder/'receipt.json').unlink();(folder/'unknown.json').write_text(json.dumps(dict(original_sha256=sha)))
   with self.assertRaisesRegex(ValueError,'ancillary archive alias unresolved'):scan_now()
   (folder/'unknown.json').unlink();changed=dict(record,runId='other');(folder/'accepted-claim.json').write_text(json.dumps(changed))
   with self.assertRaisesRegex(ValueError,'not authenticated'):scan_now()
   (folder/'accepted-claim.json').write_text(json.dumps(record));report['photo']='../original.png';(folder/'report.json').write_text(json.dumps(report))
   with self.assertRaisesRegex(ValueError,'binding'):scan_now()
   report['photo']='originals/photo-1.jpg';(folder/'report.json').write_text(json.dumps(report));(folder/'originals/photo-1.jpg').write_bytes(b'changed')
   with self.assertRaisesRegex(ValueError,'binding'):scan_now()

if __name__=='__main__':unittest.main()
