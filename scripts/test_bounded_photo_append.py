import copy,hashlib,io,json,unittest
from PIL import Image
from supervised_api_trial import encrypt_record
from bounded_photo_append import validate,derivative
from approved_photo_append import execute

class BoundedTests(unittest.TestCase):
 def setUp(self):
  self.pw=b'synthetic-password';self.case=dict(CaseIdInCRM='00000000-0000-0000-0000-000000000000',WebCaseIdInCRM='11111111-1111-1111-1111-111111111111')
  self.target='a'*64;self.docs={};self.photos={}
  def enc(value):return encrypt_record(value,self.pw)
  prior=dict(state='complete',noReplay=True,plan=dict(targetOriginal=self.target,case=self.case,photos=[dict(sourceOriginal=str(n)*64,sha256=str(n+4)*64)for n in range(1,5)]),photos=[dict(state='attached',sha256=str(n+4)*64)for n in range(1,5)])
  identity=hashlib.sha256(json.dumps(self.case,sort_keys=True).encode()).hexdigest()
  self.docs['api-photo-appends/'+identity+'.aesgcm']=enc(prior)
  self.docs['api-trials/'+self.target+'.aesgcm']=enc(dict(state='complete',photosAttached=True,case=self.case,manifest=dict(originals=[dict(sha256=self.target)],report=dict(photos=[dict(sha256='b'*64)]))))
  self.plan=dict(schemaVersion=2,targetOriginal=self.target,case=self.case,photos=[],previousJournalBlob='c'*40,archiveCommit='d'*40,ledgerCommit='e'*40)
  for n in range(1,21):
   im=Image.new('RGB',(50+n,60),(n*9,100,180));b=io.BytesIO();im.save(b,'JPEG');raw=b.getvalue();original=hashlib.sha256(raw).hexdigest();out=derivative(raw);sha=hashlib.sha256(out).hexdigest()
   path=f'reports/synthetic-{n}/report.json';report=dict(id=f'synthetic-{n}',address=dict(street='חרל״פ'),photo_sha256=original,submission=dict(case=dict(WebCaseIdInCRM=f'synthetic-{n}')))
   self.docs[path]=json.dumps(report).encode();self.docs[path.replace('report.json','original.jpg')]=raw
   self.docs['api-trials/'+original+'.aesgcm']=enc(dict(state='complete',photoAttached=True,originalHash=original,case=report['submission']['case']))
   self.plan['photos'].append(dict(path=f'photos/{n}.jpg',sha256=sha,sourceOriginal=original,reportPath=path,reportBlob='f'*40,originalPath=path.replace('report.json','original.jpg'),originalBlob='f'*40,provenance=dict(kind='api',blob='f'*40)))
   self.photos[f'photos/{n}.jpg']=out
 def read(self,branch,path,blob):return self.docs[path]
 def check(self,plan=None):return validate(plan or self.plan,self.photos,self.read,password=self.pw)
 def test_twenty_new(self):self.assertEqual(self.plan,self.check())
 def test_count_not_twenty(self):
  p=copy.deepcopy(self.plan);p['photos'].pop()
  with self.assertRaises(ValueError):self.check(p)
 def test_duplicate_original(self):
  p=copy.deepcopy(self.plan);p['photos'][1]['sourceOriginal']=p['photos'][0]['sourceOriginal']
  with self.assertRaises(ValueError):self.check(p)
 def test_changed_pixels(self):
  self.photos['photos/1.jpg']=self.photos['photos/2.jpg']
  with self.assertRaises(ValueError):self.check()
 def test_unfiled_source(self):
  p=self.plan['photos'][0];self.docs['api-trials/'+p['sourceOriginal']+'.aesgcm']=encrypt_record(dict(state='creating'),self.pw)
  with self.assertRaises(ValueError):self.check()
 def test_previous_uncertain(self):
  key=next(k for k in self.docs if k.startswith('api-photo-appends/'));self.docs[key]=encrypt_record(dict(state='attaching'),self.pw)
  with self.assertRaises(ValueError):self.check()
 def test_twenty_once_and_unknown_stop(self):
  events=[];saved=[]
  class Journal:
   def save(self,value):saved.append(copy.deepcopy(value))
  class Api:
   def request(self,operation,**kwargs):
    events.append(operation)
    if operation=='attach'and events.count('attach')==7:raise TimeoutError()
  with self.assertRaises(TimeoutError):execute(self.plan,Api(),Journal(),lambda:None)
  self.assertEqual(7,events.count('attach'));self.assertEqual('attaching',saved[-1]['state']);self.assertEqual('attaching',saved[-1]['photos'][6]['state'])

if __name__=='__main__':unittest.main()
