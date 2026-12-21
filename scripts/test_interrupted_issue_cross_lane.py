"""Synthetic cross-lane envelopes; no production snapshots or calls."""
import json
import unittest

from interrupted_issue_cross_lane import inspect_lanes
from interrupted_issue_git_port import CompleteTree
from interrupted_issue_history import git_oid
from supervised_api_trial import encrypt_record
from test_interrupted_issue_entrypoint import Fixture
from hashlib import sha256


class CrossLaneTests(unittest.TestCase):
    def args(self, f, extra=None):
        objects=dict(f.objects); leaves=[(f.claim_path,'100644',f.plan['priorRevision'])]
        for path,record in (extra or {}).items():
            cipher=encrypt_record(record,f.password); oid=git_oid(cipher)
            objects[path,oid]=cipher; leaves.append((path,'100644',oid))
        return dict(archive=CompleteTree('1'*40,'2'*40,tuple(sorted(leaves))),
                    ledger=CompleteTree('3'*40,'4'*40,(('ledger.json','100644','5'*40),)),
                    issue=f.issue,claim_revision=f.plan['priorRevision'],own_continuation_oid=None,
                    read_blob=lambda path,oid:objects[path,oid],key_id=f.key_id,seed=f.seed,password=f.password)

    def successor(self,issue,predecessor):
        intent=dict(issue=issue,predecessor_blob=predecessor,manifest_sha256='a'*64,private_package_sha256='b'*64,
                    original_sha256='c'*64,outgoing_sha256='d'*64,protected_head='e'*40,
                    owner_assertion_sha256='0'*64,repeat_approval_sha256='1'*64,run_id='123',expires_at=500)
        h=sha256(json.dumps(intent,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        return dict(schemaVersion=1,basis='owner_declared_not_submitted',noReplay=True,state='started',intent=intent,
                    intentSha256=h,operatorFenceSha256='9'*64,priorArchiveOid='7'*40,ledgerOid='8'*40)

    def test_exact_1087_predecessor_or_logical_issue_always_conflicts(self):
        f=Fixture()
        self.assertEqual(64,len(inspect_lanes(**self.args(f))))
        for issue,prev in ((f.issue,'9'*40),('6'*64,f.plan['priorRevision'])):
            with self.subTest(issue=issue), self.assertRaisesRegex(ValueError,'owner-successor conflicts'):
                inspect_lanes(**self.args(f,{f'api-issue-successors/{issue}.aesgcm':self.successor(issue,prev)}))

    def test_verified_unrelated_successor_can_be_indexed_but_unknown_fails(self):
        f=Fixture(); issue='6'*64; path=f'api-issue-successors/{issue}.aesgcm'
        v=self.successor(issue,'9'*40)
        self.assertNotEqual(inspect_lanes(**self.args(f)),inspect_lanes(**self.args(f,{path:v})))
        with self.assertRaisesRegex(ValueError,'unknown successor schema'):
            inspect_lanes(**self.args(f,{path:dict(v,extra=True)}))
        with self.assertRaisesRegex(ValueError,'unrecognized recovery-lane namespace'):
            inspect_lanes(**self.args(f,{'api-issue-recovery-v42/other.aesgcm':v}))

    def test_complete_successor_must_bind_the_pinned_receipt_ciphertext(self):
        f=Fixture(); issue='6'*64
        path=f'api-issue-successors/{issue}.aesgcm'
        receipt_path=f'api-issues/{issue}.aesgcm'
        v=dict(self.successor(issue,'9'*40),state='complete',startedRecordOid='a'*40,
               receiptCanonicalPath=receipt_path,receiptCiphertextSha256='b'*64)
        with self.assertRaisesRegex(ValueError,'receipt missing from pinned archive'):
            inspect_lanes(**self.args(f,{path:v}))
        with self.assertRaisesRegex(ValueError,'receipt ciphertext digest mismatch'):
            inspect_lanes(**self.args(f,{path:v,receipt_path:{'synthetic':True}}))

    def test_1061_style_current_claim_rewrite_and_revision_drift_refused(self):
        f=Fixture(); existing=f.read()['claim']; existing['record']['recovery']={'synthetic':True}
        ciphertext=encrypt_record(existing,f.password); oid=git_oid(ciphertext)
        args=self.args(f,{f.claim_path:existing})
        # Build the current single canonical slot exactly, not two aliases.
        args['archive']=CompleteTree('1'*40,'2'*40,((f.claim_path,'100644',oid),))
        args['read_blob']=lambda path,rev:ciphertext
        with self.assertRaisesRegex(ValueError,'history not pinned'): inspect_lanes(**args)
        args['claim_revision']=oid
        with self.assertRaisesRegex(ValueError,'rewritten by an incompatible recovery'): inspect_lanes(**args)
