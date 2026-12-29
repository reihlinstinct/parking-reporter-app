"""Real Ed25519 signatures over synthetic review facts, no live accounts."""
import base64
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

spec=importlib.util.spec_from_file_location('email_import',Path(__file__).resolve().parents[1]/'scripts/ci/authenticated_review_import.py')
g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
HEAD='a'*40;BASE='d'*40;WHY='Read all affected source files and all caller contracts.'

class ImportTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.temp=tempfile.TemporaryDirectory();cls.root=Path(cls.temp.name)
  subprocess.run(['openssl','genpkey','-algorithm','ED25519','-out',str(cls.root/'private')],check=True,capture_output=True)
  cls.public=subprocess.check_output(['openssl','pkey','-in',str(cls.root/'private'),'-pubout'],text=True)
 @classmethod
 def tearDownClass(cls):cls.temp.cleanup()
 def setUp(self):
  self.roots={'synthetic-bridge':dict(public_key=self.public,reviewers={'independent':dict(sender='reviewer@example.invalid',author_identity='reviewer-github')},coordinator_identities=['coordinator','coordinator@example.invalid'],provider_account='synthetic-inbox',not_before=1,not_after=200000)}
  self.p=dict(schema=1,repo='owner/repo',pr=1,reviewer='independent',sender='reviewer@example.invalid',provider_account='synthetic-inbox',provider_message_id='synthetic-provider-id',rfc_message_id='<synthetic@example.invalid>',message_sha256='b'*64,auth=dict(authenticated_sender=True,complete_message=True,quarantined=False),observed_at=100,expires_at=1000,sequence=1,revision=HEAD,base_sha=BASE,issued_at=99,coverage=dict(complete=True,files=['source.py'],rationale=WHY,prior_fact=None,delta_sha256=None),body='Independent source assessment with scoped findings.',revoked=False,attachments=[])
 def signed(self,p=None):
  p=p or self.p;(self.root/'payload').write_bytes(g.DOMAIN+g.canonical(p))
  subprocess.run(['openssl','pkeyutl','-sign','-inkey',str(self.root/'private'),'-rawin','-in',str(self.root/'payload'),'-out',str(self.root/'sig')],check=True,capture_output=True)
  return g.canonical(dict(key_id='synthetic-bridge',payload=p,signature=base64.b64encode((self.root/'sig').read_bytes()).decode()))
 def auth(self,raw=None,**kw):
  args=dict(repo='owner/repo',number=1,now=200);args.update(kw)
  return g.authenticate(raw or self.signed(),self.roots,**args)
 def decision(self,f):
  return dict(head=HEAD,base_sha=BASE,complete_inventory=True,fact_id=f['fact_id'],evidence_sha256=f['evidence_sha256'],rationale=WHY,historical_material=[],reviews=[dict(fact_id=f['fact_id'],evidence_sha256=f['evidence_sha256'],complete_inventory=True,rationale=WHY,findings=[dict(id='one',source='body',material=False,action='no_finding',rationale=WHY)])])
 def verify(self,raw=None,**kw):
  raw=raw or self.signed();f=self.auth(raw,now=kw.get('now',200))
  args=dict(fetch=lambda *a:[raw],roots=self.roots,repo='owner/repo',number=1,now=200,head=HEAD,base_sha=BASE,author='author',changed_files=['source.py'],compare=None,decision=self.decision(f));args.update(kw)
  args.setdefault('historical_decisions',[args['decision']])
  return g.verify_snapshot(**args)
 def test_real_signature_and_two_read_complete_assessment(self):
  self.assertTrue(self.verify()['qualified'])
 def test_unprovisioned_roots_disable_import(self):
  with self.assertRaisesRegex(ValueError,'unprovisioned'):self.verify(roots={})
 def test_tampered_payload_and_signature_refuse(self):
  for field in ('body','sender','revision'):
   raw=json.loads(self.signed());raw['payload'][field]='tampered'
   with self.assertRaises(ValueError):self.auth(g.canonical(raw))
  raw=json.loads(self.signed());raw['signature']='A'*88
  with self.assertRaises(ValueError):self.auth(g.canonical(raw))
 def test_signed_wrong_sender_account_target_and_auth_refuse(self):
  for key,value in [('sender','attacker@example.invalid'),('provider_account','wrong'),('repo','other/repo'),('pr',2),('auth',dict(authenticated_sender=False,complete_message=True,quarantined=False))]:
   p=copy.deepcopy(self.p);p[key]=value
   with self.subTest(key=key),self.assertRaises(ValueError):self.auth(self.signed(p))
 def test_quarantine_incomplete_and_spoofed_sender_refuse(self):
  for field,value in [('quarantined',True),('complete_message',False),('authenticated_sender',False)]:
   p=copy.deepcopy(self.p);p['auth'][field]=value
   with self.assertRaises(ValueError):self.auth(self.signed(p))
 def test_expired_future_and_overlong_evidence_refuse(self):
  for key,value in [('expires_at',200),('observed_at',201),('expires_at',100000),('sequence',0)]:
   p=copy.deepcopy(self.p);p[key]=value
   with self.assertRaises(ValueError):self.auth(self.signed(p))
 def test_body_message_and_attachment_digest_bound(self):
  p=copy.deepcopy(self.p);p['attachments']=[dict(name='review.txt',sha256='c'*64)]
  self.assertNotEqual(self.auth()['fact_id'],self.auth(self.signed(p))['fact_id'])
  p['attachments'][0]['sha256']='bad'
  with self.assertRaises(ValueError):self.auth(self.signed(p))
 def test_self_review_and_revocation_refuse(self):
  with self.assertRaises(ValueError):self.verify(author='independent')
  p=copy.deepcopy(self.p);p['revoked']=True
  with self.assertRaises(ValueError):self.verify(self.signed(p))
 def test_latest_sequence_revokes_older_fact(self):
  old=self.signed();p=copy.deepcopy(self.p);p.update(sequence=2,revoked=True);new=self.signed(p)
  with self.assertRaises(ValueError):self.verify(old,fetch=lambda *a:[old,new])
 def test_duplicate_fact_and_sequence_refuse(self):
  old=self.signed()
  with self.assertRaises(ValueError):self.verify(old,fetch=lambda *a:[old,old])
  p=copy.deepcopy(self.p);p['body']='different signed body';new=self.signed(p)
  with self.assertRaises(ValueError):self.verify(old,fetch=lambda *a:[old,new])
 def test_current_exact_revision_coverage_and_prior_partial_refuse(self):
  for field,value in [('revision','b'*40),('coverage',dict(self.p['coverage'],files=['other.py'])),('coverage',dict(self.p['coverage'],prior_fact='mail:'+'a'*64,delta_sha256='b'*64))]:
   p=copy.deepcopy(self.p);p[field]=value
   with self.assertRaises(ValueError):self.verify(self.signed(p))
 def test_missing_reason_inventory_material_deferred_and_historical_refuse(self):
  raw=self.signed();f=self.auth(raw);d=self.decision(f)
  changes=[lambda x:x.update(rationale=''),lambda x:x.update(reviews=[]),lambda x:x['reviews'][0]['findings'][0].update(material=True),lambda x:x['reviews'][0]['findings'][0].update(action='deferred'),lambda x:x['reviews'][0]['findings'][0].update(source='unlisted')]
  for change in changes:
   changed=copy.deepcopy(d);change(changed)
   with self.assertRaises(ValueError):self.verify(raw,decision=changed)
 def test_message_edit_between_snapshots_refuses(self):
  raw=self.signed();calls=[]
  def fetch(*a):calls.append(1);return [raw] if len(calls)==1 else []
  with self.assertRaisesRegex(ValueError,'evidence changed'):self.verify(raw,fetch=fetch)
 def test_historical_material_cannot_be_omitted_by_new_review(self):
  raw=self.signed();d=self.decision(self.auth(raw));old=copy.deepcopy(d)
  old['reviews'][0]['findings'][0]['material']=True
  with self.assertRaises(ValueError):self.verify(raw,historical_decisions=[old,d])
 def test_complete_trusted_history_required(self):
  with self.assertRaises(ValueError):self.verify(historical_decisions=[])
 def test_authenticated_flags_cannot_use_integer_truthiness(self):
  p=copy.deepcopy(self.p);p['auth']['authenticated_sender']=1
  with self.assertRaises(ValueError):self.auth(self.signed(p))
 def test_read_only_assess_rechecks_head_decisions_and_source(self):
  raw=self.signed();d=self.decision(self.auth(raw));snap=dict(open=True,head=HEAD,base_sha=BASE,author='author',files=['source.py'],decisions=[d])
  def run(read):return g.assess(lambda *a:[raw],read,self.roots,repo='owner/repo',number=1,now=200)
  self.assertTrue(run(lambda *a:copy.deepcopy(snap))['qualified'])
  for field,value in [('head','b'*40),('files',['other.py']),('decisions',[])]:
   calls=[]
   def read(*a):
    calls.append(1);s=copy.deepcopy(snap)
    if len(calls)>1:s[field]=value
    return s
   with self.assertRaisesRegex(ValueError,'evidence changed'):run(read)
 def cycle(self):
  old=copy.deepcopy(self.p);old['revision']='b'*40;oldraw=self.signed(old);oldfact=self.auth(oldraw)
  comparison=dict(status='ahead',total_commits=1,commits=[dict(sha=HEAD)],files=[dict(filename='changed.py',sha='c'*40,status='added',additions=1,deletions=0,changes=1,patch='@@ synthetic')])
  fields=('filename','previous_filename','status','sha','additions','deletions','changes','patch')
  fresh=copy.deepcopy(self.p);fresh.update(sequence=2,observed_at=101,issued_at=100)
  fresh['coverage'].update(prior_fact=oldfact['fact_id'],files=['changed.py'],delta_sha256=g.digest([{k:f.get(k) for k in fields} for f in comparison['files']]))
  raw=self.signed(fresh);newfact=self.auth(raw);d=self.decision(newfact);olddecision=self.decision(oldfact);olddecision['head']='b'*40
  oldinv=copy.deepcopy(olddecision['reviews'][0]);oldinv['findings'][0].update(material=True,action='resolved',tests_verified=True,test_evidence=WHY,fresh_fact_id=newfact['fact_id'])
  d['reviews'].append(oldinv)
  olddecision['reviews'][0]['findings'][0].update(material=True,action='blocking')
  comp=lambda base,old,new: ['source.py'] if old is None else copy.deepcopy(comparison)
  return raw,oldraw,d,olddecision,comp
 def test_actual_affected_chain_and_material_fix_cycle(self):
  raw,old,d,h,comp=self.cycle()
  self.assertTrue(self.verify(raw,fetch=lambda *a:[old,raw],decision=d,historical_decisions=[h,d],compare=comp)['qualified'])
 def test_material_cycle_cannot_rename_omit_or_remove_tests(self):
  raw,old,d,h,comp=self.cycle()
  changes=[lambda x:x['reviews'].pop(),lambda x:x['reviews'][1]['findings'][0].update(id='renamed'),lambda x:x['reviews'][1]['findings'][0].update(tests_verified=False),lambda x:x['reviews'][1]['findings'][0].update(material=False,action='rejected'),lambda x:x['reviews'][1]['findings'][0].update(fresh_fact_id='missing')]
  for change in changes:
   new=copy.deepcopy(d);change(new)
   with self.assertRaises(ValueError):self.verify(raw,fetch=lambda *a:[old,raw],decision=new,historical_decisions=[h,new],compare=comp)
 def test_comparison_tampering_truncation_and_races_refuse(self):
  raw,old,d,h,comp=self.cycle()
  for field,value in [('status','diverged'),('total_commits',251),('files',[]),('commits',[])]:
   def compare(base,a,b):
    v=comp(base,a,b)
    if isinstance(v,dict):v[field]=value
    return v
   with self.assertRaises(ValueError):self.verify(raw,fetch=lambda *a:[old,raw],decision=d,historical_decisions=[h,d],compare=compare)
  counts={}
  def compare(base,a,b):
   counts[(a,b)]=counts.get((a,b),0)+1;v=comp(base,a,b)
   if counts[(a,b)]>2 and isinstance(v,dict):v['files'][0]['patch']='changed'
   return v
  with self.assertRaises(ValueError):self.verify(raw,fetch=lambda *a:[old,raw],decision=d,historical_decisions=[h,d],compare=compare)
 def test_refresh_preserves_identity_links_and_disposition(self):
  old=self.signed();fact=self.auth(old);d=self.decision(fact)
  p=copy.deepcopy(self.p);p.update(observed_at=1100,expires_at=1500)
  refreshed=self.signed(p);new=self.auth(refreshed,now=1200)
  self.assertEqual(fact['fact_id'],new['fact_id']);self.assertEqual(fact['evidence_sha256'],new['evidence_sha256'])
  self.assertTrue(self.verify(refreshed,now=1200,decision=d)['qualified'])
  with self.assertRaises(ValueError):self.auth(old,now=1200)
 def test_alias_address_bound_author_and_coordinator_independence(self):
  for author in ['independent','reviewer@example.invalid','reviewer-github','REVIEWER-GITHUB']:
   with self.assertRaises(ValueError):self.verify(author=author)
  for identity in ['independent','reviewer@example.invalid','reviewer-github']:
   self.roots['synthetic-bridge']['coordinator_identities']=[identity]
   with self.assertRaises(ValueError):self.verify()
 def test_base_sha_bound_to_fact_and_double_read_snapshot(self):
  with self.assertRaises(ValueError):self.verify(base_sha='e'*40)
  raw=self.signed();d=self.decision(self.auth(raw));calls=[]
  def snapshot(*a):
   calls.append(1);return dict(open=True,head=HEAD,base_sha=BASE if len(calls)==1 else 'e'*40,author='author',files=['source.py'],decisions=[d])
  with self.assertRaisesRegex(ValueError,'evidence changed'):g.assess(lambda *a:[raw],snapshot,self.roots,repo='owner/repo',number=1,now=200)
 def test_deep_nesting_and_nondict_entries_refuse_consistently(self):
  with self.assertRaises(ValueError):g.decode(b'['*100000+b']'*100000)
  raw=self.signed();d=self.decision(self.auth(raw))
  for value in [None,1,[],True,'bad']:
   bad=copy.deepcopy(d);bad['reviews']=[value]
   with self.assertRaises(ValueError):self.verify(raw,decision=bad)
   bad=copy.deepcopy(d);bad['reviews'][0]['findings']=[value]
   with self.assertRaises(ValueError):self.verify(raw,decision=bad)
 def test_bounded_order_insensitive_inventory_and_explicit_base_compare(self):
  raw,old,d,h,comp=self.cycle();calls=[]
  def compare(base,a,b):calls.append(base);return comp(base,a,b)
  self.assertTrue(self.verify(raw,fetch=lambda *a:[old,raw],decision=d,historical_decisions=[h,d],compare=compare)['qualified'])
  self.assertEqual({BASE},set(calls))
  for value in [None,{},['bad']*300,['../secret'],[1]]:
   with self.assertRaises(ValueError):self.verify(raw,fetch=lambda *a:[old,raw],decision=d,historical_decisions=[h,d],compare=lambda base,a,b:value if a is None else comp(base,a,b))
  p=copy.deepcopy(self.p);p['coverage']['files']=['b.py','a.py'];r=self.signed(p)
  self.assertTrue(self.verify(r,changed_files=['a.py','b.py'])['qualified'])
 def test_prior_reviewer_and_sequence_mismatch_refuse(self):
  raw,old,d,h,comp=self.cycle()
  p=json.loads(raw)['payload'];p['sequence']=1
  new=self.signed(p)
  with self.assertRaises(ValueError):self.verify(new,fetch=lambda *a:[old,new],compare=comp)
  self.roots['synthetic-bridge']['reviewers']['other']=dict(sender='other@example.invalid',author_identity='other-github')
  p.update(sequence=2,reviewer='other',sender='other@example.invalid');new=self.signed(p)
  with self.assertRaises(ValueError):self.verify(new,fetch=lambda *a:[old,new],compare=comp)
 def test_rename_delete_actual_delta_is_bound(self):
  raw,old,d,h,comp=self.cycle();p=json.loads(raw)['payload'];value=comp(BASE,'b'*40,HEAD)
  value['files']=[dict(filename='new.py',previous_filename='old.py',status='renamed',sha='c'*40,additions=1,deletions=1,changes=2,patch='@@ rename'),dict(filename='deleted.py',status='removed',sha='e'*40,additions=0,deletions=1,changes=1,patch='@@ delete')]
  fields=('filename','previous_filename','status','sha','additions','deletions','changes','patch')
  p['coverage'].update(files=['new.py','deleted.py'],delta_sha256=g.digest([{k:f.get(k) for k in fields} for f in value['files']]))
  raw=self.signed(p);fact=self.auth(raw);d=self.decision(fact)
  oldfact=self.auth(old);inv=copy.deepcopy(h['reviews'][0]);inv['findings'][0].update(action='resolved',tests_verified=True,test_evidence=WHY,fresh_fact_id=fact['fact_id']);d['reviews'].append(inv)
  def compare(base,a,b):return ['source.py'] if a is None else copy.deepcopy(value)
  self.assertTrue(self.verify(raw,fetch=lambda *a:[old,raw],decision=d,historical_decisions=[h,d],compare=compare)['qualified'])
  tampered=copy.deepcopy(value);tampered['files'][0]['previous_filename']='other.py'
  with self.assertRaises(ValueError):self.verify(raw,fetch=lambda *a:[old,raw],decision=d,historical_decisions=[h,d],compare=lambda base,a,b:['source.py'] if a is None else tampered)
 def test_unrelated_fresh_review_cannot_close_second_reviewers_material(self):
  raw,old,d,h,comp=self.cycle();self.roots['synthetic-bridge']['reviewers']['other']=dict(sender='other@example.invalid',author_identity='other-github')
  p=json.loads(raw)['payload'];p.update(reviewer='other',sender='other@example.invalid');p['coverage']=dict(complete=True,files=['source.py'],rationale=WHY,prior_fact=None,delta_sha256=None)
  outsider=self.signed(p);f=self.auth(outsider);d['reviews'][1]['findings'][0]['fresh_fact_id']=f['fact_id'];d['reviews'].append(self.decision(f)['reviews'][0])
  with self.assertRaisesRegex(ValueError,'outside qualified'):self.verify(raw,fetch=lambda *a:[old,raw,outsider],decision=d,historical_decisions=[h,d],compare=comp)
 def test_chain_depth_over_twenty_refuses(self):
  raws=[];prior=None;value=dict(status='ahead',total_commits=1,commits=[dict(sha=HEAD)],files=[dict(filename='source.py')]);fields=('filename','previous_filename','status','sha','additions','deletions','changes','patch');fingerprint=g.digest([{k:f.get(k) for k in fields} for f in value['files']])
  for i in range(22):
   p=copy.deepcopy(self.p);p.update(sequence=i+1,issued_at=50+i,observed_at=100+i,revision=HEAD if i==21 else format(i+1,'040x'))
   if prior:p['coverage'].update(prior_fact=prior,delta_sha256=fingerprint)
   raw=self.signed(p);raws.append(raw);prior=self.auth(raw)['fact_id']
  with self.assertRaisesRegex(ValueError,'depth'):self.verify(raws[-1],fetch=lambda *a:raws,compare=lambda base,a,b:['source.py'] if a is None else copy.deepcopy(value))
 def test_duplicate_json_and_oversize_refuse(self):
  for raw in [b'{"x":1,"x":2}',b' '*262145]:
   with self.assertRaises(ValueError):g.decode(raw)
 def test_path_escape_empty_coverage_and_boolean_number_refuse(self):
  for field,value in [('pr',True),('coverage',dict(self.p['coverage'],files=['../secret'])),('coverage',dict(self.p['coverage'],files=[]))]:
   p=copy.deepcopy(self.p);p[field]=value
   with self.assertRaises(ValueError):self.auth(self.signed(p))

if __name__=='__main__':unittest.main()
