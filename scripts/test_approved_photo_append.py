import copy
import hashlib
import unittest
from approved_photo_append import validate, execute

class Tests(unittest.TestCase):
    def setUp(self):
        self.photo=b'\xff\xd8\xffsynthetic';sha=hashlib.sha256(self.photo).hexdigest();self.target='a'*64;self.original='b'*64
        self.case=dict(CaseIdInCRM='00000000-0000-0000-0000-000000000000',WebCaseIdInCRM='11111111-1111-1111-1111-111111111111',CaseNumberInCRM=None)
        self.plan=dict(schemaVersion=1,targetOriginal=self.target,case=self.case,photos=[dict(path='photos/1.jpg',sha256=sha,sourceOriginal=self.original)])
        self.claims={self.target:dict(state='complete',photosAttached=True,case=self.case,manifest=dict(originals=[dict(sha256=self.target)],report=dict(photos=[dict(sha256='c'*64)]))),self.original:dict(state='complete',photosAttached=True,manifest=dict(originals=[dict(sha256=self.original)],report=dict(photos=[dict(sha256=sha)])))}
    def run_validate(self,p=None,photos=None):return validate(p or self.plan,photos or {'photos/1.jpg':self.photo},self.claims.__getitem__)
    def test_valid(self):self.assertEqual(self.run_validate(),self.plan)
    def test_target_mismatch(self):
        p=copy.deepcopy(self.plan);p['case']['WebCaseIdInCRM']='22222222-2222-2222-2222-222222222222'
        with self.assertRaises(ValueError):self.run_validate(p)
    def test_target_unknown(self):
        self.claims[self.target]['state']='creating'
        with self.assertRaises(ValueError):self.run_validate()
    def test_bad_hash(self):
        with self.assertRaises(ValueError):self.run_validate(photos={'photos/1.jpg':b'wrong'})
    def test_wrong_source(self):
        self.claims[self.original]['manifest']['report']['photos'][0]['sha256']='d'*64
        with self.assertRaises(ValueError):self.run_validate()
    def test_existing_duplicate(self):
        self.claims[self.target]['manifest']['report']['photos']=copy.deepcopy(self.claims[self.original]['manifest']['report']['photos'])
        with self.assertRaises(ValueError):self.run_validate()
    def test_total_cap(self):
        self.claims[self.target]['manifest']['report']['photos']*=5
        with self.assertRaises(ValueError):self.run_validate()
    def test_traversal(self):
        p=copy.deepcopy(self.plan);p['photos'][0]['path']='../bad'
        with self.assertRaises(ValueError):self.run_validate(p)
    def test_success_has_no_create(self):
        events=[]
        class Api:
            def request(self,operation,**payload):events.append(operation)
        class Journal:
            def save(self,record):events.append(record['state'])
        result=execute(self.plan,Api(),Journal(),lambda:None)
        self.assertEqual(events,['reserved','login','attaching','attach','attaching','complete']);self.assertEqual(result['state'],'complete')
    def test_durable_failure_no_network(self):
        class Journal:
            def save(self,r):raise ValueError('held')
        class Api:
            def request(self,*a,**k):raise AssertionError('traffic')
        with self.assertRaises(ValueError):execute(self.plan,Api(),Journal(),lambda:None)
    def test_guard_after_slow_intent(self):
        events=[]
        class Journal:
            def save(self,r):events.append(r['state'])
        class Api:
            def request(self,op,**kw):events.append(op)
        def guard():
            if events and events[-1]=='attaching':raise ValueError('expired')
        with self.assertRaises(ValueError):execute(self.plan,Api(),Journal(),guard)
        self.assertEqual(events,['reserved','login','attaching'])
    def test_uncertain_stops(self):
        saves=[];calls=[]
        class Journal:
            def save(self,r):saves.append(copy.deepcopy(r))
        class Api:
            def request(self,op,**kw):
                calls.append(op)
                if op=='attach':raise ValueError('uncertain')
        with self.assertRaises(ValueError):execute(self.plan,Api(),Journal(),lambda:None)
        self.assertEqual(calls,['login','attach']);self.assertEqual(saves[-1]['photos'][0]['state'],'attaching')

if __name__=='__main__':unittest.main()
