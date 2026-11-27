import contextlib,io,tempfile,unittest,urllib.error
from pathlib import Path
from diagnose_batch_input import diagnose

class ProbeTests(unittest.TestCase):
 def exercise(self,fail=None):
  events=[];out=io.StringIO();canary='synthetic-private-secret-path-body'
  def source(env):
   events.append('source')
   if fail=='SOURCE':raise ValueError(canary)
  def fetch(path,**kwargs):
   events.append('fetch');path.write_bytes(b'synthetic')
   if fail=='STAGING':raise ValueError(canary)
  def decrypt(args,**kwargs):
   events.append('decrypt')
   self.assertNotIn(canary,' '.join(args));self.assertEqual(set(kwargs['env']),{'PATH','TRIAL_DATA_KEY'})
   Path(args[args.index('-out')+1]).write_bytes(b'synthetic')
   if fail=='DECRYPT':raise ValueError(canary)
  def reader(path):
   events.append('validate')
   if fail=='VALIDATE':raise ValueError(canary)
  with tempfile.TemporaryDirectory() as td,contextlib.redirect_stdout(out):
   result=diagnose(dict(PATH='/synthetic',TRIAL_DATA_KEY=canary,UNRELATED=canary),source=source,fetch=fetch,decrypt=decrypt,reader=reader,root_parent=td)
   self.assertEqual([],list(Path(td).iterdir()))
  self.assertNotIn(canary,out.getvalue());return result,events,out.getvalue()
 def test_success_has_only_read_decrypt_validate_and_cleanup(self):
  result,events,out=self.exercise();self.assertEqual(result,0);self.assertEqual(events,['source','fetch','decrypt','validate']);self.assertIn('VALIDATE_OK',out)
 def test_each_refusal_stops_before_later_phase_and_cleans_private_files(self):
  for i,phase in enumerate(['SOURCE','STAGING','DECRYPT','VALIDATE']):
   result,events,out=self.exercise(phase);self.assertEqual(result,1);self.assertEqual(len(events),i+1);self.assertIn('phase='+phase,out)
 def test_real_fetch_http_failure_logs_only_allowlisted_status(self):
  class Opener:
   def open(self,*a,**k):raise urllib.error.HTTPError('https://synthetic.invalid/private',404,'secret-canary',{},None)
  env=dict(BATCH_PRIVATE_REF='a'*40,BATCH_PRIVATE_PATH='batches/synthetic/input.zip.enc',BATCH_APPROVED_OUTER_SHA256='b'*64,PRIVATE_LOOKUP_READ_TOKEN='secret-canary')
  out=io.StringIO()
  with contextlib.redirect_stdout(out):self.assertEqual(1,diagnose(env,source=lambda _:None,opener=Opener()))
  self.assertIn('status=404',out.getvalue());self.assertNotIn('secret-canary',out.getvalue());self.assertNotIn('https',out.getvalue())
 def test_workflow_has_no_municipal_identity_or_write_paths(self):
  text=(Path(__file__).resolve().parents[1]/'.github/workflows/diagnose-batch-input.yml').read_text()
  for absent in ['REPORTER_','J106_','VPN_','contents: write','issues: write','approved_batch_worker.py']:
   self.assertNotIn(absent,text)
  self.assertIn("github.ref == 'refs/heads/submission/input-diagnostic-20261127'",text)
  self.assertIn("environment: submission-no-review",text)

if __name__=='__main__':unittest.main()
