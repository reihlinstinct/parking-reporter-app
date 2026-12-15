"""Synthetic regression for approved evidence reuse across archive transport."""
import json
import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest

from audit_legacy_history import Snapshot
from approved_batch_worker import verified_ack_source
from issue_ack_builder import acknowledged_approvals
from bound_issue_input import bind
from issue_history_snapshot import scan
from report_issue_identity import admit, warning
from supervised_api_trial import encrypt_record
from test_approved_report import fixture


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

            case = fixture(count=1, category='1280')[0]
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
            oids={original:'a'*40,outgoing:'b'*40}
            built=acknowledged_approvals([case],[approval],archive_snapshot=parent,ledger_snapshot=parent,photo_oids=oids,
                    key_id='synthetic',seed=seed,password=key,transport_path=path)
            ack=built[0]['admission']['acknowledgment']
            upload=root/path
            upload.parent.mkdir(parents=True)
            upload.write_bytes(b'synthetic ciphertext, not a real package')
            child=commit()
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
