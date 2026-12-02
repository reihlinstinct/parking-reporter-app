"""Synthetic multi-original issue binding, real snapshot history and durable execution tests."""
import copy, hashlib, json, subprocess, tempfile, unittest
from pathlib import Path
from audit_legacy_history import Snapshot
from approved_report import canonical
from bound_issue_input import bind, verify
from multi_original_issue import execute_one, scan_manifest
from report_issue_identity import warning
from supervised_api_trial import encrypt_record
from test_approved_report import fixture

SEED=bytes(range(32));PW=b'synthetic-password-only';KEY='synthetic'
class MultiTests(unittest.TestCase):
 def make(self):
  m=fixture(count=2,category='1280')[0]
  a=bind(m,key_id=KEY,seed=SEED,kind='nonvehicle',stable_issue_id='synthetic-infra')
  return m,dict(kind='nonvehicle',stableIssueId='synthetic-infra',admission=a)
 def test_all_ordered_evidence_bound_stable_identity(self):
  m,a=self.make();changed=copy.deepcopy(m)
  changed['originals'].reverse();changed['report']['photos'].reverse()
  # Keep canonical indexed paths while swapping the exact evidence identities.
  for i,(o,p) in enumerate(zip(changed['originals'],changed['report']['photos']),1):
   o['path']=f'originals/photo-{i}.jpg';p['path']=f'photos/approved-{i}.jpg'
  b=bind(changed,key_id=KEY,seed=SEED,kind='nonvehicle',stable_issue_id='synthetic-infra')
  self.assertEqual(a['admission']['issueIdentity'],b['issueIdentity'])
  self.assertNotEqual(a['admission']['manifestSha256'],b['manifestSha256'])
  with self.assertRaisesRegex(ValueError,'verified report binding refused'):verify(changed,a['admission'],key_id=KEY,seed=SEED,kind='nonvehicle',stable_issue_id='synthetic-infra')
 def test_single_fresh_nonvehicle_photo_is_admitted_without_prior_claim(self):
  m=fixture(count=1,category='17841')[0]
  a=dict(kind='nonvehicle',stableIssueId='synthetic-fresh',admission=bind(m,key_id=KEY,seed=SEED,kind='nonvehicle',stable_issue_id='synthetic-fresh'))
  sha=m['originals'][0]['sha256'];out=m['report']['photos'][0]['sha256']
  args=dict(key_id=KEY,seed=SEED,password=PW,photo_oids={sha:'a'*40,out:'b'*40})
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);subprocess.run(['git','init','-q',td],check=True);(p/'ledger.json').write_text(json.dumps(dict(version=1,reports={},photos={})))
   subprocess.run(['git','-C',td,'add','.'],check=True);subprocess.run(['git','-C',td,'-c','user.name=Synthetic','-c','user.email=test@example.invalid','commit','-qm','synthetic'],check=True)
   s=Snapshot(p,subprocess.check_output(['git','-C',td,'rev-parse','HEAD'],text=True).strip())
   result=scan_manifest(m,a,snapshots=[s,s],**args)
   self.assertFalse(result['reused']);self.assertFalse(result['sameIssueHeld'])
 def test_real_history_used_original_and_fresh_map_with_unknown_alias_hold(self):
  m,a=self.make();old=copy.deepcopy(m);old['originals']=old['originals'][:1];old['report']['photos']=old['report']['photos'][:1];old['report'].update(subjectCode='1145',plate='1234567')
  sha=m['originals'][0]['sha256'];args=dict(key_id=KEY,seed=SEED,password=PW,photo_oids={x['sha256']:str(i%10)*40 for i,x in enumerate(m['originals']+m['report']['photos'],1)})
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);subprocess.run(['git','init','-q',td],check=True);(p/'api-trials').mkdir();(p/'api-trials'/f'{sha}.aesgcm').write_bytes(encrypt_record(dict(schemaVersion=1,noReplay=True,state='creating',manifest=old),PW));(p/'ledger.json').write_text(json.dumps(dict(version=1,reports={},photos={})))
   def snap():
    subprocess.run(['git','-C',td,'add','.'],check=True);subprocess.run(['git','-C',td,'-c','user.name=Synthetic','-c','user.email=test@example.invalid','commit','-qm','synthetic'],check=True)
    return Snapshot(p,subprocess.check_output(['git','-C',td,'rev-parse','HEAD'],text=True).strip())
   s=snap();result=scan_manifest(m,a,snapshots=[s,s],**args);self.assertTrue(result['reused']);self.assertFalse(result['sameIssueHeld'])
   prior=copy.deepcopy(m);prior['originals'][1]['sha256']='c'*64;prior['report']['photos'][1]['sha256']='d'*64
   oldbind=bind(prior,key_id=KEY,seed=SEED,kind='nonvehicle',stable_issue_id='synthetic-infra')
   (p/'api-issues').mkdir();(p/'api-issues'/(oldbind['issueIdentity']+'.aesgcm')).write_bytes(encrypt_record(dict(schemaVersion=3,noReplay=True,issue=dict(oldbind,keyId=KEY,stableIssueId='synthetic-infra'),record=dict(schemaVersion=1,noReplay=True,state='attaching',manifest=prior)),PW))
   s=snap();self.assertTrue(scan_manifest(m,a,snapshots=[s,s],**args)['sameIssueHeld'])
   (p/'unknown.json').write_text(json.dumps(dict(evidence=m['originals'][1]['sha256'])));s=snap()
   with self.assertRaisesRegex(ValueError,'legacy archive aliases unresolved'):scan_manifest(m,a,snapshots=[s,s],**args)
 def test_real_package_two_originals_stages_every_byte(self):
  import shutil
  from test_approved_report_batch import case,package
  from issue_batch_package import validate,stage_photos
  c=case(1,'1280',2,png_first=True);m=c[0]
  a=bind(m,key_id=KEY,seed=SEED,kind='nonvehicle',stable_issue_id='synthetic-infra')
  def transform(entries):
   h=json.loads(entries['manifest.json']);h.update(schemaVersion=3,issueApprovals=[dict(kind='nonvehicle',stableIssueId='synthetic-infra',admission=a)]);entries['manifest.json']=json.dumps(h).encode()
  package_path=package([c],tamper=transform)
  try:
   manifests,photos,_,_,_=validate(package_path);self.assertEqual(m,manifests[0])
   with tempfile.TemporaryDirectory() as td:
    import os
    os.chmod(td,0o700);stage_photos(td,manifests,photos)
    for photo in m['report']['photos']:
     self.assertEqual(c[2][photo['path']],(Path(td)/'reports'/m['report']['reportId']/photo['path']).read_bytes())
  finally:shutil.rmtree(package_path.parent)
 def test_batch_single_multi_same_stable_issue_refuses_before_preflight(self):
  from unittest.mock import patch
  import ci_issue_batch as batch
  m,a=self.make();single=copy.deepcopy(m);single['originals']=single['originals'][:1];single['report']['photos']=single['report']['photos'][:1];single['report']['reportId']='synthetic-single'
  b=bind(single,key_id=KEY,seed=SEED,kind='nonvehicle',stable_issue_id=a['stableIssueId'])
  approval=dict(kind='nonvehicle',stableIssueId=a['stableIssueId'],admission=b)
  self.assertNotEqual(b['issueIdentity'],a['admission']['issueIdentity'])
  class Snap:entries={}
  with patch.object(batch,'scan_manifest',return_value=dict(snapshot='f'*64,reused=False,sameIssueHeld=False)) as scan:
   for manifests,approvals in [([m,single],[a,approval]),([single,m],[approval,a])]:
    with self.assertRaisesRegex(ValueError,'duplicate stable nonvehicle issue'):
     batch.execute(manifests,approvals,snapshots=[Snap(),Snap()],photo_oids={},key_id=KEY,seed=SEED,password=PW,token='synthetic',api=None,guard=None,current_trees=None,run_id='synthetic')
 def test_single_multi_history_both_directions_and_reordered_evidence_hold(self):
  m,a=self.make();single=copy.deepcopy(m);single['originals']=single['originals'][:1];single['report']['photos']=single['report']['photos'][:1]
  single_a=dict(kind='nonvehicle',stableIssueId=a['stableIssueId'],admission=bind(single,key_id=KEY,seed=SEED,kind='nonvehicle',stable_issue_id=a['stableIssueId']))
  reordered=copy.deepcopy(m)
  for field in ('originals',):reordered[field].reverse()
  reordered['report']['photos'].reverse()
  for i,(o,p) in enumerate(zip(reordered['originals'],reordered['report']['photos']),1):o['path']=f'originals/photo-{i}.jpg';p['path']=f'photos/approved-{i}.jpg'
  reorder_a=dict(kind='nonvehicle',stableIssueId=a['stableIssueId'],admission=bind(reordered,key_id=KEY,seed=SEED,kind='nonvehicle',stable_issue_id=a['stableIssueId']))
  for prior,old_a,current,current_a in [(single,single_a,m,a),(m,a,single,single_a),(m,a,reordered,reorder_a)]:
   with self.subTest(prior=len(prior['originals']),current=len(current['originals'])),tempfile.TemporaryDirectory() as td:
    p=Path(td);subprocess.run(['git','init','-q',td],check=True);(p/'api-issues').mkdir();(p/'ledger.json').write_text(json.dumps(dict(version=1,reports={},photos={})))
    record=dict(schemaVersion=3,noReplay=True,issue=dict(old_a['admission'],keyId=KEY,stableIssueId=a['stableIssueId']),record=dict(schemaVersion=1,noReplay=True,state='attaching',manifest=prior))
    (p/'api-issues'/(old_a['admission']['issueIdentity']+'.aesgcm')).write_bytes(encrypt_record(record,PW))
    subprocess.run(['git','-C',td,'add','.'],check=True);subprocess.run(['git','-C',td,'-c','user.name=Synthetic','-c','user.email=test@example.invalid','commit','-qm','synthetic'],check=True)
    snap=Snapshot(p,subprocess.check_output(['git','-C',td,'rev-parse','HEAD'],text=True).strip())
    oids={x['sha256']:str(i%10)*40 for i,x in enumerate(current['originals']+current['report']['photos'],1)}
    state=scan_manifest(current,current_a,snapshots=[snap,snap],photo_oids=oids,key_id=KEY,seed=SEED,password=PW)
    self.assertTrue(state['sameIssueHeld'])
 def test_outgoing_only_alias_is_intentionally_unresolved(self):
  m,a=self.make();prior=copy.deepcopy(m);prior['originals'][1]['sha256']='c'*64
  prior_a=bind(prior,key_id=KEY,seed=SEED,kind='nonvehicle',stable_issue_id='synthetic-other')
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);subprocess.run(['git','init','-q',td],check=True);(p/'api-issues').mkdir();(p/'ledger.json').write_text(json.dumps(dict(version=1,reports={},photos={})))
   record=dict(schemaVersion=3,noReplay=True,issue=dict(prior_a,keyId=KEY,stableIssueId='synthetic-other'),record=dict(schemaVersion=1,noReplay=True,state='attaching',manifest=prior))
   (p/'api-issues'/(prior_a['issueIdentity']+'.aesgcm')).write_bytes(encrypt_record(record,PW))
   subprocess.run(['git','-C',td,'add','.'],check=True);subprocess.run(['git','-C',td,'-c','user.name=Synthetic','-c','user.email=test@example.invalid','commit','-qm','synthetic'],check=True)
   snap=Snapshot(p,subprocess.check_output(['git','-C',td,'rev-parse','HEAD'],text=True).strip());oids={x['sha256']:str(i%10)*40 for i,x in enumerate(m['originals']+m['report']['photos'],1)}
   with self.assertRaisesRegex(ValueError,'unmatched issue evidence alias'):
    scan_manifest(m,a,snapshots=[snap,snap],photo_oids=oids,key_id=KEY,seed=SEED,password=PW)
 def check_archive(self,tamper=None,error=None):
  from test_issue_archive_alias import MultiNestedAcceptedArchiveTests
  helper=MultiNestedAcceptedArchiveTests();helper.setUp();receipt=helper.receipt;m=receipt['manifest'];report=helper.report
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);subprocess.run(['git','init','-q',td],check=True);(p/'api-issues').mkdir();folder=p/'reports'/'synthetic';folder.mkdir(parents=True)
   (p/'ledger.json').write_text(json.dumps(dict(version=1,reports={},photos={})))
   from test_approved_report_batch import case
   real,_,files=case(1,'1280',2)
   # Bind all archived evidence to exact synthetic fixture bytes.
   receipt['manifest']=real;receipt['photos']=[dict(sha256=x['sha256'],state='attached') for x in real['report']['photos']]
   r=real['report'];report.update(photo=real['originals'][0]['path'],originals=real['originals'],photos=r['photos'],photo_sha256=real['originals'][0]['sha256'],outgoing_sha256=r['photos'][0]['sha256'],approved_description=r['text'],address=dict(street=r['streetName'],house_number=r['houseNumber'],location_description=r['locationDescription']))
   oldbind=bind(real,key_id=KEY,seed=SEED,kind='nonvehicle',stable_issue_id='synthetic-old')
   (p/'api-issues'/(oldbind['issueIdentity']+'.aesgcm')).write_bytes(encrypt_record(dict(schemaVersion=3,noReplay=True,issue=dict(oldbind,keyId=KEY,stableIssueId='synthetic-old'),record=receipt),PW))
   (folder/'report.json').write_text(json.dumps(report));(folder/'accepted-claim.json').write_text(json.dumps(receipt))
   for path,data in files.items():
    if not path.startswith(('originals/','photos/')):continue
    target=folder/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
   if tamper:tamper(folder,real,report,receipt)
   current=copy.deepcopy(real);current['report']['reportId']='synthetic-new'
   a=dict(kind='nonvehicle',stableIssueId='synthetic-new',admission=bind(current,key_id=KEY,seed=SEED,kind='nonvehicle',stable_issue_id='synthetic-new'))
   def snap():
    subprocess.run(['git','-C',td,'add','.'],check=True);subprocess.run(['git','-C',td,'-c','user.name=Synthetic','-c','user.email=test@example.invalid','commit','-qm','synthetic'],check=True)
    return Snapshot(p,subprocess.check_output(['git','-C',td,'rev-parse','HEAD'],text=True).strip())
   snapshot=snap();oids={x['sha256']:snapshot.entries['reports/synthetic/'+x['path']][2] for x in real['originals']+r['photos']}
   if tamper:
    with self.assertRaisesRegex(ValueError,error):scan_manifest(current,a,snapshots=[snapshot,snapshot],photo_oids=oids,key_id=KEY,seed=SEED,password=PW)
    return
   state=scan_manifest(current,a,snapshots=[snapshot,snapshot],photo_oids=oids,key_id=KEY,seed=SEED,password=PW)
   self.assertTrue(state['reused']);self.assertFalse(state['sameIssueHeld'])
   (folder/'unknown.json').write_text(json.dumps(dict(evidence=real['originals'][1]['sha256'])))
   snapshot=snap()
   with self.assertRaisesRegex(ValueError,'ancillary archive alias unresolved'):scan_manifest(current,a,snapshots=[snapshot,snapshot],photo_oids=oids,key_id=KEY,seed=SEED,password=PW)
 def test_complete_multi_archive_correlates_every_original_and_unknown_alias_holds(self):
  self.check_archive()
 def test_snapshot_refuses_tampered_accepted_archive_evidence(self):
  def other_original_bytes(folder,real,report,receipt):
   (folder/real['originals'][1]['path']).write_bytes(b'tampered')
  def outgoing_bytes(folder,real,report,receipt):
   (folder/real['report']['photos'][0]['path']).write_bytes(b'tampered')
  def report_text(folder,real,report,receipt):
   report['approved_description']='changed'
   (folder/'report.json').write_text(json.dumps(report))
  def receipt_case(folder,real,report,receipt):
   receipt['case']['WebCaseIdInCRM']='other'
   (folder/'accepted-claim.json').write_text(json.dumps(receipt))
  cases=dict(original=(other_original_bytes,'nested archive photo not authenticated'),outgoing=(outgoing_bytes,'historical photo object mismatch'),
   text=(report_text,'accepted archive report binding differs'),case=(receipt_case,'archive receipt not authenticated'))
  for name,(t,msg) in cases.items():
   with self.subTest(name):self.check_archive(t,msg)
 def exercise(self,fail_save=0,fail_attach=0,mutate=False):
  m,a=self.make();events=[];saves=[];evidence=dict(snapshot='f'*64,reused=True,sameIssueHeld=False)
  a['admission']['acknowledgment']=warning(m['originals'][0]['sha256'],a['admission']['issueIdentity'],a['admission']['manifestSha256'],evidence['snapshot'])
  class Claim:
   def save(self,r):
    saves.append(copy.deepcopy(r));events.append('save')
    if len(saves)==fail_save:raise ValueError('synthetic lost acknowledgment')
  class Api:
   def preflight(self,reports):events.append('preflight')
   def create(self,report):events.append('create');return dict(CaseIdInCRM='00000000-0000-0000-0000-000000000000',WebCaseIdInCRM='synthetic-web')
   def attach(self,case,report,photo):
    events.append(photo['path'])
    if events.count('photos/approved-2.jpg') and fail_attach:raise ValueError('synthetic attachment uncertainty')
    return True
  claims=[]
  def claim(identity):claims.append(identity);return Claim()
  def guard():
   if mutate:m['originals'][1]['sha256']='e'*64
  args=dict(key_id=KEY,seed=SEED,history=lambda *args:copy.deepcopy(evidence),claim_factory=claim,api=Api(),guard=guard,run_id='synthetic')
  return m,a,args,events,saves,claims
 def test_all_images_attach_one_logical_claim(self):
  m,a,args,ev,saves,claims=self.exercise();r=execute_one(m,a,**args)
  self.assertEqual('complete',r['state']);self.assertEqual(1,len(claims));self.assertEqual(1,ev.count('create'));self.assertIn('photos/approved-1.jpg',ev);self.assertIn('photos/approved-2.jpg',ev);self.assertEqual(m,r['manifest']);self.assertTrue(r['photosAttached'])
 def test_lost_reservation_ack_causes_zero_city_effects(self):
  m,a,args,ev,_,_=self.exercise(fail_save=1)
  with self.assertRaisesRegex(ValueError,'synthetic lost acknowledgment'):execute_one(m,a,**args)
  self.assertNotIn('create',ev)
 def test_second_attachment_uncertainty_retains_first_receipt(self):
  m,a,args,ev,saves,_=self.exercise(fail_attach=1)
  with self.assertRaisesRegex(ValueError,'synthetic attachment uncertainty'):execute_one(m,a,**args)
  self.assertEqual('attaching',saves[-1]['state']);self.assertEqual('attached',saves[-1]['photos'][0]['state']);self.assertEqual('synthetic-web',saves[-1]['case']['WebCaseIdInCRM']);self.assertEqual(1,ev.count('create'))
 def test_missing_warning_and_same_issue_hold_before_effects(self):
  m,a,args,ev,_,_=self.exercise();del a['admission']['acknowledgment'];self.assertFalse(execute_one(m,a,**args)['mayReserve']);self.assertEqual([],ev)
  args['history']=lambda *args:dict(snapshot='f'*64,reused=True,sameIssueHeld=True)
  with self.assertRaisesRegex(ValueError,'same issue held; reconcile without replay'):execute_one(m,a,**args)
  self.assertEqual([],ev)
if __name__=='__main__':unittest.main()
