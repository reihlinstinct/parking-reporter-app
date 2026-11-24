import copy
import hashlib
import io
import json
import tarfile
import unittest
import zipfile
from unittest.mock import patch
from cryptography.hazmat.primitives import hashes,padding
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives.ciphers import Cipher,algorithms,modes
from supervised_api_trial import encrypt_record
from issue_precreate_evidence import verify,decode_artifact
import test_issue_precreate_continuation as controller_tests

class EvidenceTests(unittest.TestCase):
    def fixture(self):
        base=controller_tests.ContinuationTest();base.setUp();proof=base.proof;proof['priorSource']='77a0a41a2b3dee666854d0e1722de5cc4fdbf900';claim=base.claim;pw=b'synthetic-password'
        cipher=encrypt_record(claim,pw)
        proof['priorClaimSHA256']=hashlib.sha256(cipher).hexdigest()
        proof['priorClaimBlob']=hashlib.sha1(b'blob '+str(len(cipher)).encode()+b'\0'+cipher).hexdigest()
        content={'result.json.enc':encrypt_record({'reports':[]},pw),
                 'history-check.json.enc':encrypt_record({'issueMode':True},pw),
                 'response-private.jsonl':json.dumps(dict(endpoint='Login',status=200)).encode()}
        tar=io.BytesIO()
        with tarfile.open(fileobj=tar,mode='w:gz')as t:
            for name,data in content.items():
                entry=tarfile.TarInfo('./'+name);entry.size=len(data);t.addfile(entry,io.BytesIO(data))
        salt=b'syn-salt';material=PBKDF2HMAC(algorithm=hashes.SHA256(),length=48,salt=salt,iterations=200000).derive(pw)
        pad=padding.PKCS7(128).padder();padded=pad.update(tar.getvalue())+pad.finalize()
        enc=Cipher(algorithms.AES(material[:32]),modes.CBC(material[32:])).encryptor()
        encrypted=b'Salted__'+salt+enc.update(padded)+enc.finalize()
        zio=io.BytesIO()
        with zipfile.ZipFile(zio,'w')as z:z.writestr('approved-case-batch-evidence.tgz.enc',encrypted)
        artifact=zio.getvalue();proof['priorArtifactSHA256']=hashlib.sha256(artifact).hexdigest()
        log=b'APPROVED_BATCH_HISTORY_REFUSED reason=INVALID_JSON\nAPPROVED_BATCH_STOPPED_RECONCILE_NO_REPLAY\nProcess completed with exit code 1\n'
        proof['priorLogSHA256']=hashlib.sha256(log).hexdigest()
        run=dict(id=100,run_attempt=1,status='completed',conclusion='failure',head_sha=proof['priorSource'],head_branch='main',event='workflow_dispatch',path='.github/workflows/approved-case-batch.yml',actor=dict(id=337939899),repository=dict(id=1411863751))
        jobs=[dict(name=n,status='completed',conclusion=c)for n,c in [('batch-source','success'),('submit-batch','failure')]]
        return proof,dict(run=run,jobs=jobs,artifact_metadata=dict(workflow_run=dict(id=100),name='approved-batch-encrypted',expired=False,digest='sha256:'+proof['priorArtifactSHA256']),artifact_zip=artifact,job_log=log,source_bytes={'synthetic':b'source'},claim_cipher=cipher,claim_blob=proof['priorClaimBlob'],password=pw)

    def test_authenticated_complete_proof(self):
        proof,args=self.fixture()
        with patch('issue_precreate_evidence.SOURCE_FILES',{'synthetic':hashlib.sha256(b'source').hexdigest()}):
            claim,p=verify(proof,**args)
        self.assertEqual(proof,p);self.assertEqual('creating',claim['record']['state'])

    def test_changed_artifact_source_log_claim_or_run_refused(self):
        proof,args=self.fixture()
        changes=[('artifact_zip',b'changed'),('job_log',b'changed'),('claim_cipher',b'changed'),('source_bytes',{'synthetic':b'changed'}),('run',dict(args['run'],conclusion='success'))]
        with patch('issue_precreate_evidence.SOURCE_FILES',{'synthetic':hashlib.sha256(b'source').hexdigest()}):
            for key,value in changes:
                with self.subTest(key=key),self.assertRaises(ValueError):verify(proof,**dict(args,**{key:value}))

    def test_authenticated_inner_envelope_required(self):
        proof,args=self.fixture()
        with self.assertRaises(Exception):decode_artifact(args['artifact_zip'],b'wrong-synthetic-password')

if __name__=='__main__':unittest.main()
