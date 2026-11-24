import copy
import hashlib
import unittest

from approved_report import canonical
from issue_precreate_continuation import execute, validate
from test_approved_report import fixture


class ContinuationTest(unittest.TestCase):
    def setUp(self):
        self.manifest = fixture(count=1)[0]
        self.manifest['report'].pop('plate', None)
        self.manifest['report'].pop('plateClass', None)
        self.manifest['report']['subjectCode'] = '1280'
        msha = hashlib.sha256(canonical(self.manifest).encode()).hexdigest()
        self.proof = dict(priorRunId='100', priorSource='a'*40, priorArtifactSHA256='b'*64,
                          priorLogSHA256='c'*64, priorClaimBlob='d'*40,
                          priorClaimSHA256='e'*64, manifestSHA256=msha, issueIdentity='f'*64)
        self.claim = dict(schemaVersion=3, noReplay=True,
                          issue=dict(kind='nonvehicle', issueIdentity='f'*64, manifestSha256=msha),
                          record=dict(schemaVersion=1, manifest=self.manifest, runId='100',
                                      state='creating', noReplay=True,
                                      photos=[dict(sha256=self.manifest['report']['photos'][0]['sha256'], state='pending')]))

    def validate(self, claim=None, proof=None, **kw):
        args=dict(current_blob='d'*40, current_cipher_sha='e'*64, verified_proof=self.proof)
        args.update(kw)
        return validate(claim or self.claim, proof or self.proof, **args)

    def test_exact(self):
        self.assertEqual(self.manifest, self.validate()[0])

    def test_changed_state_receipt_extra_run_refused(self):
        for state in ['reserved', 'created', 'attaching', 'complete']:
            c=copy.deepcopy(self.claim);c['record']['state']=state
            with self.assertRaises(ValueError):self.validate(c)
        for key,value in [('case',{}),('municipalCreateAccepted',True),('precreateContinuation',{})]:
            c=copy.deepcopy(self.claim);c['record'][key]=value
            with self.assertRaises(ValueError):self.validate(c)

    def test_changed_current_blob_cipher_or_unverified_proof_refused(self):
        for kw in [dict(current_blob='0'*40),dict(current_cipher_sha='0'*64),dict(verified_proof={})]:
            with self.assertRaises(ValueError):self.validate(**kw)
        p=dict(self.proof);p['untrustedExtra']=True
        with self.assertRaises(ValueError):self.validate(proof=p)

    def test_changed_manifest_photo_or_prior_run_refused(self):
        for field,value in [('runId','101'),('photos',[dict(state='attached')])]:
            c=copy.deepcopy(self.claim);c['record'][field]=value
            with self.assertRaises(ValueError):self.validate(c)
        c=copy.deepcopy(self.claim);c['record']['manifest']['report']['text']+=' changed'
        with self.assertRaises(ValueError):self.validate(c)

    def ports(self, fail=None):
        self.events=[]
        outer=self
        class Store:
            revision='d'*40
            def save(self, value):
                outer.events.append(('issue',copy.deepcopy(value)))
                if fail=='issue':raise ValueError('uncertain CAS')
        class Journal:
            revision=None
            def save(self,value):
                outer.events.append(('journal',copy.deepcopy(value)))
                if fail=='journal':raise ValueError('uncertain journal')
        class Api:
            def preflight(self,reports):outer.events.append(('preflight',None))
            def create(self,report):
                outer.events.append(('create',None))
                if fail=='create':raise TimeoutError()
                return dict(CaseIdInCRM='synthetic-case',WebCaseIdInCRM='synthetic-web')
            def attach(self,*args):outer.events.append(('attach',None));return True
        def guard():
            outer.events.append(('guard',None))
            if fail=='guard':raise ValueError('guard')
        return dict(issue_cas=Store(),attempt_journal=Journal(),api=Api(),guard=guard)

    def run_execute(self, fail=None, **kwargs):
        ports=self.ports(fail);ports.update(kwargs)
        return execute(self.claim,self.proof,current_blob='d'*40,current_cipher_sha='e'*64,
                       verified_proof=self.proof,run_id='101',**ports)

    def test_success_once_same_identity_preserved(self):
        out=self.run_execute()
        self.assertEqual('complete',out['state'])
        self.assertEqual(1,sum(k=='create' for k,v in self.events))
        self.assertEqual(1,sum(k=='attach' for k,v in self.events))
        saved=[v for k,v in self.events if k=='issue']
        self.assertTrue(all(v['issue']==self.claim['issue'] for v in saved))
        create=next(i for i,(k,v)in enumerate(self.events)if k=='create')
        self.assertEqual('guard',self.events[create-1][0])
        self.assertIn('precreateContinuation',saved[0]['record'])

    def test_uncertain_persistence_never_creates(self):
        for fail in ['issue','journal','guard']:
            with self.subTest(fail=fail):
                with self.assertRaises(ValueError):self.run_execute(fail)
                self.assertFalse(any(k=='create' for k,v in self.events))

    def test_existing_attempt_journal_refused(self):
        class Existing:
            revision='a'*40
        with self.assertRaisesRegex(ValueError, 'create-only'):
            self.run_execute(attempt_journal=Existing())
        self.assertFalse(any(k=='create' for k,v in self.events))

    def test_uncertain_create_never_retries(self):
        with self.assertRaises(TimeoutError):self.run_execute('create')
        self.assertEqual(1,sum(k=='create' for k,v in self.events))
        self.assertFalse(any(k=='attach' for k,v in self.events))


if __name__=='__main__':unittest.main()
