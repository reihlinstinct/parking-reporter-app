"""Run the owner staging entry point against real local Git, never GitHub."""
import base64
import hashlib
import json
import shutil
from pathlib import Path
import subprocess
import tempfile
import unittest

from audit_legacy_history import Snapshot
from bound_issue_input import bind
from issue_transport_lineage import ArchiveRevision
from stage_issue_ack_owner import stage_owner_upload
from supervised_api_trial import encrypt_record
from test_approved_report_batch import case, package


class OwnerStageTest(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory(); self.addCleanup(temporary.cleanup)
        self.repo=Path(temporary.name)
        self.git('init','-q')
        self.git('config','user.name','Test')
        self.git('config','user.email','test@example.invalid')
        fixture=case(1,'1280',1); m=fixture[0]
        self.key=b'synthetic-test-key'; self.seed=bytes(range(32))
        prior=bind(m,key_id='test',seed=self.seed,kind='nonvehicle',stable_issue_id='prior')
        target=bind(m,key_id='test',seed=self.seed,kind='nonvehicle',stable_issue_id='target')
        claim=self.repo/'api-issues'/f"{prior['issueIdentity']}.aesgcm"; claim.parent.mkdir()
        claim.write_bytes(encrypt_record(dict(schemaVersion=3,noReplay=True,
            issue=dict(prior,keyId='test',stableIssueId='prior'),
            record=dict(schemaVersion=1,noReplay=True,manifest=m,state='creating')),self.key))
        (self.repo/'ledger.json').write_text(json.dumps(dict(version=1,reports={},photos={})))
        self.git('add','.'); self.git('commit','-qm','base'); self.base=self.git('rev-parse','HEAD')
        self.git('update-ref','refs/heads/main',self.base)
        self.ledger=self.base; self.path='batches/fixed-fixture/input.zip.enc'
        self.mode=''; self.patches=0; self.reads=0
        def v3(entries):
            h=json.loads(entries['manifest.json']);h.update(schemaVersion=3,
                issueApprovals=[dict(kind='nonvehicle',stableIssueId='target',admission=target)])
            entries['manifest.json']=json.dumps(h).encode()
        self.package=package([fixture],tamper=v3); self.addCleanup(shutil.rmtree,self.package.parent)

    def git(self,*args,data=None,raw=False):
        p=subprocess.run(['git','-C',str(self.repo),*args],input=data,capture_output=True,check=True)
        return p.stdout if raw else p.stdout.decode().strip()

    def heads(self):
        return self.git('rev-parse','refs/heads/main'),self.ledger

    def revision(self,sha):
        return ArchiveRevision(sha,tuple(self.git('show','-s','--format=%P',sha).split()),
                               Snapshot(self.repo,sha).entries), self.git('rev-parse',sha+'^{tree}')

    def read_encrypted(self,ref,path,digest):
        self.reads+=1
        assert self.patches == self.reads-1
        data=self.git('show',f'{ref}:{path}',raw=True)
        self.assertEqual(hashlib.sha256(data).hexdigest(),digest)
        if self.mode=='move-ledger' and self.reads==1:self.ledger=ref
        if self.mode=='bad-post-readback' and self.reads==2:return b'wrong'
        return data

    def write(self,endpoint,body,status,method):
        if endpoint=='git/blobs':return dict(sha=self.git('hash-object','-w','--stdin',data=base64.b64decode(body['content'])))
        if endpoint=='git/trees':
            self.git('read-tree',body['base_tree'])
            self.assertEqual(len(body['tree']),1); item=body['tree'][0]
            self.git('update-index','--add','--cacheinfo',f"{item['mode']},{item['sha']},{item['path']}")
            if self.mode=='extra-tree-file':self.git('update-index','--add','--cacheinfo',f"100644,{item['sha']},extra")
            return dict(sha=self.git('write-tree'))
        if endpoint=='git/commits':
            self.assertEqual(body['parents'],[self.base])
            return dict(sha=self.git('commit-tree',body['tree'],'-p',self.base,'-m','transport'))
        self.assertEqual((endpoint,status,method,body['force']),('git/refs/heads/main',200,'PATCH',False))
        self.assertEqual(self.reads,1)
        self.git('update-ref','refs/heads/main',body['sha'],self.base);self.patches+=1
        return dict(object=dict(sha=body['sha']))

    def stage(self):
        return stage_owner_upload(self.package,archive_snapshot=Snapshot(self.repo,self.base),
            ledger_snapshot=Snapshot(self.repo,self.base),path=self.path,key_id='test',seed=self.seed,
            password=self.key,archive_root=self.revision(self.base)[1],read_heads=self.heads,
            read_revision=self.revision,read_encrypted=self.read_encrypted,write_git=self.write,
            fence=lambda:None)

    def test_verified_upload_returns_dispatch_inputs_only_after_both_reads(self):
        p=self.stage()
        self.assertEqual((p.private_ref,p.ledger_ref),self.heads())
        self.assertEqual((1,2),(self.patches,self.reads))
        self.assertEqual(self.path,p.private_path)

    def test_extra_tree_change_is_refused_before_ref_advance(self):
        self.mode='extra-tree-file'
        with self.assertRaises(ValueError):self.stage()
        self.assertEqual(0,self.patches)

    def test_stale_ledger_refuses_before_archive_advance(self):
        self.mode='move-ledger'
        with self.assertRaises(ValueError):self.stage()
        self.assertEqual(0,self.patches)

    def test_unverifiable_post_upload_refuses_all_dispatch_pins(self):
        self.mode='bad-post-readback'
        with self.assertRaises(ValueError):self.stage()
        self.assertEqual((1,2),(self.patches,self.reads))
