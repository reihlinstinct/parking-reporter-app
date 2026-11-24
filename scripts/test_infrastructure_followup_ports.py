import base64
import copy
import hashlib
import io
import json
import unittest
from unittest.mock import patch
from infrastructure_followup_ports import PrivateFollowupClaim,parent_reader
from supervised_api_trial import encrypt_record
from test_infrastructure_followup import Ports


class PortTests(unittest.TestCase):
    def test_create_only_cas_fixed_namespace(self):
        requests=[]
        class Opener:
            def open(self,request,timeout):
                requests.append(request);b=base64.b64decode(json.loads(request.data)['content'])
                sha=hashlib.sha1(b'blob '+str(len(b)).encode()+b'\x00'+b).hexdigest()
                return io.BytesIO(json.dumps(dict(content=dict(sha=sha))).encode())
        c=PrivateFollowupClaim('a'*64,'synthetic-token',b'synthetic-password',Opener())
        with patch('supervised_api_trial.encrypt_record',side_effect=[b'first',b'second']):
            c.save(dict(state='reserved'));c.save(dict(state='creating'))
        self.assertNotIn('sha',json.loads(requests[0].data));self.assertIn('sha',json.loads(requests[1].data))
        self.assertTrue(all('/infrastructure-followups/'+('a'*64)+'.aesgcm' in r.full_url for r in requests))
        self.assertTrue(all('/api-trials/' not in r.full_url for r in requests))

    def test_accepted_but_lost_ack_is_poisoned_and_not_retried(self):
        class Opener:
            calls=0
            def open(self,*args,**kwargs):self.calls+=1;raise TimeoutError('synthetic timeout after server accepted')
        o=Opener();c=PrivateFollowupClaim('a'*64,'synthetic-token',b'synthetic-password',o)
        for _ in range(2):
            with self.assertRaises(ValueError):c.save(dict(state='reserved'))
        self.assertEqual(o.calls,1)

    def test_parent_is_readonly_pinned_authenticated_and_not_written(self):
        p=Ports();password=b'synthetic-test-password';data=encrypt_record(p.parent,password)
        sha=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\x00'+data).hexdigest()
        doc=dict(type='file',encoding='base64',sha=sha,content=base64.b64encode(data).decode())
        requests=[]
        class Opener:
            def open(self,request,timeout):requests.append(request);return io.BytesIO(json.dumps(doc).encode())
        read=parent_reader('a'*64,'synthetic-token',password,Opener())
        self.assertEqual(read(),(p.parent,sha));self.assertEqual(requests[0].get_method(),'GET')
        doc['sha']='b'*40
        with self.assertRaises(ValueError):read()
        self.assertTrue(all(r.get_method()=='GET' and r.data is None for r in requests))

    def test_two_fresh_ports_contend_same_original_slot(self):
        requests=[];store={}
        class Opener:
            def open(self,request,timeout):
                payload=json.loads(request.data);requests.append(payload)
                if request.full_url in store: raise ValueError('synthetic conflict')
                data=base64.b64decode(payload['content']);sha=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\x00'+data).hexdigest()
                store[request.full_url]=sha
                return io.BytesIO(json.dumps(dict(content=dict(sha=sha))).encode())
        o=Opener();a=PrivateFollowupClaim('a'*64,'synthetic-token',b'synthetic-password',o)
        b=PrivateFollowupClaim('a'*64,'synthetic-token',b'synthetic-password',o)
        a.save(dict(state='reserved'))
        with self.assertRaises(ValueError):b.save(dict(state='reserved'))
        with self.assertRaises(ValueError):b.save(dict(state='reserved'))
        self.assertEqual(len(requests),2);self.assertEqual(len(store),1)
        self.assertTrue(all('sha' not in x for x in requests))

    def test_invalid_parent_identity_rejected_before_network(self):
        for sha in ['../anything','b'*63,'B'*64,None]:
            with self.assertRaises(ValueError):parent_reader(sha,'synthetic-token',b'synthetic-password')

if __name__=='__main__':unittest.main()
