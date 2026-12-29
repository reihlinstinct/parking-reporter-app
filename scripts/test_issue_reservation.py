import hashlib
import unittest
from approved_report import canonical
import copy
from test_approved_report import fixture
class Ports:
 def __init__(self):
  self.manifest=fixture(count=1,category='1280')[0];self.events=[];self.slots=set()
 def factory(self,identity):
  outer=self
  class Claim:
   created=False
   def save(self,record):
    if not self.created:
     if identity in outer.slots:raise ValueError('held')
     outer.slots.add(identity);self.created=True
    outer.events.append('save:'+record['state'])
  return Claim()
 def guard(self):self.events.append('guard')
 def preflight(self,reports):self.events.append('preflight')
 def create(self,report):self.events.append('create');return dict(CaseIdInCRM='00000000-0000-0000-0000-000000000000',WebCaseIdInCRM='synthetic-case')
 def attach(self,*args):self.events.append('attach');return True
from issue_reservation import execute
from report_issue_identity import warning

class ReservationTests(unittest.TestCase):
 def setUp(self):
  self.p=Ports();self.p.manifest['report']['text']='Synthetic infrastructure wording.';self.identity='d'*64
  self.evidence=dict(snapshot='e'*64,reused=True,sameIssueHeld=False)
  self.admission=dict(issueIdentity=self.identity,kind='nonvehicle',manifestSha256=hashlib.sha256(canonical(self.p.manifest).encode()).hexdigest())
 def run_case(self):return execute(self.p.manifest,self.identity,self.admission,self.p.factory,self.p,self.p.guard,'synthetic-run',lambda *args:dict(self.evidence))
 def ack(self):self.admission['acknowledgment']=warning(self.p.manifest['originals'][0]['sha256'],self.identity,self.admission['manifestSha256'],self.evidence['snapshot'])
 def test_warning_without_reservation_or_municipal_calls(self):
  # Issue #1156: non-vehicle reuse now reserves with the warning recorded instead of stopping.
  r=self.run_case();self.assertEqual(r['state'],'complete');self.assertTrue(self.p.slots);self.assertTrue(self.p.events)
 def test_bound_acknowledgment_allows_one_issue(self):
  self.ack();r=self.run_case();self.assertEqual(r['state'],'complete');self.assertEqual(self.p.slots,{self.identity})
  with self.assertRaises(ValueError):self.run_case()
  self.assertEqual(self.p.events.count('create'),1)
 def test_held_same_issue_never_becomes_warning_override(self):
  self.ack();self.evidence['sameIssueHeld']=True
  with self.assertRaises(ValueError):self.run_case()
  self.assertEqual(self.p.events,[])
 def test_changed_manifest_refuses_ack(self):
  self.ack();self.p.manifest['report']['text']='Different text'
  with self.assertRaises(ValueError):self.run_case()
  self.assertEqual(self.p.events,[])
 def test_vehicle_cannot_call_nonvehicle_path(self):
  self.p.manifest['report'].update(subjectCode='1145',plate='1234567');self.admission['manifestSha256']=hashlib.sha256(canonical(self.p.manifest).encode()).hexdigest()
  with self.assertRaises(ValueError):self.run_case()
  self.assertEqual(self.p.events,[])

class VehicleCategoryTests(unittest.TestCase):
 def setUp(self):
  self.p=Ports();self.p.manifest['report']['text']='Synthetic vehicle wording.';self.identity='d'*64
  self.evidence=dict(snapshot='e'*64,reused=True,sameIssueHeld=False)
 def _run(self,category):
  self.p.manifest['report'].update(subjectCode=category,plate='1234567')
  admission=dict(issueIdentity=self.identity,kind='vehicle',manifestSha256=hashlib.sha256(canonical(self.p.manifest).encode()).hexdigest())
  return execute(self.p.manifest,self.identity,admission,self.p.factory,self.p,self.p.guard,'synthetic-run',lambda *args:dict(self.evidence))
 def test_established_vehicle_categories_still_admitted(self):
  for category in ('1144','1145'):
   self.setUp();self.assertEqual(self._run(category)['state'],'complete',category)
 def test_new_plated_categories_admitted(self):
  for category in ('1068','4418'):
   self.setUp();self.assertEqual(self._run(category)['state'],'complete',category)
 def test_other_plated_categories_still_refused(self):
  for category in ('1280','1015','9999'):
   self.setUp()
   with self.assertRaises(ValueError):
    self._run(category)
  self.assertEqual(self.p.events,[])

class CanonicalReservationRegression(unittest.TestCase):
 def test_noncanonical_alias_refuses_all_ports_with_real_dependencies(self):
  for category in ['01144','001145','01280','0','00','١٢٨٠','1280\n']:
   p=Ports();p.manifest['report']['subjectCode']=category
   admission=dict(issueIdentity='d'*64,kind='nonvehicle',manifestSha256=hashlib.sha256(canonical(p.manifest).encode()).hexdigest())
   calls=[]
   expected = "category number invalid" if category in ["١٢٨٠", "1280\n"] else "noncanonical category refused"
   with self.subTest(category=category),self.assertRaisesRegex(ValueError, expected):
    execute(p.manifest,'d'*64,admission,p.factory,p,p.guard,'synthetic-run',lambda *args:calls.append('legacy'))
   self.assertEqual([],p.events);self.assertEqual([],calls);self.assertFalse(p.slots)

if __name__=='__main__':unittest.main()
