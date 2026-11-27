import unittest,json,hashlib,io
from unittest.mock import patch
from issue_claim_store import IssueClaim

class Response(io.BytesIO):
 def __enter__(self):return self
 def __exit__(self,*args):self.close()
class Opener:
 def __init__(self):self.requests=[];self.fail=False
 def open(self,request,timeout):
  self.requests.append(request)
  if self.fail:raise TimeoutError('synthetic uncertainty')
  import base64
  body=json.loads(request.data);blob=base64.b64decode(body['content']);oid=hashlib.sha1(b'blob '+str(len(blob)).encode()+b'\0'+blob).hexdigest()
  return Response(json.dumps(dict(content=dict(sha=oid))).encode())
class StoreTests(unittest.TestCase):
 def test_new_namespace_and_exact_cas(self):
  o=Opener();c=IssueClaim('a'*64,'synthetic-token',b'synthetic-password',dict(issueIdentity='a'*64,kind='nonvehicle'),opener=o)
  c.save(dict(state='reserved'));c.save(dict(state='creating'))
  self.assertIn('/api-issues/',o.requests[0].full_url);self.assertNotIn('/api-trials/',o.requests[0].full_url)
  self.assertNotIn('sha',json.loads(o.requests[0].data));self.assertIn('sha',json.loads(o.requests[1].data))
 def test_uncertain_persistence_poison_no_retry(self):
  o=Opener();o.fail=True;c=IssueClaim('a'*64,'synthetic-token',b'synthetic-password',dict(issueIdentity='a'*64,kind='nonvehicle'),opener=o)
  with self.assertRaises(ValueError):c.save(dict(state='reserved'))
  o.fail=False
  with self.assertRaises(ValueError):c.save(dict(state='reserved'))
  self.assertEqual(1,len(o.requests))
if __name__=='__main__':unittest.main()
