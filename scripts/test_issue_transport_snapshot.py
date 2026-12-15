"""Synthetic regression for approved evidence reuse across archive transport."""
import json
import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest

from audit_legacy_history import Snapshot
from approved_batch_worker import verified_ack_source
from issue_ack_transport_producer import prepare_upload
from issue_transport_lineage import ArchiveRevision, LedgerRevision
from issue_batch_package import validate
from bound_issue_input import bind
from issue_history_snapshot import scan
from report_issue_identity import admit, warning
from supervised_api_trial import encrypt_record
from test_approved_report_batch import case as fixture_case, package as fixture_package
import shutil


class IssueTransportSnapshotTests(unittest.TestCase):
    def test_upload_keeps_ack_but_real_history_change_invalidates_it(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            subprocess.run(['git', 'init', '-q', td], check=True)

            def commit():
                subprocess.run(['git', '-C', td, 'add', '.'], check=True)
                subprocess.run(['git', '-C', td, '-c', 'user.name=Test', '-c',
                                'user.email=test@example.invalid', 'commit', '-qm', 'fixture'], check=True)
                return Snapshot(root, subprocess.check_output(['git', '-C', td, 'rev-parse', 'HEAD'], text=True).strip())

            fixture = fixture_case(1, '1280', 1)
            case = fixture[0]
            original = case['originals'][0]['sha256']
            outgoing = case['report']['photos'][0]['sha256']
            seed, key = bytes(range(32)), b'synthetic-test-key'
            prior = bind(case, key_id='synthetic', seed=seed, kind='nonvehicle', stable_issue_id='prior')
            current = bind(case, key_id='synthetic', seed=seed, kind='nonvehicle', stable_issue_id='current')
            claims = root/'api-issues'; claims.mkdir()
            claim = claims/(prior['issueIdentity']+'.aesgcm')
            record = dict(schemaVersion=1, noReplay=True, manifest=case, state='creating')
            envelope = dict(schemaVersion=3, noReplay=True, record=record,
                            issue=dict(prior, keyId='synthetic', stableIssueId='prior'))
            claim.write_bytes(encrypt_record(envelope, key))
            (root/'ledger.json').write_text(json.dumps(dict(version=1, reports={}, photos={})))
            parent = commit()

            path='batches/fixture/input.zip.enc'
            approval = dict(kind='nonvehicle',stableIssueId='current',admission=current)
            def v3(entries):
                head=json.loads(entries['manifest.json'])
                head.update(schemaVersion=3,issueApprovals=[approval])
                entries['manifest.json']=json.dumps(head).encode()
            inner=fixture_package([fixture],tamper=v3)
            self.addCleanup(shutil.rmtree,inner.parent)
            args=dict(archive_snapshot=parent,ledger_snapshot=parent,transport_path=path,
                      key_id='synthetic',seed=seed,password=key)
            prepared=prepare_upload(inner,**args)
            upload=root/path
            upload.parent.mkdir(parents=True)
            upload.write_bytes(prepared.ciphertext)
            child=commit()
            self.assertEqual((parent.commit,parent.commit), prepared.verify_readback(
                archive_parent=ArchiveRevision(parent.commit,(),parent.entries),
                ledger_parent=LedgerRevision(parent.commit),
                child=ArchiveRevision(child.commit,(parent.commit,),child.entries),
                ledger_now=LedgerRevision(parent.commit),ciphertext=upload.read_bytes()))
            with self.assertRaises(ValueError):
                prepared.verify_readback(archive_parent=ArchiveRevision(parent.commit,(),parent.entries),
                    ledger_parent=LedgerRevision(parent.commit),child=ArchiveRevision(child.commit,(parent.commit,),child.entries),
                    ledger_now=LedgerRevision(parent.commit),ciphertext=b'changed')
            with self.assertRaises(ValueError):
                prepare_upload(inner,**dict(args,archive_snapshot=child))
            decrypted=Path(inner.parent)/'decoded.zip'
            proc=subprocess.run(['openssl','enc','-d','-aes-256-cbc','-pbkdf2','-md','sha256','-iter','200000',
                               '-in',str(upload),'-pass','stdin'],input=key+b'\n',capture_output=True,check=True)
            decrypted.write_bytes(proc.stdout)
            manifests,_,_,oids,built=validate(decrypted)
            self.assertEqual([case],manifests)
            ack=built[0]['admission']['acknowledgment']
            def row(name, value):
                mode, kind, oid, size = value
                return dict(path=name,mode=mode,type=kind,sha=oid,size=size)
            def read(endpoint, limit):
                if endpoint.startswith('git/commits/'):
                    sha=endpoint.split('/')[-1]
                    actual=subprocess.check_output(['git','-C',td,'show','-s','--format=%P',sha],text=True).split()
                    return json.dumps(dict(sha=sha,parents=[dict(sha=s) for s in actual])).encode()
                sha=endpoint.split('/')[-1].split('?')[0]
                snap=Snapshot(root,sha)
                return json.dumps(dict(truncated=False,tree=[row(n,v) for n,v in snap.entries.items()])).encode()
            def source(candidate, ledger=parent):
                env=dict(BATCH_PRIVATE_REF=candidate.commit,BATCH_PRIVATE_PATH=path,
                    BATCH_APPROVED_OUTER_SHA256=hashlib.sha256(upload.read_bytes()).hexdigest())
                return verified_ack_source(env,upload,archive=candidate,ledger=ledger,read=read)
            def decision(candidate, ledger=parent):
                snapshots, bound_path=source(candidate,ledger)
                state=scan(snapshots,original,outgoing,current['issueIdentity'],key,key_id='synthetic',
                    seed=seed,photo_oids=oids,transport_path=bound_path)
                return admit(kind='nonvehicle',original_sha=original,identity=current['issueIdentity'],
                    manifest_sha=current['manifestSha256'],evidence_snapshot=state['snapshot'],
                    evidence_reused=state['reused'],same_issue_held=state['sameIssueHeld'],acknowledgment=ack)
            self.assertTrue(decision(child)['mayReserve'])
            wrong_path = 'batches/another-fixture/input.zip.enc'
            wrong_state=scan((parent,parent),original,outgoing,current['issueIdentity'],key,key_id='synthetic',
                             seed=seed,photo_oids=oids,transport_path=wrong_path)
            self.assertFalse(admit(kind='nonvehicle',original_sha=original,identity=current['issueIdentity'],
                manifest_sha=current['manifestSha256'],evidence_snapshot=wrong_state['snapshot'],
                evidence_reused=True,same_issue_held=False,acknowledgment=ack)['mayReserve'])
            # The apparent ledger files stay unchanged, but the commit identity must not.
            self.assertFalse(decision(child,ledger=child)['mayReserve'])
            # An identical archive tree under a different ancestry cannot carry the ack.
            subprocess.run(['git','-C',td,'-c','user.name=Test','-c','user.email=test@example.invalid',
                            'commit','--allow-empty','-qm','rewrite fixture'],check=True)
            rewrite=Snapshot(root,subprocess.check_output(['git','-C',td,'rev-parse','HEAD'],text=True).strip())
            self.assertEqual(child.entries,rewrite.entries)
            with self.assertRaises(ValueError): decision(rewrite)
            misleading=upload.parent/'report.json'
            misleading.write_text('{}')
            with self.assertRaises(ValueError): decision(commit())
