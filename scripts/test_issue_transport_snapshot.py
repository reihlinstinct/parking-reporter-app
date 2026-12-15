"""Synthetic regression for approved evidence reuse across archive transport."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from audit_legacy_history import Snapshot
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

            def scan_archive(archive, ledger=parent, binding=current):
                return scan([archive,ledger], original,outgoing,binding['issueIdentity'],key,
                            key_id='synthetic',seed=seed,photo_oids={original:'a'*40,outgoing:'b'*40})

            first = scan_archive(parent)
            self.assertTrue(first['reused'])
            ack = warning(original,current['issueIdentity'],current['manifestSha256'],first['snapshot'])

            def decision(state):
                return admit(kind='nonvehicle',original_sha=original,identity=current['issueIdentity'],
                             manifest_sha=current['manifestSha256'],evidence_snapshot=state['snapshot'],
                             evidence_reused=state['reused'],same_issue_held=state['sameIssueHeld'],acknowledgment=ack)

            upload = root/'batches'/'fixture'/'input.zip.enc'
            upload.parent.mkdir(parents=True)
            upload.write_bytes(b'synthetic ciphertext, not a real package')
            child = commit()
            self.assertNotEqual(parent.commit, child.commit)
            self.assertTrue(decision(scan_archive(child))['mayReserve'])
            self.assertTrue(scan_archive(child, binding=prior)['sameIssueHeld'])
            self.assertFalse(decision(scan_archive(child, ledger=child))['mayReserve'])
            misleading = upload.parent/'report.json'
            misleading.write_text('{}')
            self.assertFalse(decision(scan_archive(commit()))['mayReserve'])
            misleading.unlink()
            upload.unlink()
            upload.symlink_to('../other/input.zip.enc')
            self.assertFalse(decision(scan_archive(commit()))['mayReserve'])
            upload.unlink()
            upload.write_bytes(b'synthetic ciphertext, not a real package')
            record['state'] = 'complete'
            claim.write_bytes(encrypt_record(envelope,key))
            self.assertFalse(decision(scan_archive(commit()))['mayReserve'])
