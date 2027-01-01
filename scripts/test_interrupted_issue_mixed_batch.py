"""Exercise real filing/continuation control flow with disposable history and fake effects."""
import base64
import copy
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from approved_batch_history import decrypt_claim
from audit_legacy_history import Snapshot
from bound_issue_input import bind
from ci_issue_batch import execute as file_batch
from interrupted_issue_continuation import establish_plan, execute
from issue_key_derivation import identity_key
from test_approved_report import fixture

KEY = 'synthetic'
SECRET = b'offline-synthetic-key'
PROOF = 'f'*64


def sha(data):
    return hashlib.sha256(data).hexdigest()


class FakeCity:
    def __init__(self):
        self.creates=[]
        self.attachments={}
        self.lost=False

    def preflight(self, reports):
        self.approved = {r['reportId']: copy.deepcopy(r) for r in reports}

    def create(self, report):
        rid=report['reportId']; assert self.approved[rid]==report and rid not in self.creates
        self.creates.append(rid); self.attachments[rid]=[]
        return dict(CaseIdInCRM=f'synthetic-crm-{rid}',WebCaseIdInCRM=f'synthetic-web-{rid}')

    def attach(self, case, report, photo):
        rid=report['reportId']; assert case['CaseIdInCRM']==f'synthetic-crm-{rid}'
        h=photo['sha256']; assert h not in self.attachments[rid]
        self.attachments[rid].append(h)
        if rid=='second' and not self.lost:
            self.lost=True
            raise TimeoutError('attachment accepted but reply lost')
        return True


class MixedBatchContinuationTest(unittest.TestCase):
    def test_complete_uncertain_attachment_and_unstarted_issues(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            def git(*args):
                return subprocess.check_output(['git','-C',str(root),*args],text=True,stderr=subprocess.PIPE).strip()
            git('init','-q')
            (root/'ledger.json').write_text(json.dumps(dict(version=1,reports={},photos={})))
            git('add','ledger.json'); git('-c','user.name=Synthetic','-c','user.email=user@example.invalid',
                                       'commit','--no-gpg-sign','-qm','Fixture')
            snap=Snapshot(root,git('rev-parse','HEAD')); trees=[{p:e[2] for p,e in snap.entries.items()} for _ in (0,1)]
            seed=identity_key(SECRET); approvals=[]; manifests=[]; photo_oids={}
            for rid in ('first','second','third','fourth'):
                m=fixture(count=2,category='1137')[0]; m['report']['reportId']=rid
                for entry in m['originals'] + m['report']['photos']:
                    b=f'{rid}-{entry["path"]}'.encode(); entry['sha256']=sha(b)
                    photo_oids[sha(b)] = hashlib.sha1(b).hexdigest()
                manifests.append(m)
                a=bind(m,key_id=KEY,seed=seed,kind='nonvehicle',stable_issue_id=rid)
                approvals.append(dict(kind='nonvehicle',stableIssueId=rid,admission=a))
            ciphertexts={}
            class Response(io.BytesIO):
                def __enter__(self): return self
                def __exit__(self,*args): self.close()
            class GitHub:
                def open(self, request, timeout):
                    data=json.loads(request.data); content=base64.b64decode(data['content'])
                    oid=hashlib.sha1(b'blob '+str(len(content)).encode()+b'\0'+content).hexdigest()
                    path=request.full_url.split('/contents/')[1]
                    if data.get('sha')!=trees[0].get(path): raise ValueError('fake CAS conflict')
                    trees[0][path]=oid; ciphertexts[path]=content
                    return Response(json.dumps(dict(content=dict(sha=oid))).encode())
            api=FakeCity()
            with self.assertRaisesRegex(TimeoutError,'accepted but reply lost'):
                file_batch(manifests,approvals,snapshots=[snap,snap],photo_oids=photo_oids,key_id=KEY,seed=seed,
                           password=SECRET,token='offline',api=api,guard=lambda:None,current_trees=lambda:trees,
                           run_id='synthetic-original-batch',opener=GitHub())
            self.assertEqual(['first','second'],api.creates)
            issues=[a['admission']['issueIdentity'] for a in approvals]
            def current(issue):
                path=f'api-issues/{issue}.aesgcm'
                return trees[0][path],json.loads(decrypt_claim(ciphertexts[path],SECRET))
            self.assertEqual(['complete','attaching','reserved','reserved'],
                             [current(issue)[1]['record']['state'] for issue in issues])
            archive=copy.deepcopy(ciphertexts); continuations={}
            class Journal:
                def save(self, issue, prior, row):
                    if (continuations[issue][0] if issue in continuations else None)!=prior:
                        raise ValueError('continuation already held')
                    revision=hashlib.sha1(json.dumps(row,sort_keys=True).encode()).hexdigest()
                    continuations[issue]=(revision,copy.deepcopy(row)); return revision
            class AttachOnly:
                attach=api.attach
            first,second,third,fourth=issues
            rev,held=current(first)
            with self.assertRaisesRegex(ValueError,'possible create'):
                establish_plan(first,rev,held,action='complete_reserved',proved=PROOF)
            rev,held=current(second)
            p=establish_plan(second,rev,held,action='attach_only',proved=PROOF,
                             case_inventory=dict(case=held['record']['case'],attached=list(api.attachments['second']),proof=PROOF))
            kwargs=dict(verify=lambda p,phase:True,current=current,journal=Journal())
            self.assertEqual('complete',execute(p,held,api=AttachOnly(),**kwargs)['state'])
            with self.assertRaisesRegex(ValueError,'already held'): execute(p,held,api=AttachOnly(),**kwargs)
            rev,held=current(third)
            p=establish_plan(third,rev,held,action='abort_reserved',proved=PROOF)
            self.assertEqual('aborted',execute(p,held,api=None,**kwargs)['state'])
            rev,held=current(fourth)
            p=establish_plan(fourth,rev,held,action='complete_reserved',proved=PROOF)
            self.assertEqual('complete',execute(p,held,api=api,**kwargs)['state'])
            self.assertEqual(['first','second','fourth'],api.creates)
            self.assertEqual(2,len(api.attachments['second']))
            self.assertEqual(archive,ciphertexts)
