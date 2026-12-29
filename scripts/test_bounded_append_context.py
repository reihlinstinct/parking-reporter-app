import base64,copy,hashlib,io,json,unittest,subprocess,tarfile,os,sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from bounded_append_context import Context
from bounded_photo_append import verify_source

class ContextTests(unittest.TestCase):
 def fixture(self):
  plan=dict(archiveCommit='a'*40,ledgerCommit='b'*40,case=dict(WebCaseIdInCRM='synthetic'))
  env=dict(BATCH_PRIVATE_CONTENTS_TOKEN='synthetic',TRIAL_DATA_KEY='synthetic-password')
  trees=[{'original':'c'*40},{}]
  with patch('bounded_append_context.private_heads',return_value=['a'*40,'b'*40]),patch('bounded_append_context.private_trees',return_value=copy.deepcopy(trees)):
   context=Context(plan,env)
  return context,plan,trees
 def test_moved_tree_refused(self):
  context,plan,trees=self.fixture();trees[0]['changed']='d'*40
  with patch('bounded_append_context.private_trees',return_value=trees),self.assertRaises(ValueError):context.check()
 def test_existing_continuation_refused(self):
  context,plan,trees=self.fixture();identity=hashlib.sha256(json.dumps(plan['case'],sort_keys=True).encode()).hexdigest();context.trees[0]['api-photo-append-continuations/'+identity+'.aesgcm']='e'*40
  with TemporaryDirectory()as td,self.assertRaises(ValueError):context.journal(plan,Path(td))
 def test_real_encrypted_create_only_cas_fence(self):
  context,plan,trees=self.fixture();requests=[]
  class Response(io.BytesIO):
   def __enter__(self):return self
   def __exit__(self,*args):self.close()
  class Open:
   def open(self,request,timeout):
    body=json.loads(request.data);raw=base64.b64decode(body['content']);oid=hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest();path=request.full_url.split('/contents/')[1]
    assert body.get('sha')==trees[0].get(path);trees[0][path]=oid;requests.append(body)
    return Response(json.dumps(dict(content=dict(sha=oid))).encode())
  with TemporaryDirectory()as td,patch('supervised_api_trial.urllib.request.build_opener',return_value=Open()),patch('bounded_append_context.private_trees',side_effect=lambda _:copy.deepcopy(trees)):
   journal=context.journal(plan,Path(td));journal.save(dict(state='reserved'));journal.save(dict(state='attaching'));context.check()
  self.assertNotIn('sha',requests[0]);self.assertIn('sha',requests[1])
 def test_bad_ack_poisoned_never_retried(self):
  context,plan,trees=self.fixture();calls=[]
  class Response(io.BytesIO):
   def __enter__(self):return self
   def __exit__(self,*args):self.close()
  class Open:
   def open(self,*args,**kwargs):calls.append(1);return Response(b'{"content":{"sha":"wrong"}}')
  with TemporaryDirectory()as td,patch('supervised_api_trial.urllib.request.build_opener',return_value=Open()),patch('bounded_append_context.private_trees',return_value=trees):
   journal=context.journal(plan,Path(td))
   with self.assertRaises(ValueError):journal.save(dict(state='reserved'))
   with self.assertRaises(ValueError):journal.save(dict(state='reserved'))
  self.assertEqual(1,len(calls))
 def test_immutable_read_pins_and_gitblob_integrity(self):
  context,plan,trees=self.fixture();raw=b'synthetic-read';oid=hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest();context.trees[0]['safe/source.json']=oid
  class Response(io.BytesIO):
   def __enter__(self):return self
   def __exit__(self,*args):self.close()
  class Open:
   def open(self,request,timeout):
    assert request.full_url.endswith('/git/blobs/'+oid)
    return Response(raw)
  with patch('bounded_append_context.urllib.request.build_opener',return_value=Open()):
   self.assertEqual(raw,context.read('archive','safe/source.json',oid))
   with self.assertRaises(ValueError):context.read('archive','safe/source.json','f'*40)
  context.cache.clear()
  with patch('bounded_append_context.urllib.request.build_opener',return_value=type('Bad',(),{'open':lambda *args,**kwargs:Response(b'changed')})()),self.assertRaises(ValueError):context.read('archive','safe/source.json',oid)
 def test_app_encrypted_bundle_actual_provenance_path(self):
  password=b'synthetic-password';original='a'*64;report=dict(id='synthetic',submission=dict(case=dict(WebCaseIdInCRM='synthetic-case')))
  reservation=dict(no_refile=True,photo_sha256=original,case=dict(WebCaseIdInCRM='synthetic-case'))
  state=dict(status='complete',case=dict(WebCaseIdInCRM='synthetic-case'))
  def bundle(value,responses):
   with TemporaryDirectory()as td:
    root=Path(td)
    with tarfile.open(root/'in','w:gz')as t:
     for name,data in [('live-e2e-submission-state.json',json.dumps(value).encode()),('live-e2e-response-log.jsonl',b'\n'.join(json.dumps(x).encode()for x in responses))]:
      member=tarfile.TarInfo(name);member.size=len(data);t.addfile(member,io.BytesIO(data))
    subprocess.run(['openssl','enc','-aes-256-cbc','-pbkdf2','-md','sha256','-iter','200000','-salt','-in',str(root/'in'),'-out',str(root/'out'),'-pass','env:TRIAL_DATA_KEY'],env=dict(os.environ,TRIAL_DATA_KEY=password.decode()),check=True,stderr=subprocess.DEVNULL)
    return (root/'out').read_bytes()
  responses=[dict(endpoint=x,status=200,body=json.dumps(dict(Success=True)))for x in ['CreateCase','AddFileToCase']]
  cipher=bundle(state,responses);provenance=dict(kind='app',reservationBlob='b'*40,bundleBlob='c'*40)
  def read(branch,path,blob):return json.dumps(reservation).encode()if path.startswith('app-reservations/')else cipher
  verify_source(provenance,report,original,read,password)
  for changed in [dict(state,status='attaching'),dict(state,case=dict(WebCaseIdInCRM='other'))]:
   cipher=bundle(changed,responses)
   with self.assertRaises(ValueError):verify_source(provenance,report,original,read,password)
  cipher=bundle(state,[responses[0],dict(responses[1],status=403)])
  with self.assertRaises(ValueError):verify_source(provenance,report,original,read,password)
 def test_actual_main_real_context_validator_encrypted_journal_twenty_once(self):
  import approved_photo_append as app
  from test_bounded_photo_append import BoundedTests
  fixture=BoundedTests();fixture.setUp();plan=fixture.plan;docs=fixture.docs
  def oid(raw):return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
  trees=[{path:oid(raw)for path,raw in docs.items()},{}];objects={oid(raw):raw for raw in docs.values()}
  identity=hashlib.sha256(json.dumps(plan['case'],sort_keys=True).encode()).hexdigest()
  plan['previousJournalBlob']=trees[0]['api-photo-appends/'+identity+'.aesgcm']
  for photo in plan['photos']:
   photo['reportBlob']=trees[0][photo['reportPath']];photo['originalBlob']=trees[0][photo['originalPath']]
   photo['provenance']['blob']=trees[0]['api-trials/'+photo['sourceOriginal']+'.aesgcm']
  events=[];writes=[]
  class Response(io.BytesIO):
   def __enter__(self):return self
   def __exit__(self,*args):self.close()
  class Open:
   def open(self,request,timeout):
    if request.data is None:return Response(objects[request.full_url.rsplit('/',1)[1]])
    body=json.loads(request.data);raw=base64.b64decode(body['content']);path=request.full_url.split('/contents/')[1]
    assert body.get('sha')==trees[0].get(path);trees[0][path]=oid(raw);writes.append(body)
    return Response(json.dumps(dict(content=dict(sha=oid(raw)))).encode())
  class Api:
   def __init__(self,*args):pass
   def request(self,operation,**kwargs):events.append(operation)
   def close(self):events.append('close')
  with TemporaryDirectory()as td:
   root=Path(td);work=root/'work';cp=root/'classpath';cp.write_text('synthetic')
   def path(value):return work if value=='/tmp/approved-photo-append'else cp if value=='app/build/batch-bridge/classpath.txt'else Path(value)
   def stage(dest,**kwargs):dest.write_bytes(b'encrypted')
   def decrypt(args,**kwargs):
    import zipfile
    with zipfile.ZipFile(work/'input.zip','w')as z:
     z.writestr('plan.json',json.dumps(plan))
     for name,raw in fixture.photos.items():z.writestr(name,raw)
   env=dict(PHOTO_APPEND_CONFIRM='APPEND_TWENTY_MORE_ONCE',TRIAL_DATA_KEY=fixture.pw.decode(),BATCH_PRIVATE_CONTENTS_TOKEN='synthetic')
   old_umask=os.umask(0o077)
   try:
    with patch.dict(os.environ,env,clear=True),patch.object(app,'Path',side_effect=path),patch.object(app,'source_guard'),patch.object(app,'stage',side_effect=stage),patch.object(app.subprocess,'run',side_effect=decrypt),patch.object(app,'BridgeAdapter',Api),patch('bounded_append_context.private_heads',return_value=[plan['archiveCommit'],plan['ledgerCommit']]),patch('bounded_append_context.private_trees',side_effect=lambda _:copy.deepcopy(trees)),patch('bounded_append_context.urllib.request.build_opener',return_value=Open()),patch('trial.l2tp.verify_municipal_routes'):
     self.assertEqual(0,app.main())
   finally:os.umask(old_umask)
   from approved_batch_history import decrypt_claim
   result=json.loads(decrypt_claim((work/'result.json.enc').read_bytes(),fixture.pw))
   self.assertEqual('complete',result['state']);self.assertEqual(20,sum(x['state']=='attached'for x in result['photos']))
  self.assertEqual(20,events.count('attach'));self.assertEqual(1,events.count('login'));self.assertNotIn('create',events)
  self.assertNotIn('sha',writes[0]);self.assertEqual(42,len(writes))
 def test_ledger_exact_receipt_and_original(self):
  original='a'*64;report=dict(submission=dict(case=dict(WebCaseIdInCRM='synthetic')))
  provenance=dict(kind='ledger',blob='b'*40,key='c'*64,digest='d'*64)
  ledger=dict(reports={'c'*64:dict(photo_sha256=original,digest='d'*64,state=dict(status='complete',case=dict(WebCaseIdInCRM='synthetic')))})
  verify_source(provenance,report,original,lambda *args:json.dumps(ledger).encode(),b'synthetic-password')
  ledger['reports']['c'*64]['state']['status']='creating'
  with self.assertRaises(ValueError):verify_source(provenance,report,original,lambda *args:json.dumps(ledger).encode(),b'synthetic-password')

if __name__=='__main__':unittest.main()
