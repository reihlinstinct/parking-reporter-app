"""Synthetic port tests, no account access, remote requests, or service credentials."""
import subprocess
from pathlib import Path
import tempfile
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from approved_report import canonical
from interrupted_issue_continuation import digest
from interrupted_issue_effect_port import guarded_api
from interrupted_issue_git_port import AtomicArchivePort, conditional_commit, walk_tree
from interrupted_issue_history import git_oid, path_for
from interrupted_issue_port_proofs import DOMAIN, ROLES, Scope, Verifier, qualify_inventory, qualify_owner, qualify_prior_run
from test_interrupted_issue_continuation import AttachOnly, CASE, P1, P2
from test_interrupted_issue_entrypoint import Fixture


class ProofTests(unittest.TestCase):
    def setUp(self):
        self.keys={r:Ed25519PrivateKey.from_private_bytes(bytes([i])*32) for i,r in enumerate(sorted(ROLES),1)}
        self.roots={r:k.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw) for r,k in self.keys.items()}
        self.now=50; self.revoked=False
        self.v=Verifier(self.roots,clock=lambda:self.now,revoked=lambda *args:self.revoked)
        self.scope=Scope('a'*64,'b'*40,'c'*64,'d'*40,'e'*40,9)

    def sign(self,role,payload,*,key=None,start=45,end=65):
        msg=dict(schema=1,role=role,issuedAt=start,expiresAt=end,payload=payload)
        return dict(msg,signature=self.keys[key or role].sign((DOMAIN+canonical(msg)).encode()).hex())

    def test_exact_owner_scope_and_signature_issuer(self):
        permit=dict(issue=self.scope.issue,claimRevision=self.scope.claim_revision,planSha256=self.scope.plan_sha,notAfter=65)
        body=dict(scope=self.scope.values(),permitSha256=digest(permit),action='attach_only')
        self.assertEqual(body,qualify_owner(self.v,self.sign('owner',body),self.scope,permit,'attach_only'))
        with self.assertRaisesRegex(ValueError,'signature invalid'):
            qualify_owner(self.v,self.sign('owner',body,key='writer'),self.scope,permit,'attach_only')
        with self.assertRaisesRegex(ValueError,'scope or role refused'):
            qualify_owner(self.v,self.sign('owner',body),self.scope,dict(permit,notAfter=66),'attach_only')
        self.revoked=None
        with self.assertRaisesRegex(ValueError,'revocation state unavailable'):
            qualify_owner(self.v,self.sign('owner',body),self.scope,permit,'attach_only')

    def test_stale_observation_old_signature_wrong_case_and_duplicate_hashes(self):
        inv=dict(case=CASE,attached=[P1],proof='f'*64)
        signed=dict(scope=self.scope.values(),case=CASE, authority='fixture-vetted-interface',
                    inventorySha256=digest(inv),observedAt=44,complete=True)
        e=self.sign('inventory',signed)
        kwargs=dict(inventory=inv,verified_case=CASE,independently_known_source='fixture-vetted-interface',source_observed_at=44)
        self.assertEqual(signed,qualify_inventory(self.v,e,self.scope,**kwargs))
        with self.assertRaisesRegex(ValueError,'scope or role refused'):
            qualify_inventory(self.v,e,self.scope,**dict(kwargs,independently_known_source='another'))
        with self.assertRaisesRegex(ValueError,'complete fresh case inventory required'):
            qualify_inventory(self.v,e,self.scope,**dict(kwargs,inventory=dict(inv,attached=[P1,P1])))
        self.now=67
        with self.assertRaisesRegex(ValueError,'attestation expired'):
            qualify_inventory(self.v,e,self.scope,**kwargs)
        self.now=90
        with self.assertRaisesRegex(ValueError,'fresh case inventory required'):
            qualify_inventory(self.v,e,self.scope,**kwargs)

    def test_prior_run_signature_binds_exact_source_log_and_action(self):
        plan=dict(action='complete_reserved',priorRunId='fixture-original',approvedProof='3'*64)
        scope=Scope(self.scope.issue,self.scope.claim_revision,digest(plan),self.scope.archive_head,self.scope.ledger_head,9)
        args=dict(plan=plan,pinned_effect_log='1'*64,pinned_source='2'*40)
        payload=dict(scope=scope.values(),priorRunId=plan['priorRunId'],proofSha256=plan['approvedProof'],
                     sourceCommit=args['pinned_source'],effectLogSha256=args['pinned_effect_log'],
                     outcome='terminated-before-create',noLaterEffect=True)
        e=self.sign('prior-run',payload)
        self.assertEqual(payload,qualify_prior_run(self.v,e,scope,**args))
        with self.assertRaisesRegex(ValueError,'scope or role refused'):
            qualify_prior_run(self.v,e,scope,**dict(args,pinned_effect_log='4'*64))

    def test_attach_only_requires_a_prior_run_proof_for_the_exact_accepted_case(self):
        f=Fixture(action='attach_only',photos=('attaching','pending'))
        p=f.plan
        scope=Scope(p['issue'],p['priorRevision'],digest(p),self.scope.archive_head,self.scope.ledger_head,9)
        args=dict(pinned_effect_log='1'*64,pinned_source='2'*40)
        base=dict(scope=scope.values(),priorRunId=p['priorRunId'],proofSha256=p['approvedProof'],
                  sourceCommit=args['pinned_source'],effectLogSha256=args['pinned_effect_log'],noLaterEffect=True)
        proof=dict(base,outcome='terminated-after-case-acceptance',caseSha256=digest(p['municipalCase']),
                   oldWorkersStopped=True)
        wrong=[dict(base,outcome='terminated-before-create'),dict(proof,caseSha256='3'*64),
               dict(proof,noLaterEffect=False),dict(proof,oldWorkersStopped=False)]
        phases=[]
        def wired(payload):
            envelope=self.sign('prior-run',payload)
            def check(_claim,plan,phase):
                phases.append(phase)
                return qualify_prior_run(self.v,envelope,scope,plan=plan,**args)==payload
            return check
        for payload in wrong:
            with self.subTest(payload=payload), self.assertRaisesRegex(ValueError,'scope or role refused'):
                f.run(api=AttachOnly(f.api),verify_prior_run=wired(payload))
            self.assertEqual([],f.writes)
            self.assertEqual([],f.api.calls)
        out=f.run(api=AttachOnly(f.api),verify_prior_run=wired(proof))
        self.assertEqual(['before_reservation']*5,phases)
        self.assertEqual(['before_reservation','before_attachment_proved_absent','before_attachment'],f.phases)
        self.assertEqual([P1,P2],f.api.calls)
        self.assertEqual('complete',out['state'])
        self.assertEqual(CASE,out['case'])

    def test_gateway_receives_current_epoch_and_rejects_stale_between_check_and_effect(self):
        plan=dict(action='attach_only',municipalCase=CASE,missing=[P1],priorUncertainProvedAbsent=[P1])
        report=dict(photos=[dict(sha256=P1),dict(sha256=P2)]); s=Scope(self.scope.issue,self.scope.claim_revision,
                      digest(plan),self.scope.archive_head,self.scope.ledger_head,9)
        def lease(scope):
            return self.sign('writer',dict(scope=scope.values(),leaseSha256='f'*64,worker='fixture-worker',
                             gateway='fixture-gateway',exclusive=True,oldWorkersStopped=True))
        calls=[]
        class Gateway:
            epoch=10
            def perform(self,req):
                if req['scope']['writerEpoch']!=self.epoch: raise ValueError('gateway fenced stale epoch')
                calls.append(req); return dict(writerEpoch=self.epoch,payloadSha256=req['payloadSha256'],result=True)
        g=Gateway(); port=guarded_api(action='attach_only',expected_report=report,expected_plan=plan,
             scope_now=lambda:s,lease_now=lease,lease_digest='f'*64,worker='fixture-worker',
             gateway_id='fixture-gateway',verifier=self.v,gateway=g)
        self.assertFalse(hasattr(port,'create'))
        with self.assertRaisesRegex(ValueError,'gateway fenced stale epoch'): port.attach(CASE,report,report['photos'][0])
        self.assertEqual([],calls)
        g.epoch=9
        with self.assertRaisesRegex(ValueError,'already started'): port.attach(CASE,report,report['photos'][0])
        port=guarded_api(action='attach_only',expected_report=report,expected_plan=plan,
             scope_now=lambda:s,lease_now=lease,lease_digest='f'*64,worker='fixture-worker',
             gateway_id='fixture-gateway',verifier=self.v,gateway=g)
        self.assertTrue(port.attach(CASE,report,report['photos'][0]))
        self.assertTrue(calls[0]['payload']['provedPreviouslyAbsent'])
        self.assertEqual('require-fresh-exact-case-inventory',calls[0]['payload']['inventoryPolicy'])
        self.assertEqual([],calls[0]['payload']['expectedAttached'])
        with self.assertRaisesRegex(ValueError,'outside pinned plan'): port.attach(CASE,report,report['photos'][1])


class RealGitFixture:
    def __init__(self,root):
        self.root=Path(root); self.issue='e'*64; self.path=path_for(self.issue); self.epoch=8
        self.git('init','-q'); self.git('config','user.name','Fixture'); self.git('config','user.email','fixture@example.invalid')
        self.git('config','commit.gpgsign','false')
        (self.root/'ledger.json').write_text('{}'); self.git('add','ledger.json'); self.git('commit','-qm','Fixture')
        self.ledger=self.head(); d=self.root/'reports';d.mkdir()
        (d/'example.json').write_text('{}'); (self.root/'reports-order').write_text('fixture'); self.git('add','.'); self.git('commit','-qm','Archive')
        self.expected=self.read_pair(); self.bad_reply=False; self.calls=[]

    def git(self,*args): return subprocess.check_output(['git','-C',str(self.root),*args],stderr=subprocess.PIPE)
    def head(self): return self.git('rev-parse','HEAD').decode().strip()
    def read_commit(self,oid): return self.git('cat-file','commit',oid)
    def read_tree(self,oid):
        rows=[]
        for e in self.git('ls-tree','-z',oid).split(b'\0'):
            if not e: continue
            m,n=e.split(b'\t'); mode,_,blob=m.decode().split(' '); rows.append(dict(name=n.decode(),mode=mode,oid=blob))
        return dict(sha=oid,truncated=False,entries=list(reversed(rows)))
    def read_pair(self): return tuple(walk_tree(h,self.read_commit,self.read_tree) for h in (self.head(),self.ledger))
    def transaction(self,*,old_head,old_blob,path,ciphertext,epoch):
        assert path==self.path and epoch==self.epoch
        if self.head()!=old_head or self.read_pair()[0].digests().get(path)!=old_blob:raise ValueError('fixture head CAS rejected')
        f=self.root/path; f.parent.mkdir(exist_ok=True);f.write_bytes(ciphertext);self.git('add',path);self.git('commit','-qm','CAS fixture')
        self.calls.append(path); return dict(head=self.head(),blob='x' if self.bad_reply else git_oid(ciphertext))
    def port(self):
        return AtomicArchivePort(issue=self.issue,expected_pair=self.expected,epoch=self.epoch,read_pair=self.read_pair,
           read_commit=self.read_commit,read_pinned_blob=lambda p,o:self.git('cat-file','blob',o),
           check_writer=lambda e,h:e==self.epoch,transaction=self.transaction,verify_provider_commit=lambda h:True)


class GitPortTests(unittest.TestCase):
    def test_provider_payload_binds_expected_head_and_one_encrypted_slot(self):
        from supervised_api_trial import encrypt_record
        issue='d'*64; ciphertext=encrypt_record({'synthetic':True},b'offline-fixture-only')
        p=conditional_commit(repository='fixture/archive',branch='main',old_head='a'*40,
                             issue=issue,ciphertext=ciphertext)
        variables=p['variables']['input']; self.assertEqual('a'*40,variables['expectedHeadOid'])
        self.assertEqual([path_for(issue)],[x['path'] for x in variables['fileChanges']['additions']])
        self.assertNotIn('deletions',variables['fileChanges'])
        with self.assertRaisesRegex(ValueError,'encrypted continuation required'):
            conditional_commit(repository='fixture/archive',branch='main',old_head='a'*40,issue=issue,ciphertext=b'plain')

    def test_git_tree_exact_structure_and_filtered_tree_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            f=RealGitFixture(root); self.assertIn('reports/example.json',f.expected[0].digests())
            def filtered(oid):
                data=f.read_tree(oid); data['entries']=data['entries'][1:]; return data
            with self.assertRaisesRegex(ValueError,'tree listing incomplete'): walk_tree(f.head(),f.read_commit,filtered)
            def wrong_commit(oid): return f.read_commit(oid)+b'corrupted'
            with self.assertRaisesRegex(ValueError,'pinned commit'): walk_tree(f.head(),wrong_commit,f.read_tree)

    def test_archive_real_git_cas_updates_only_expected_path_and_exact_old_head(self):
        with tempfile.TemporaryDirectory() as root:
            f=RealGitFixture(root); p=f.port(); first=b'fixture one'; second=b'fixture two'
            self.assertEqual(git_oid(first),p.put_cas(f.path,None,first))
            with self.assertRaisesRegex(ValueError,'wrong slot or previous object'): p.put_cas(f.path,None,second)
            self.assertEqual(git_oid(second),p.put_cas(f.path,git_oid(first),second))
            self.assertEqual(git_oid(second),p.current_trees()[0][f.path]); self.assertEqual([f.path,f.path],f.calls)
            self.assertEqual(f.expected[1],f.read_pair()[1])

    def test_lost_provider_ack_poisoned_after_persistence(self):
        with tempfile.TemporaryDirectory() as root:
            f=RealGitFixture(root); p=f.port(); f.bad_reply=True
            with self.assertRaisesRegex(ValueError,'provider response uncertain'): p.put_cas(f.path,None,b'fixture')
            self.assertEqual(git_oid(b'fixture'),f.read_pair()[0].digests()[f.path])
            with self.assertRaisesRegex(ValueError,'acknowledgment uncertain'): p.put_cas(f.path,None,b'another')
            self.assertEqual([f.path],f.calls)
