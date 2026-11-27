"""Actual worker main, real package/staging/history/controller/CAS, synthetic external ports."""
import unittest,tempfile,subprocess,json,hashlib,base64,io,os,zipfile,copy
from pathlib import Path
from unittest.mock import patch
from contextlib import redirect_stdout
from audit_legacy_history import Snapshot
from supervised_api_trial import encrypt_record
from issue_key_derivation import identity_key
from issue_history_snapshot import scan
from bound_issue_input import bind
from report_issue_identity import warning
from test_approved_report_batch import case
import approved_batch_worker as worker

class EntryTests(unittest.TestCase):
 def test_actual_worker_second_attachment_uncertainty_preserves_durable_issue_receipt(self):
  self.exercise('multi-fail')
 def test_actual_worker_multi_original_issue_prepares_once_and_attaches_all(self):
  self.exercise('multi')
 def test_actual_worker_two_shared_issues_prepare_once_exact_receipts(self):
  self.exercise('legacy')
 def test_prior_issue_only_requires_exact_warning_then_two_receipts(self):
  self.exercise('issue-only')
 def test_archive_extra_authenticated_photo_fetched_before_scanning(self):
  self.exercise('extra-photo')
 def exercise(self,mode):
  carrier=mode.startswith('carrier-')
  if carrier:mode=mode.removeprefix('carrier-')
  old_umask=os.umask(0o077)
  self.addCleanup(os.umask,old_umask)
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);repo=root/'history';repo.mkdir();subprocess.run(['git','init','-q',str(repo)],check=True)
   m,pin,files=case(1,'1280',2 if mode.startswith('multi') else 1);old=copy.deepcopy(m);
   if mode.startswith('multi'):
    old['originals']=old['originals'][:1];old['report']['photos']=old['report']['photos'][:1]
   old['report'].update(subjectCode='1145',plate='1234567')
   sha=pin['originalSha256'];out=pin['outgoingSha256'];pw=b'synthetic-password';seed=identity_key(pw)
   record=dict(schemaVersion=1,noReplay=True,manifest=old,state='creating')
   if mode=='issue-only':
    binding=bind(m,key_id='ci-issue-v1',seed=seed,kind='nonvehicle',stable_issue_id='synthetic-prior')
    prior=dict(schemaVersion=3,noReplay=True,issue=dict(binding,keyId='ci-issue-v1',stableIssueId='synthetic-prior'),
               record=dict(schemaVersion=1,noReplay=True,manifest=m,state='creating'))
    (repo/'api-issues').mkdir();(repo/'api-issues'/(binding['issueIdentity']+'.aesgcm')).write_bytes(encrypt_record(prior,pw))
   else:
    if mode=='extra-photo':
     extra=b'\xff\xd8synthetic-extra-original'
     old['originals'].append(dict(path='originals/photo-2.jpg',sha256=hashlib.sha256(extra).hexdigest()))
     old['report']['photos'].append(dict(path='photos/approved-2.jpg',sha256=hashlib.sha256(extra).hexdigest()))
     record.update(state='complete',photosAttached=True,case=dict(WebCaseIdInCRM='synthetic-prior'))
     folder=repo/'reports/synthetic';folder.mkdir(parents=True)
     report=dict(original_sha256=sha,plate='1234567',municipal_subject=dict(code=1145),approved_description=old['report']['text'],status='submitted',submission=dict(status='accepted_photo_attached',case=record['case'],photo_attached=True))
     (folder/'report.json').write_text(json.dumps(report));(folder/'receipt.json').write_text(json.dumps(record))
     (folder/'extra.jpg').write_bytes(extra)
    (repo/'api-trials').mkdir();(repo/'api-trials'/f'{sha}.aesgcm').write_bytes(encrypt_record(record,pw))
   (repo/'ledger.json').write_text(json.dumps(dict(version=1,reports={},photos={})))
   subprocess.run(['git','-C',str(repo),'add','.'],check=True);subprocess.run(['git','-C',str(repo),'-c','user.name=Synthetic','-c','user.email=synthetic@example.invalid','commit','-qm','synthetic'],check=True)
   snap=Snapshot(repo,subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip())
   oids={hashlib.sha256(data).hexdigest():hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest() for name,data in files.items() if name.startswith(('originals/','photos/'))}
   manifests=[m,copy.deepcopy(m)];manifests[1]['report']['reportId']='synthetic-second'
   if carrier:manifests=manifests[:1]
   approvals=[];pins=[];entries={}
   for i,manifest in enumerate(manifests):
    a=bind(manifest,key_id='ci-issue-v1',seed=seed,kind='nonvehicle',stable_issue_id=f'synthetic-{i}')
    from multi_original_issue import scan_manifest
    state=scan_manifest(manifest,dict(kind='nonvehicle',stableIssueId=f'synthetic-{i}',admission=a),snapshots=[snap,snap],photo_oids=oids,key_id='ci-issue-v1',seed=seed,password=pw)
    self.assertTrue(state['reused']);self.assertFalse(state['sameIssueHeld'])
    from report_issue_identity import admit
    choice=admit(kind='nonvehicle',original_sha=sha,identity=a['issueIdentity'],manifest_sha=a['manifestSha256'],evidence_snapshot=state['snapshot'],evidence_reused=True,same_issue_held=False,acknowledgment=None)
    self.assertFalse(choice['mayReserve'])
    a['acknowledgment']=warning(sha,a['issueIdentity'],a['manifestSha256'],state['snapshot'])
    self.assertEqual(choice['warning'],a['acknowledgment'])
    self.assertFalse(admit(kind='nonvehicle',original_sha=sha,identity=a['issueIdentity'],manifest_sha=a['manifestSha256'],evidence_snapshot=state['snapshot'],evidence_reused=True,same_issue_held=False,acknowledgment=dict(a['acknowledgment'],evidenceSnapshot='f'*64))['mayReserve'])
    approvals.append(dict(kind='nonvehicle',stableIssueId=f'synthetic-{i}',admission=a))
    raw=json.dumps(manifest).encode();pins.append(dict(pin,trialSha256=hashlib.sha256(raw).hexdigest()))
    for name,data in dict(files,**{'trial.json':raw}).items():entries[f'cases/{i:03d}/{name}']=data
   entries['manifest.json']=json.dumps(dict(schemaVersion=3,cases=pins,issueApprovals=approvals)).encode()
   package=root/'input.zip'
   with zipfile.ZipFile(package,'w') as z:
    for name,data in entries.items():z.writestr(name,data)
   durable=[]
   work=root/'private';trees=[{p:e[2] for p,e in snap.entries.items()} for _ in range(2)];events=[]
   class Response(io.BytesIO):
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
   class Open:
    def open(self,request,timeout):
     body=json.loads(request.data);blob=base64.b64decode(body['content']);oid=hashlib.sha1(b'blob '+str(len(blob)).encode()+b'\0'+blob).hexdigest();path=request.full_url.split('/contents/')[1]
     if trees[0].get(path)!=body.get('sha'):raise ValueError('synthetic CAS')
     trees[0][path]=oid;durable.append(blob);return Response(json.dumps(dict(content=dict(sha=oid))).encode())
   from issue_claim_store import IssueClaim as RealClaim
   def claim(*args,**kwargs):return RealClaim(*args,**dict(kwargs,opener=Open()))
   class Api:
    def __init__(self,*args):self.prepared=None;self.next=0
    def preflight(self,reports):
     assert self.prepared is None;self.prepared=copy.deepcopy(reports);events.append('preflight')
     for report in reports:
      for photo in report['photos']:
       assert (work/'reports'/report['reportId']/photo['path']).read_bytes()==files[photo['path']]
    def create(self,report):
     assert report==self.prepared[self.next];self.next+=1;events.append('create')
     return dict(CaseIdInCRM='00000000-0000-0000-0000-000000000000',WebCaseIdInCRM=f'synthetic-{self.next}')
    def attach(self,*args):
     events.append('attach')
     if mode=='multi-fail' and events.count('attach')==2:raise ValueError('synthetic second attachment uncertain')
     return True
    def close(self):events.append('close')
   real_path=Path
   def path(value):return work if value=='/tmp/approved-case-batch' else real_path(value)
   def stage(destination,*args,**kwargs):destination.write_bytes(b'synthetic-encrypted-input')
   real_run=subprocess.run
   def command(args,**kwargs):
    if args[0]=='git':
     if 'fetch' in args:
      args=[str(repo) if x=='https://github.com/reihlinstinct/parking-reports.git' else x for x in args]
     return real_run(args,**kwargs)

    assert args[0]=='openssl';(work/'input.zip').write_bytes(package.read_bytes())
   real_history=worker.history_snapshot
   tree=dict(truncated=False,tree=[dict(path=p,mode=e[0],type=e[1],sha=e[2],size=e[3]) for p,e in snap.entries.items()])
   class HistoryOpen:
    def open(self,*args,**kwargs):return Response(json.dumps(tree).encode())
   def history(*args):
    with patch.object(worker.urllib.request,'build_opener',return_value=HistoryOpen()):
     return real_history(*args)
   env=dict(TRIAL_DATA_KEY=pw.decode(),BATCH_PRIVATE_CONTENTS_TOKEN='synthetic',BATCH_CONFIRM='FILE_APPROVED_ISSUE_BATCH_ONCE',APPROVED_BATCH_ROUTE_ENABLED='APPROVED_BATCH_V1',GITHUB_RUN_ID='synthetic')
   with patch.dict(os.environ,env,clear=True),patch.object(worker.sys,'argv',['worker']),patch.object(worker,'Path',side_effect=path),patch.object(worker,'source_guard'),patch.object(worker,'take_bridge_identity',return_value={}),patch('fetch_live_batch.stage',side_effect=stage),patch.object(worker.subprocess,'run',side_effect=command),patch.object(worker,'private_heads',return_value=[snap.commit,snap.commit]),patch.object(worker,'history_snapshot',side_effect=history),patch.object(worker,'private_trees',return_value=trees),patch('trial.l2tp.verify_municipal_routes'),patch('live_batch_hybrid.BridgeAdapter',Api),patch('ci_issue_batch.IssueClaim',side_effect=claim),patch('pathlib.Path.read_text',return_value='synthetic-classpath'),redirect_stdout(io.StringIO()):
    if carrier:
     from submission_issue_carrier import issue_package_check
     result_code=worker.main(source_check=worker.source_guard,issue_package_check=issue_package_check)
     self.assertEqual(1 if mode=='multi-fail' else 0,result_code)
    elif mode=='multi-fail':
     self.assertEqual(1,worker.main())
    else:self.assertEqual(0,worker.main())
   from approved_batch_history import decrypt_claim
   result=json.loads(decrypt_claim((work/'result.json.enc').read_bytes(),pw))
   if mode=='multi-fail':
    from ci_issue_batch import IssueClaim
    self.assertEqual(['preflight','create','attach','attach','close'],events)
    self.assertEqual([],result['reports'])
    # The returned result cannot claim completion. The real encrypted durable
    # journal writes, captured through CAS below, preserve the accepted case.
    self.assertTrue(durable)
    journal=json.loads(decrypt_claim(durable[-1],pw))['record']
    self.assertEqual('attaching',journal['state']);self.assertEqual('attached',journal['photos'][0]['state'])
    self.assertEqual('synthetic-1',journal['case']['WebCaseIdInCRM'])
    return
   if carrier:
    self.assertEqual(1,len(result['reports']));self.assertEqual(['preflight','create','attach','attach','close'],events);return
   self.assertEqual(2,len(result['reports']));self.assertTrue(all(r['state']=='complete' for r in result['reports']))
   self.assertEqual(['preflight','create','attach','attach','create','attach','attach','close'] if mode=='multi' else ['preflight','create','attach','create','attach','close'],events)

if __name__=='__main__':unittest.main()
