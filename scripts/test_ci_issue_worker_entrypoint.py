"""Actual worker main, real package/staging/history/controller/CAS, synthetic external ports."""
import unittest,tempfile,subprocess,json,hashlib,base64,io,os,sys,zipfile,copy
from pathlib import Path
from unittest.mock import patch
from contextlib import redirect_stdout
# The worker adds the repository root itself at run time; patch('trial.l2tp...') resolves it earlier.
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from audit_legacy_history import Snapshot
from supervised_api_trial import encrypt_record
from issue_key_derivation import identity_key
from issue_history_snapshot import scan
from bound_issue_input import bind
from report_issue_identity import warning
from test_approved_report_batch import case
import approved_batch_worker as worker

class EntryTests(unittest.TestCase):
 def test_actual_worker_exact_recovery_and_unacknowledged_recovery(self):
  for mode in ('recover','recover-bad-ack'):
   with self.subTest(mode=mode):self.exercise(mode)
 def test_actual_worker_second_attachment_uncertainty_preserves_durable_issue_receipt(self):
  self.exercise('multi-fail')
 def test_actual_worker_vehicle_after_completed_two_photo_streetlight(self):
  for mode in ('streetlight','streetlight-secondary'):
   with self.subTest(mode=mode):self.exercise(mode)
 def test_actual_worker_vehicle_after_uncertain_streetlight_never_creates(self):
  self.exercise('streetlight-uncertain')
 def test_actual_worker_vehicle_without_exact_streetlight_archive_never_creates(self):
  for case in ('streetlight-absent-archive','streetlight-wrong-receipt','streetlight-wrong-photo','streetlight-absent-sibling-photo'):
   with self.subTest(case=case):self.exercise(case)
 def test_actual_worker_multi_original_issue_prepares_once_and_attaches_all(self):
  self.exercise('multi')
 def test_actual_worker_two_shared_issues_prepare_once_exact_receipts(self):
  self.exercise('legacy')
 def test_prior_issue_only_requires_exact_warning_then_two_receipts(self):
  self.exercise('issue-only')
 def test_archive_extra_authenticated_photo_fetched_before_scanning(self):
  self.exercise('extra-photo')
 def test_actual_worker_mixed_vehicle_and_plateless_same_original(self):
  self.exercise('mixed')
 def test_actual_worker_fresh_mixed_requires_conscious_same_batch_reuse(self):
  self.exercise('mixed-fresh')
 def test_mixed_without_ack_has_no_reservation_or_municipal_effect(self):
  self.exercise('mixed-noack')
 def test_mixed_later_reservation_conflict_prevents_first_create(self):
  self.exercise('mixed-cas-conflict')
 def test_mixed_second_create_uncertain_preserves_first_receipt_and_holds(self):
  self.exercise('mixed-create-failure')
 def test_effect_diagnostics_guard_receipt_validation_and_persistence(self):
  for mode in ('mixed-presend-guard','mixed-ack-invalid','mixed-ack-persist'):
   with self.subTest(mode=mode):self.exercise(mode)
 def test_history_moved_while_scanning_stops_before_bridge_or_reservation(self):
  self.exercise('history-moved')
 def test_legacy_ack_without_preselected_path_never_reserves(self):
  # The cause is an acknowledgment digest mismatch: the legacy acknowledgment carries no
  # approved transport path, so the rescan digest cannot match it. This is not a separate
  # legacy-format rejection, and the test asserts that exact refusal (#1111).
  self.exercise('transport-old-ack')
 def test_wrong_ciphertext_digest_never_reserves(self):
  self.exercise('transport-wrong-digest')
 def test_transport_with_extra_archive_change_never_reserves(self):
  self.exercise('transport-extra-change')
 def test_scoped_ack_survives_only_the_exact_carrier_commit(self):
  self.exercise('mixed-transport-exact')
 def test_scoped_worker_rejects_detached_carrier_before_any_case_effect(self):
  # A readable detached carrier is not a substitute for the approved child of the archive head:
  # verified_ack_source refuses it with 'additional archive changes after transport' (#1111).
  self.exercise('transport-detached')
 def test_scoped_worker_rejects_ledger_move_before_any_case_effect(self):
  # The worker refuses because the rescan digest no longer matches the approved acknowledgment
  # once the ledger head moved, so the transport proof is never entered at all; the named
  # ledger-revision branch cannot fire on this path (#1111).
  self.exercise('transport-ledger-moved')
 def exercise(self,mode):
  old_umask=os.umask(0o077)
  self.addCleanup(os.umask,old_umask)
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);repo=root/'history';repo.mkdir();subprocess.run(['git','init','-q',str(repo)],check=True)
   blocked_streetlight=mode in {'streetlight-uncertain','streetlight-absent-archive','streetlight-wrong-receipt','streetlight-wrong-photo','streetlight-absent-sibling-photo'}
   m,pin,files=case(1,'1280',2 if mode.startswith('multi') else 1);old=copy.deepcopy(m);
   if mode.startswith('multi'):
    old['originals']=old['originals'][:1];old['report']['photos']=old['report']['photos'][:1]
   old['report'].update(subjectCode='1145',plate='1234567')
   if mode=='streetlight-secondary':
    _,_,prior_files=case(1,'1330',2)
    for group,first,second in ((m['originals'],'originals/photo-1.jpg','originals/photo-2.jpg'),
                              (m['report']['photos'],'photos/approved-1.jpg','photos/approved-2.jpg')):
     files[first]=prior_files[second]
     group[0]['sha256']=hashlib.sha256(files[first]).hexdigest()
    pin.update(originalSha256=m['originals'][0]['sha256'],outgoingSha256=m['report']['photos'][0]['sha256'])
   sha=pin['originalSha256'];out=pin['outgoingSha256'];pw=b'synthetic-password';seed=identity_key(pw)
   record=dict(schemaVersion=1,noReplay=True,manifest=old,state='creating')
   if mode.startswith('streetlight'):
    prior,_,prior_files=case(1,'1330',2)
    record.update(manifest=prior,state='attaching' if mode=='streetlight-uncertain' else 'complete',
       municipalCreateAccepted=True,photosAttached=mode!='streetlight-uncertain',
       case=dict(CaseIdInCRM='synthetic-crm',WebCaseIdInCRM='synthetic-web'),
       photos=[dict(sha256=p['sha256'],state='attached') for p in prior['report']['photos']])
    (repo/'api-trials').mkdir()
    folder=repo/'reports/synthetic-streetlight';folder.mkdir(parents=True)
    r=prior['report']
    archive=dict(schema_version=1,id='synthetic-streetlight',status='filed_photos_attached',
        photo=prior['originals'][0]['path'],plate=None,photos=r['photos'],originals=prior['originals'],
        photo_sha256=prior['originals'][0]['sha256'],outgoing_sha256=r['photos'][0]['sha256'],
        subject_code=r['subjectCode'],approved_description=r['text'],
        address=dict(street='',house_number='',location_description=r['locationDescription']),
        noReplay=True,municipalCreateAccepted=True,photosAttached=True,run_url='https://github.com/reihlinstinct/parking-reporter-app/actions/runs/synthetic-prior',
        web_case_id='synthetic-web',municipal_case_id='synthetic-crm')
    record['runId']='synthetic-prior'
    for original in prior['originals']:
     (repo/'api-trials'/(original['sha256']+'.aesgcm')).write_bytes(encrypt_record(record,pw))
    (folder/'report.json').write_text(json.dumps(archive))
    (folder/'accepted-claim.json').write_text(json.dumps(record))
    for evidence in prior['originals']+r['photos']:
     path=folder/evidence['path'];path.parent.mkdir(exist_ok=True)
     path.write_bytes(prior_files[evidence['path']])
    if mode=='streetlight-absent-archive':
     for path in folder.rglob('*'):
      if path.is_file():path.unlink()
    if mode=='streetlight-wrong-receipt':
     (folder/'accepted-claim.json').write_text(json.dumps(dict(record,runId='synthetic-unmatched')))
    if mode=='streetlight-wrong-photo':
     (folder/prior['originals'][0]['path']).write_bytes(b'synthetic mismatched archive bytes')
    if mode=='streetlight-absent-sibling-photo':
     (folder/prior['originals'][1]['path']).unlink()
   elif mode=='issue-only':
    binding=bind(m,key_id='ci-issue-v1',seed=seed,kind='nonvehicle',stable_issue_id='synthetic-prior')
    prior=dict(schemaVersion=3,noReplay=True,issue=dict(binding,keyId='ci-issue-v1',stableIssueId='synthetic-prior'),
               record=dict(schemaVersion=1,noReplay=True,manifest=m,state='creating'))
    (repo/'api-issues').mkdir();(repo/'api-issues'/(binding['issueIdentity']+'.aesgcm')).write_bytes(encrypt_record(prior,pw))
   elif mode.startswith('recover'):
    binding=bind(m,key_id='ci-issue-v1',seed=seed,kind='nonvehicle',stable_issue_id='synthetic-0')
    target='api-issues/'+binding['issueIdentity']+'.aesgcm'
    prior=dict(schemaVersion=3,noReplay=True,issue=dict(binding,keyId='ci-issue-v1',stableIssueId='synthetic-0'),
      record=dict(schemaVersion=1,noReplay=True,manifest=m,state='creating',runId='501',
        photos=[dict(sha256=p['sha256'],state='pending') for p in m['report']['photos']]))
    (repo/'api-issues').mkdir();(repo/target).write_bytes(encrypt_record(prior,pw))
   elif mode!='mixed-fresh':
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
   if mode.startswith(('streetlight','recover')): manifests=manifests[:1]
   if mode.startswith(('mixed','streetlight')):
    manifests[0]['report'].update(subjectCode='1145',plate='7654321',plateClass='regular')
   transport_path='batches/synthetic-entrypoint/input.zip.enc'
   transport_bytes=b'synthetic-encrypted-input'
   approvals=[];pins=[];entries={}
   for i,manifest in enumerate(manifests):
    kind='vehicle' if mode.startswith(('mixed','streetlight')) and i==0 else 'nonvehicle'
    stable=None if kind=='vehicle' else f'synthetic-{i}'
    a=bind(manifest,key_id='ci-issue-v1',seed=seed,kind=kind,stable_issue_id=stable)
    from multi_original_issue import scan_manifest
    if mode.startswith('recover'):
     state=dict(reused=True,sameIssueHeld=True,snapshot='e'*64)
    elif blocked_streetlight:
     with self.assertRaisesRegex(ValueError,'(?:unresolved|not authenticated|binding differs|canonical streetlight archive)'):
      scan_manifest(manifest,dict(kind=kind,stableIssueId=stable,admission=a),snapshots=[snap,snap],photo_oids=oids,key_id='ci-issue-v1',seed=seed,password=pw,allow_unclaimed=True)
     state={'reused':True,'sameIssueHeld':False,'snapshot':'e'*64}  # Only the actual worker may reject this fixture.
    else:
     state=scan_manifest(manifest,dict(kind=kind,stableIssueId=stable,admission=a),snapshots=[snap,snap],photo_oids=oids,key_id='ci-issue-v1',seed=seed,password=pw,allow_unclaimed=True,
         transport_path=transport_path if kind=='nonvehicle' and mode!='transport-old-ack' else None)
    self.assertEqual(mode!='mixed-fresh',state['reused']);self.assertEqual(mode.startswith('recover'),state['sameIssueHeld'])
    from report_issue_identity import admit
    choice=admit(kind='nonvehicle',original_sha=sha,identity=a['issueIdentity'],manifest_sha=a['manifestSha256'],evidence_snapshot=state['snapshot'],evidence_reused=True,same_issue_held=False,acknowledgment=None)
    # Issue #1156: a non-vehicle reuse warns and still reserves; the binding cannot be
    # computed before the run, so the acknowledgment is optional and a wrong one is refused.
    self.assertTrue(choice['mayReserve']);self.assertEqual('warning',choice['outcome'])
    if kind=='nonvehicle' and not mode.startswith('recover'):
     a['acknowledgment']=warning(sha,a['issueIdentity'],a['manifestSha256'],state['snapshot'])
     self.assertEqual(choice['warning'],a['acknowledgment'])
    self.assertFalse(admit(kind='nonvehicle',original_sha=sha,identity=a['issueIdentity'],manifest_sha=a['manifestSha256'],evidence_snapshot=state['snapshot'],evidence_reused=True,same_issue_held=False,acknowledgment=dict(warning(sha,a['issueIdentity'],a['manifestSha256'],state['snapshot']),evidenceSnapshot='f'*64))['mayReserve'])
    approvals.append(dict(kind=kind,stableIssueId=stable,admission=a))
    raw=json.dumps(manifest).encode();pins.append(dict(pin,trialSha256=hashlib.sha256(raw).hexdigest()))
    for name,data in dict(files,**{'trial.json':raw}).items():entries[f'cases/{i:03d}/{name}']=data
   if mode=='mixed-noack':approvals[1]['admission'].pop('acknowledgment')
   head=dict(schemaVersion=3,cases=pins,issueApprovals=approvals)
   if mode.startswith('recover'):
    head['recovery']=dict(heldBlob=snap.entries[target][2],heldRunId='501',
     nonIntake='OWNER_ATTESTS_CONFIRMED_NON_INTAKE',evidenceSha256='e'*64)
   entries['manifest.json']=json.dumps(head).encode()
   package=root/'input.zip'
   with zipfile.ZipFile(package,'w') as z:
    for name,data in entries.items():z.writestr(name,data)
   upload_target=repo/transport_path;upload_target.parent.mkdir(parents=True);upload_target.write_bytes(transport_bytes)
   if mode=='transport-extra-change': (repo/'unrelated.txt').write_text('synthetic unrelated archive change')
   subprocess.run(['git','-C',str(repo),'add','.'],check=True)
   subprocess.run(['git','-C',str(repo),'-c','user.name=Synthetic','-c','user.email=synthetic@example.invalid','commit','-qm','transport'],check=True)
   transported=Snapshot(repo,subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip())
   archive_live=snap if mode=='transport-detached' else transported
   ledger_live=transported if mode=='transport-ledger-moved' else snap
   durable=[];writes=[];private_marker='synthetic private error contents'
   from approved_batch_history import decrypt_claim
   work=root/'private';trees=[{p:e[2] for p,e in source.entries.items()} for source in (archive_live,ledger_live)];events=[];written={}
   if mode.startswith('recover'):trees[1].pop(target)
   class Response(io.BytesIO):
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
   class Open:
    def open(self,request,timeout):
     body=json.loads(request.data);blob=base64.b64decode(body['content']);oid=hashlib.sha1(b'blob '+str(len(blob)).encode()+b'\0'+blob).hexdigest();path=request.full_url.split('/contents/')[1]
     stage=json.loads(decrypt_claim(blob,pw))['record']['state']
     writes.append(stage)
     if mode=='mixed-cas-conflict' and path.endswith(approvals[1]['admission']['issueIdentity']+'.aesgcm'):raise ValueError(private_marker)
     if mode=='mixed-ack-persist' and stage=='created':raise OSError(private_marker)
     if trees[0].get(path)!=body.get('sha'):raise ValueError('synthetic CAS')
     trees[0][path]=oid;durable.append(blob)
     if path.startswith('api-issues/'):written[path]=blob
     return Response(json.dumps(dict(content=dict(sha='f'*40 if mode=='recover-bad-ack' else oid))).encode())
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
     assert len([p for p in trees[0] if p.startswith('api-issues/')]) >= len(manifests)
     assert report==self.prepared[self.next];self.next+=1;events.append('create')
     if mode=='mixed-create-failure' and self.next==2:raise ValueError(private_marker)
     if mode=='mixed-ack-invalid':return {'private':private_marker}
     return dict(CaseIdInCRM='00000000-0000-0000-0000-000000000000',WebCaseIdInCRM=f'synthetic-{self.next}')
    def attach(self,*args):
     events.append('attach')
     if mode=='multi-fail' and events.count('attach')==2:raise ValueError('synthetic second attachment uncertain')
     return True
    def close(self):events.append('close')
   real_path=Path
   def path(value):return work if value=='/tmp/approved-case-batch' else real_path(value)
   staged=[]
   def stage(destination,*args,**kwargs):staged.append(Path(destination));destination.write_bytes(transport_bytes)
   # Record whether the transport proof was entered and, if it refused, its constant message.
   # The staging call is made once on every run that reaches the fetch, so it cannot prove
   # which check refused; this spy is what ties the refusal to its cause (#1111 review).
   ack_proof=[]
   real_ack_source=worker.verified_ack_source
   def ack_source(*args,**kwargs):
    ack_proof.append('entered')
    try:return real_ack_source(*args,**kwargs)
    except Exception as error:
     ack_proof.append(str(error));raise
   real_run=subprocess.run
   def command(args,**kwargs):
    if args[0]=='git':
     if 'fetch' in args:
      args=[str(repo) if x=='https://github.com/reihlinstinct/parking-reports.git' else x for x in args]
     return real_run(args,**kwargs)

    assert args[0]=='openssl';(work/'input.zip').write_bytes(package.read_bytes())
   def tree(source):
    return dict(truncated=False,tree=[dict(path=p,mode=e[0],type=e[1],sha=e[2],size=e[3]) for p,e in source.entries.items()])
   class HistoryOpen:
    def open(self,request,timeout):
     prefix='https://api.github.com/repos/reihlinstinct/parking-reports/'
     assert request.full_url.startswith(prefix), 'unexpected synthetic read'
     path=request.full_url[len(prefix):]
     if path=='git/commits/'+transported.commit:
      return Response(json.dumps(dict(sha=transported.commit,parents=[dict(sha=snap.commit)])).encode())
     for source in (snap,transported):
      if path=='git/trees/'+source.commit+'?recursive=1':
       return Response(json.dumps(tree(source)).encode())
     raise AssertionError('unexpected synthetic Git read')
   real_history=worker.history_snapshot
   def history(*args):
    result=real_history(*args)
    if mode.startswith('recover'):result[1].entries.pop(target)
    return result
   prior_run=dict(id=501,path='.github/workflows/approved-case-batch.yml',event='workflow_dispatch',
     run_attempt=1,status='completed',conclusion='failure',actor={'id':int(worker.OWNER_ID)})
   env=dict(TRIAL_DATA_KEY=pw.decode(),BATCH_PRIVATE_CONTENTS_TOKEN='synthetic',BATCH_CONFIRM='FILE_APPROVED_ISSUE_BATCH_ONCE',APPROVED_BATCH_ROUTE_ENABLED='APPROVED_BATCH_V1',GITHUB_RUN_ID='synthetic',BATCH_PRIVATE_REF=transported.commit,BATCH_PRIVATE_PATH=transport_path,
       BATCH_APPROVED_OUTER_SHA256='f'*64 if mode=='transport-wrong-digest' else hashlib.sha256(transport_bytes).hexdigest())
   if mode.startswith('recover'):env.update(BATCH_CONFIRM=worker.RECOVERY_CONFIRM,GITHUB_RUN_ID='502',
       APPROVED_HELD_ISSUE_RECOVERY_PIN=env['BATCH_APPROVED_OUTER_SHA256'])
   def verify_routes(*args,**kwargs):
    if mode=='mixed-presend-guard' and writes[-1:]==['creating']:
     raise ValueError(private_marker)
   heads = [[archive_live.commit,ledger_live.commit]] * 2
   if mode=='history-moved':heads[1]=['f'*40,snap.commit]
   output=io.StringIO()
   with patch.object(worker,'github_read',return_value=prior_run),patch('held_issue_recovery.IssueClaim',side_effect=claim),patch.object(worker,'history_snapshot',side_effect=history),patch.dict(os.environ,env,clear=True),patch.object(worker.sys,'argv',['worker']),patch.object(worker,'Path',side_effect=path),patch.object(worker,'source_guard'),patch.object(worker,'take_bridge_identity',return_value={}),patch('fetch_live_batch.stage',side_effect=stage),patch.object(worker,'verified_ack_source',side_effect=ack_source),patch.object(worker.subprocess,'run',side_effect=command),patch.object(worker,'private_heads',side_effect=heads if mode=='history-moved' else None,return_value=heads[0]),patch.object(worker.urllib.request,'build_opener',return_value=HistoryOpen()),patch.object(worker,'private_trees',return_value=trees),patch('trial.l2tp.verify_municipal_routes',side_effect=verify_routes),patch('live_batch_hybrid.BridgeAdapter',Api),patch('ci_issue_batch.IssueClaim',side_effect=claim),patch('pathlib.Path.read_text',return_value='synthetic-classpath'),redirect_stdout(output):
    self.assertEqual(1 if blocked_streetlight or mode.startswith('transport-') or mode in {'history-moved','multi-fail','mixed-cas-conflict','mixed-create-failure','mixed-presend-guard','mixed-ack-invalid','mixed-ack-persist','recover-bad-ack'} else 0,worker.main())
   invocation='CREATE_BRIDGE_INVOKED'
   verified='CREATE_ACK_VERIFIED'
   unverified='CREATE_ACK_UNVERIFIED'
   diagnostics={
       'mixed-cas-conflict':['CLAIM_UNVERIFIED'],
       'mixed-presend-guard':['PRE_SEND_GUARD_REFUSED'],
       'mixed-ack-invalid':[invocation,unverified],
       'mixed-ack-persist':[invocation,verified,'CREATE_ACK_PERSIST_UNVERIFIED'],
       'mixed-create-failure':[invocation,verified,invocation,unverified],
       'mixed-noack':[invocation,verified,invocation,verified],
       'multi-fail':[invocation,verified],
       'mixed':[invocation,verified,invocation,verified],
   }
   log=output.getvalue()
   if mode in diagnostics:
    self.assertEqual(['APPROVED_ISSUE_EFFECT code='+code for code in diagnostics[mode]],
                     [line for line in log.splitlines() if line.startswith('APPROVED_ISSUE_EFFECT')])
   self.assertNotIn(private_marker,log)
   if mode=='history-moved':
    self.assertIn('APPROVED_BATCH_FAILURE phase=HISTORY_RECONCILE reason=HISTORY_MOVED', log)
    self.assertIn('APPROVED_BATCH_STAGE stage=history error=ValueError', log)
    self.assertEqual([],events);self.assertEqual([],writes);self.assertEqual({},written)
    self.assertFalse((work/'result.json.enc').exists())
    self.assertFalse((work/'history-check.json.enc').exists())
    return
   result=json.loads(decrypt_claim((work/'result.json.enc').read_bytes(),pw))
   if mode.startswith('transport-'):
    self.assertEqual([],result['reports']);self.assertEqual(['close'],events);self.assertEqual({},written)
    self.assertEqual([],durable);self.assertEqual([],writes)
    self.assertNotIn('APPROVED_ISSUE_EFFECT',log)
    # Pin the refusal to its stage as well (#1111): the worker prints no exception text, so the
    # fixed failure, stage and stop lines are asserted exactly and the cause is asserted below.
    # The extra-archive-change mode is refused by the archive comparison (ValueError); the
    # carrier, ledger and legacy-acknowledgment modes by the batch validation (InvalidBatch).
    error='ValueError' if mode=='transport-extra-change' else 'InvalidBatch'
    self.assertEqual(['APPROVED_BATCH_FAILURE phase=CONTROLLER reason=VALIDATION',
                      'APPROVED_BATCH_STAGE stage=execute error='+error,
                      'APPROVED_BATCH_STOPPED_RECONCILE_NO_REPLAY'],
                     [line for line in log.splitlines() if line.startswith(('APPROVED_BATCH_FAILURE',
                                                                           'APPROVED_BATCH_STAGE',
                                                                           'APPROVED_BATCH_STOPPED'))])
    # The staging call happens on every run that reaches the fetch, so it is a sanity check, not
    # proof. The proof is where the transport check refused, or that it was never entered (#1111).
    self.assertEqual(1,len(staged))
    # A mode that enters the proof and raises there is refused by that exact transport check. A
    # mode that enters it and does not raise passes the proof and is refused later, on the rescan
    # digest mismatch against the approved acknowledgment, which is the distinction #1111 wants.
    cause={'transport-detached':['entered','additional archive changes after transport'],
           'transport-wrong-digest':['entered','pinned ciphertext changed'],
           'transport-extra-change':['entered','archive changed beyond the pinned upload'],
           'transport-ledger-moved':['entered'],
           'transport-old-ack':['entered']}[mode]
    self.assertEqual(cause,ack_proof,'the refusal must come from the transport cause named here')
    return
   if mode.startswith('recover'):
    journal=json.loads(decrypt_claim(written[target],pw))['record']
    self.assertEqual(head['recovery'],journal['recovery'])
    self.assertEqual(['preflight','close'] if mode=='recover-bad-ack' else ['preflight','create','attach','close'],events)
    self.assertEqual('creating' if mode=='recover-bad-ack' else 'complete',journal['state'])
    self.assertEqual(0 if mode=='recover-bad-ack' else 1,len(result['reports']))
    return
   if mode.startswith('streetlight'):
    originals={p:e[2] for p,e in snap.entries.items() if p.startswith('api-trials/')}
    self.assertEqual(originals,{p:e for p,e in trees[0].items() if p.startswith('api-trials/')})
    if blocked_streetlight:
     self.assertEqual([],result['reports']);self.assertEqual(['close'],events);self.assertEqual({},written)
    else:
     self.assertEqual(['preflight','create','attach','close'],events)
     self.assertEqual(1,len(result['reports']));self.assertEqual('complete',result['reports'][0]['state'])
     target='api-issues/'+approvals[0]['admission']['issueIdentity']+'.aesgcm'
     self.assertEqual([target],list(written))
     (repo/'api-issues').mkdir();(repo/target).write_bytes(written[target])
     subprocess.run(['git','-C',str(repo),'add','.'],check=True)
     subprocess.run(['git','-C',str(repo),'-c','user.name=Synthetic','-c','user.email=synthetic@example.invalid','commit','-qm','repeat'],check=True)
     after=Snapshot(repo,subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip())
     state=scan_manifest(manifests[0],approvals[0],snapshots=[after,after],photo_oids=oids,key_id='ci-issue-v1',seed=seed,password=pw,allow_unclaimed=True)
     self.assertTrue(state['sameIssueHeld'])
     with self.assertRaisesRegex(ValueError,'same issue held'):
      admit(kind='vehicle',original_sha=sha,identity=approvals[0]['admission']['issueIdentity'],manifest_sha=approvals[0]['admission']['manifestSha256'],evidence_snapshot=state['snapshot'],evidence_reused=True,same_issue_held=state['sameIssueHeld'])
    return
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
   if mode=='mixed-noack':
    # Issue #1156: the unacknowledged member now files with the warning recorded, so the batch has
    # receipts and municipal effects. The mismatched-acknowledgment mode below still refuses.
    self.assertEqual(2,len(result['reports']));self.assertIn('create',events)
   if mode=='mixed-cas-conflict':
    self.assertEqual([],result['reports']);self.assertNotIn('create',events)
    if mode=='mixed-cas-conflict':
     # A later reservation conflict leaves the earlier reservation behind as a reserved
     # no-replay journal entry with no municipal effect, and a same-package retry then
     # refuses as same-issue-held until reconciled instead of silently replaying.
     residue=['api-issues/'+approvals[0]['admission']['issueIdentity']+'.aesgcm']
     self.assertEqual(residue,[p for p in trees[0] if p.startswith('api-issues/')])
     journal=json.loads(decrypt_claim(written[residue[0]],pw))
     self.assertTrue(journal['noReplay']);self.assertEqual('reserved',journal['record']['state'])
     self.assertNotIn('case',journal['record']);self.assertEqual(manifests[0],journal['record']['manifest'])
     (repo/'api-issues').mkdir(exist_ok=True)
     (repo/'api-issues'/(approvals[0]['admission']['issueIdentity']+'.aesgcm')).write_bytes(written[residue[0]])
     subprocess.run(['git','-C',str(repo),'add','.'],check=True)
     subprocess.run(['git','-C',str(repo),'-c','user.name=Synthetic','-c','user.email=synthetic@example.invalid','commit','-qm','residue'],check=True)
     retry=Snapshot(repo,subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip())
     held=scan([retry,retry],sha,out,approvals[0]['admission']['issueIdentity'],pw,key_id='ci-issue-v1',seed=seed,photo_oids=oids,allow_unclaimed=True)
     self.assertTrue(held['reused']);self.assertTrue(held['sameIssueHeld'])
     with self.assertRaisesRegex(ValueError,'same issue held'):
      admit(kind='vehicle',original_sha=sha,identity=approvals[0]['admission']['issueIdentity'],manifest_sha=approvals[0]['admission']['manifestSha256'],evidence_snapshot=held['snapshot'],evidence_reused=True,same_issue_held=held['sameIssueHeld'])
    return
   if mode in {'mixed-presend-guard','mixed-ack-invalid','mixed-ack-persist'}:
    self.assertEqual([],result['reports'])
    self.assertEqual(['preflight','close'] if mode=='mixed-presend-guard' else ['preflight','create','close'],events)
    expected=['reserved','reserved','creating']
    self.assertEqual(expected+(['created'] if mode=='mixed-ack-persist' else []),writes)
    self.assertEqual(expected,[json.loads(decrypt_claim(blob,pw))['record']['state'] for blob in durable])
    return
   if mode=='mixed-create-failure':
    self.assertEqual(1,len(result['reports']));self.assertEqual(manifests[0],result['reports'][0]['manifest'])
    self.assertEqual(['preflight','create','attach','create','close'],events)
    self.assertEqual(2,len([p for p in trees[0] if p.startswith('api-issues/')]))
    return
   self.assertEqual(2,len(result['reports']));self.assertTrue(all(r['state']=='complete' for r in result['reports']))
   self.assertEqual(['preflight','create','attach','attach','create','attach','attach','close'] if mode=='multi' else ['preflight','create','attach','create','attach','close'],events)
   self.assertEqual(manifests,[r['manifest'] for r in result['reports']])
   if mode=='mixed-transport-exact':
    self.assertEqual(['reserved','reserved','creating','created','attaching','attaching','complete',
                      'creating','created','attaching','attaching','complete'],writes)
   if mode.startswith('mixed'):
    self.assertEqual('7654321',result['reports'][0]['manifest']['report']['plate'])
    self.assertNotIn('plate',result['reports'][1]['manifest']['report'])

if __name__=='__main__':unittest.main()
