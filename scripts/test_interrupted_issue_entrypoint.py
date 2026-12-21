"""Offline integration tests: real authenticated envelopes, no live write/read ports."""
from copy import deepcopy
import unittest

from bound_issue_input import bind
from interrupted_issue_continuation import digest, establish_plan
from interrupted_issue_entrypoint import run_qualified
from interrupted_issue_history import git_oid, inspect, path_for
from issue_key_derivation import identity_key
from supervised_api_trial import encrypt_record
from test_interrupted_issue_continuation import AttachOnly, CASE, Effects, P1, P2, PROOF, claim


class Fixture:
    def __init__(self, action='complete_reserved', photos=('pending','pending'), present=None):
        self.password=b'offline-fixture-only'; self.seed=identity_key(self.password); self.key_id='offline'
        rec=claim('attaching' if action=='attach_only' else 'reserved',photos)
        binding=bind(rec['record']['manifest'],key_id=self.key_id,seed=self.seed,kind='nonvehicle',stable_issue_id='offline')
        rec['issue']=dict(binding,keyId=self.key_id,stableIssueId='offline')
        self.issue=binding['issueIdentity']; self.claim_path=f'api-issues/{self.issue}.aesgcm'
        cipher=encrypt_record(rec,self.password); rev=git_oid(cipher)
        self.trees=[{self.claim_path:rev},{'ledger.json':'f'*40}]; self.pinned=deepcopy(self.trees)
        self.objects={(self.claim_path,rev):cipher}; self.writes=[]; self.photos=list(present or [])
        self.plan=establish_plan(self.issue,rev,rec,action=action,proved=PROOF,
                                  case_inventory=self.inventory(CASE) if action=='attach_only' else None)
        self.permit=dict(issue=self.issue,claimRevision=rev,planSha256=digest(self.plan),
                         plannedTreesSha256=digest(self.pinned),writerFenceSha256='a'*64,notAfter=120)
        self.api=Effects(); self.bad_ack=False; self.times=50; self.phases=[]; self.conflict=False

    def read_blob(self,path,oid): return self.objects[path,oid]

    def put(self,path,prior,cipher):
        assert path==path_for(self.issue) and prior==self.trees[0].get(path)
        oid=git_oid(cipher); self.trees[0][path]=oid; self.objects[path,oid]=cipher
        self.writes.append((path,prior,oid)); return 'bad' if self.bad_ack else oid

    def inventory(self,case):
        return dict(case=deepcopy(case),attached=list(self.photos+self.api.calls) if hasattr(self,'api') else list(self.photos),proof='c'*64)

    def run(self, **updates):
        args=dict(enabled=True,permit=self.permit,plan=self.plan,pinned_trees=self.pinned,key_id=self.key_id,seed=self.seed,
                  password=self.password,clock=lambda:self.times,current_trees=lambda:self.trees,read_blob=self.read_blob,
                  put_cas=self.put,verify_owner=lambda *a:True,verify_prior_run=lambda *a:True,
                  verify_other_lanes=lambda *a:not self.conflict,verify_exclusive_writer=lambda *a:True,
                  read_inventory=self.inventory,qualify_inventory=self.qualified,api=self.api)
        args.update(updates); return run_qualified(**args)

    def qualified(self, actual, plan, phase):
        self.phases.append(phase)
        return True

    def read(self):
        return inspect(self.issue,self.trees[0],self.read_blob,key_id=self.key_id,seed=self.seed,password=self.password)


class EntrypointTest(unittest.TestCase):
    def test_complete_reserved_preserves_original_and_authenticates_readback(self):
        f=Fixture(); self.assertIsNone(f.read()['continuation'])
        result=f.run(); saved=f.read()
        self.assertEqual(['create',P1,P2],f.api.calls)
        self.assertEqual(result,saved['continuation']); self.assertEqual('complete',result['state'])
        self.assertEqual(f.pinned[0][f.claim_path],saved['claimRevision'])
        self.assertEqual('reserved',saved['claim']['record']['state'])
        self.assertEqual(None,f.writes[0][1]); self.assertTrue(all(x[0]==path_for(f.issue) for x in f.writes))
        self.assertEqual(f.writes[-1][2],saved['continuationRevision'])
        with self.assertRaisesRegex(ValueError,'source trees changed'): f.run()
        self.assertEqual(['create',P1,P2],f.api.calls)

    def test_attach_only_proves_previously_uncertain_absent_in_live_inventory(self):
        f=Fixture(action='attach_only',photos=('attaching','pending'))
        out=f.run(api=AttachOnly(f.api))
        self.assertEqual([P1,P2],f.api.calls); self.assertEqual([P1],out['plan']['priorUncertainProvedAbsent'])
        self.assertEqual(['before_reservation','before_attachment_proved_absent','before_attachment'],f.phases)
        self.assertEqual(CASE,f.read()['continuation']['case'])

    def test_old_uncertain_now_present_blocks_stale_plan_before_upload(self):
        f=Fixture(action='attach_only',photos=('attaching','pending'))
        calls=0
        def raced(case):
            nonlocal calls
            calls+=1
            return dict(case=case,attached=[] if calls==1 else [P1],proof='c'*64)
        with self.assertRaisesRegex(ValueError,'prerequisites unavailable'):
            f.run(api=AttachOnly(f.api),read_inventory=raced)
        self.assertEqual([],f.api.calls)
        self.assertEqual('attaching',f.read()['continuation']['state'])

    def test_closed_entrypoint_expiry_changed_source_and_missing_global_fence(self):
        f=Fixture();
        with self.assertRaisesRegex(ValueError,'not enabled'): f.run(enabled=False)
        with self.assertRaisesRegex(ValueError,'exclusive writer proof unavailable'):
            f.run(verify_exclusive_writer=lambda *a:False)
        f.times=120
        with self.assertRaisesRegex(ValueError,'expired'): f.run()
        f.times=50; f.trees[1]['external.json']='b'*40
        with self.assertRaisesRegex(ValueError,'source trees changed'): f.run()
        self.assertEqual([],f.api.calls); self.assertEqual([],f.writes)

    def test_lost_write_ack_holds_without_opening_case(self):
        f=Fixture(); f.bad_ack=True
        with self.assertRaisesRegex(ValueError,'acknowledgment uncertain'): f.run()
        self.assertEqual([],f.api.calls); self.assertEqual(1,len(f.writes))
        self.assertEqual('opened',f.read()['continuation']['state'])

    def test_ciphertext_wrong_revision_and_malformed_authenticated_row_refuse(self):
        f=Fixture(); f.run(); path=path_for(f.issue); oid=f.trees[0][path]
        f.objects[path,oid]=f.objects[path,oid][:-1]+b'Z'
        with self.assertRaisesRegex(ValueError,'pinned'): f.read()
        bad=encrypt_record({'schemaVersion':1,'state':'complete'},f.password); new=git_oid(bad)
        f.objects[path,new]=bad; f.trees[0][path]=new
        with self.assertRaisesRegex(ValueError,'envelope refused'): f.read()

    def test_legacy_lane_conflict_rejected_and_abort_fully_logged(self):
        f=Fixture(action='abort_reserved'); f.conflict=True
        with self.assertRaisesRegex(ValueError,'prerequisites unavailable'): f.run(api=None)
        self.assertEqual([],f.writes); f.conflict=False
        self.assertEqual('aborted',f.run(api=None)['state'])
        self.assertEqual('reserved',f.read()['claim']['record']['state'])
        self.assertEqual([],f.api.calls)

    def test_explicit_owner_verification_and_prior_run_proof_before_write(self):
        f=Fixture()
        with self.assertRaisesRegex(ValueError,'prerequisites unavailable'): f.run(verify_owner=lambda *a:False)
        with self.assertRaisesRegex(ValueError,'prerequisites unavailable'): f.run(verify_prior_run=lambda *a:False)
        self.assertEqual([],f.writes)
