import base64
import copy
import hashlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from audit_legacy_history import Snapshot
from approved_batch_history import decrypt_claim
from approved_report import canonical
from bound_issue_input import bind
from ci_issue_continuation import run
from issue_continuation_store import ContinuationStore
from issue_history_snapshot import scan
from issue_key_derivation import identity_key
from issue_precreate_evidence import verify
from report_issue_identity import warning
from supervised_api_trial import encrypt_record
from test_approved_report_batch import case


class ProductionContinuationTests(unittest.TestCase):
    def test_real_history_decrypt_cas_and_once_effect(self):
        self.exercise()

    def test_current_tree_change_refuses_without_create(self):
        self.exercise('moved')

    def test_uncertain_cas_stops_without_create(self):
        self.exercise('cas')

    def test_uncertain_create_never_retries(self):
        self.exercise('create')

    def test_bad_historical_source_refuses_before_login(self):
        self.exercise('source')

    def test_wrong_warning_refuses_before_login(self):
        self.exercise('warning')

    def exercise(self, failure=None):
        pw=b'synthetic-password';seed=identity_key(pw)
        manifest,pin,files=case(1,'1280',1)
        binding=bind(manifest,key_id='ci-issue-v1',seed=seed,kind='nonvehicle',stable_issue_id='synthetic')
        approval=dict(kind='nonvehicle',stableIssueId='synthetic',admission=binding)
        held=dict(schemaVersion=3,noReplay=True,
                  issue=dict(binding,stableIssueId='synthetic',keyId='ci-issue-v1'),
                  record=dict(schemaVersion=1,noReplay=True,manifest=manifest,runId='100',state='creating',
                              photos=[dict(sha256=pin['outgoingSha256'],state='pending')]))
        cipher=encrypt_record(held,pw)
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);repo=root/'repo';repo.mkdir()
            subprocess.run(['git','init','-q',str(repo)],check=True)
            path='api-issues/'+binding['issueIdentity']+'.aesgcm'
            (repo/'api-issues').mkdir();(repo/path).write_bytes(cipher)
            (repo/'ledger.json').write_text(json.dumps(dict(version=1,reports={},photos={})))
            subprocess.run(['git','-C',str(repo),'add','.'],check=True)
            subprocess.run(['git','-C',str(repo),'-c','user.name=Synthetic','-c','user.email=synthetic@example.invalid','commit','-qm','synthetic'],check=True)
            commit=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip()
            snap=Snapshot(repo,commit)
            ledger=copy.copy(snap);ledger.entries={k:v for k,v in snap.entries.items() if not k.startswith('api-issues/')}
            trees=[{p:e[2]for p,e in s.entries.items()}for s in [snap,ledger]]
            proof=dict(priorRunId='100',priorSource='a'*40,priorArtifactSHA256=hashlib.sha256(b'zip').hexdigest(),
                       priorLogSHA256=hashlib.sha256(b'log').hexdigest(),priorClaimBlob=snap.entries[path][2],
                       priorClaimSHA256=hashlib.sha256(cipher).hexdigest(),manifestSHA256=binding['manifestSha256'],issueIdentity=binding['issueIdentity'])
            oids={hashlib.sha256(data).hexdigest():hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()for name,data in files.items()if name.startswith(('originals/','photos/'))}
            history=scan([snap,ledger],pin['originalSha256'],pin['outgoingSha256'],binding['issueIdentity'],pw,key_id='ci-issue-v1',seed=seed,photo_oids=oids)
            continuation=dict(proof=proof,historyAcknowledgment=warning(pin['originalSha256'],binding['issueIdentity'],binding['manifestSha256'],history['snapshot']))
            if failure=='warning':continuation['historyAcknowledgment']['evidenceSnapshot']='0'*64
            events=[];writes=[]
            class Response(io.BytesIO):
                def __enter__(self):return self
                def __exit__(self,*args):self.close()
            class Open:
                def open(self,request,timeout):
                    payload=json.loads(request.data);raw=base64.b64decode(payload['content']);p=request.full_url.split('/contents/')[1]
                    assert payload.get('sha')==trees[0].get(p)
                    oid=hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
                    writes.append(json.loads(decrypt_claim(raw,pw)))
                    if failure=='cas':raise TimeoutError()
                    trees[0][p]=oid
                    return Response(json.dumps(dict(content=dict(sha=oid))).encode())
            def store(*args,**kwargs):return ContinuationStore(*args,**kwargs,opener=Open())
            class Api:
                def preflight(self,reports):events.append('login')
                def create(self,report):
                    events.append('create')
                    if failure=='create':raise TimeoutError()
                    return dict(CaseIdInCRM='synthetic-case',WebCaseIdInCRM='synthetic-web')
                def attach(self,*args):events.append('attach');return True
            # Synthetic evidence port exercises the production call chain; verifier
            # failure is deliberately not converted into caller-provided proof.
            def evidence_fetch(p,env):return {'synthetic':True}
            def evidence_verify(p,**kwargs):
                self.assertEqual(cipher,kwargs['claim_cipher'])
                if failure=='source':raise ValueError('source mismatch')
                return json.loads(decrypt_claim(kwargs['claim_cipher'],pw)),copy.deepcopy(p)
            def current():
                result=copy.deepcopy(trees)
                if failure=='moved':result[0]['unrelated']='f'*40
                return result
            with patch('ci_issue_continuation.verify_evidence',side_effect=evidence_verify):
                args=dict(snapshots=[snap,ledger],photo_oids=oids,key_id='ci-issue-v1',seed=seed,password=pw,token='synthetic',api=Api(),guard=lambda:None,current_trees=current,run_id='101',env={},evidence_fetch=evidence_fetch,store=store)
                if failure:
                    with self.assertRaises((ValueError,TimeoutError)):run([manifest],[approval],continuation,**args)
                    self.assertNotIn('attach',events)
                    self.assertEqual(1 if failure=='create' else 0,events.count('create'))
                else:
                    result=run([manifest],[approval],continuation,**args)
                    self.assertEqual('complete',result['state'])
                    self.assertEqual(['login','create','attach'],events)
                    self.assertEqual('reserved',writes[0]['state'])
                    self.assertTrue(all(x['issue']==held['issue']for x in writes if 'issue'in x))
                    self.assertEqual('complete',writes[-1]['state'])


if __name__=='__main__':unittest.main()
