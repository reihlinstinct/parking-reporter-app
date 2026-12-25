"""Offline test of the exact Stable parser against two synthetic photographs."""
import copy
import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from dataclasses import asdict, replace
from pathlib import Path

from approved_batch_history import decrypt_claim
from audit_legacy_history import Snapshot as StableSnapshot
from bound_issue_input import bind
from issue_history_snapshot import scan
from live_batch_input import no_duplicates
from supervised_api_trial import attachable_receipt, encrypt_record
from test_approved_report import fixture

from owner_declared_successor import ExactIntent, Held, OWNER_BASIS, Snapshot, blob_oid
from owner_declared_successor_reader_contract import ClaimBinding, inspect_link


class StableReadContractTest(unittest.TestCase):
    def setUp(self):
        self.password = b'synthetic-only-archive-key'
        self.keys = dict(key_id='synthetic', seed=bytes(range(32)))
        self.hazard = 'synthetic-unresolved-sidewalk'
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.git('init', '-q')
        self.put('ledger.json', b'{"version":1,"reports":{},"photos":{}}')
        self.ledger = self.commit()
        old, _, _ = fixture(count=1, category='1280')
        new = copy.deepcopy(old)
        raw, outgoing = b'\xff\xd8synthetic-new-original', b'\xff\xd8synthetic-new-outgoing'
        new['originals'][0]['sha256'] = hashlib.sha256(raw).hexdigest()
        new['report']['photos'][0]['sha256'] = hashlib.sha256(outgoing).hexdigest()
        new['report']['reportId'] = 'synthetic-new-case'
        self.old, self.new = old, new
        self.prior = self.journal(old, '42', 'creating')
        self.receipt = self.journal(new, '43', 'complete')
        self.prior_block = self.seal(self.prior)
        self.new_block = self.seal(self.receipt)
        old_id = self.prior['issue']['issueIdentity']
        self.intent = ExactIntent(old_id, blob_oid(self.prior_block), self.receipt['issue']['manifestSha256'],
                                  'd'*64, new['originals'][0]['sha256'], new['report']['photos'][0]['sha256'],
                                  'a'*40, '1'*64, '2'*64, '43', 50)
        self.fence = '4'*64
        self.before = {'schemaVersion': 1, 'basis': OWNER_BASIS, 'noReplay': True, 'state': 'started',
                       'intent': asdict(self.intent), 'intentSha256': self.intent.digest(),
                       'operatorFenceSha256': self.fence, 'priorArchiveOid': self.ledger,
                       'ledgerOid': self.ledger}
        self.prior_path = f'api-issues/{old_id}.aesgcm'
        self.start_path = f'api-issue-successors/{old_id}.aesgcm'
        self.started_block = self.seal(self.before)
        self.put(self.prior_path, self.prior_block)
        self.put(self.start_path, self.started_block)
        self.archive = self.commit()

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.root), *args], text=True).strip()

    def put(self, path, data):
        p=self.root/path; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data)

    def commit(self):
        self.git('add', '.')
        self.git('-c', 'user.name=Synthetic', '-c', 'user.email=synthetic@example.invalid',
                 'commit', '--allow-empty', '-qm', 'synthetic')
        return self.git('rev-parse','HEAD')

    def seal(self, record):
        return encrypt_record(record, self.password)

    def open(self, ciphertext):
        return json.loads(decrypt_claim(ciphertext, self.password), object_pairs_hook=no_duplicates)

    def journal(self, manifest, run, state):
        binding = bind(manifest, kind='nonvehicle', stable_issue_id=self.hazard, **self.keys)
        return {'schemaVersion': 3, 'noReplay': True,
                'issue': dict(binding, keyId=self.keys['key_id'], stableIssueId=self.hazard),
                'record': {'schemaVersion': 1, 'noReplay': True, 'state': state,
                           'manifest': manifest, 'runId': run,
                           **({'municipalCreateAccepted': True, 'photosAttached': True,
                               'case': {'CaseIdInCRM':'synthetic-CRM'},
                               'photos': [{'sha256': manifest['report']['photos'][0]['sha256'],
                                           'state':'attached'}]} if state=='complete' else {})}}

    def read_binding(self, ciphertext):
        journal = self.open(ciphertext); issue = journal['issue']; record = journal['record']; m = record['manifest']
        expected = bind(m, kind='nonvehicle', stable_issue_id=issue['stableIssueId'], **self.keys)
        if not all(issue.get(k)==v for k,v in expected.items()) or issue['keyId'] != self.keys['key_id']:
            raise ValueError('synthetic binding mismatch')
        attached = (record['state'] == 'complete' and record.get('photosAttached') is True and
                    record.get('municipalCreateAccepted') is True and attachable_receipt(record.get('case')) and
                    record.get('photos') == [{'sha256': m['report']['photos'][0]['sha256'], 'state':'attached'}])
        return ClaimBinding(expected['issueIdentity'], issue['stableIssueId'], expected['manifestSha256'],
                            m['originals'][0]['sha256'], m['report']['photos'][0]['sha256'], record['runId'], attached)

    def snapshot(self):
        a,l = StableSnapshot(self.root,self.archive), StableSnapshot(self.root,self.ledger)
        return Snapshot(a.commit,l.commit,tuple(sorted((p,v[2]) for p,v in a.entries.items())),
                        tuple(sorted((p,v[2]) for p,v in l.entries.items())))

    def link(self, **kwargs):
        args=dict(snapshot=self.snapshot(), predecessor_ciphertext=self.prior_block,
                  started_ciphertext=self.started_block, receipt_ciphertext=self.new_block,
                  fence_digest=self.fence, read_started=self.open, read_predecessor=self.read_binding,
                  verify_successor_receipt=self.read_binding)
        return inspect_link(self.intent, **(args|kwargs))

    def scan_photo(self, ref, manifest):
        a,l=StableSnapshot(self.root,ref),StableSnapshot(self.root,self.ledger)
        original, outgoing = manifest['originals'][0]['sha256'],manifest['report']['photos'][0]['sha256']
        new_id=bind(manifest,kind='nonvehicle',stable_issue_id=self.hazard,**self.keys)['issueIdentity']
        return scan([a,l],original,outgoing,new_id,self.password,photo_oids={original:'2'*40,outgoing:'3'*40},
                    allow_unclaimed=True,stable_issue_id=self.hazard,current_kind='nonvehicle',**self.keys)

    def test_exact_stable_categories_before_and_after_distinct_receipt_slot(self):
        self.assertTrue(self.scan_photo(self.archive,self.old)['sameIssueHeld'])
        new_before=self.scan_photo(self.archive,self.new)
        self.assertFalse(new_before['reused']); self.assertTrue(new_before['sameIssueHeld'])
        p=self.link(); self.assertNotEqual(p['candidate_receipt_slot'], self.prior_path)
        self.put(p['candidate_receipt_slot'],self.new_block); after=self.commit()
        self.assertEqual((self.root/self.prior_path).read_bytes(),self.prior_block)
        self.assertEqual(self.open((self.root/p['candidate_receipt_slot']).read_bytes())['record']['state'],'complete')
        for m in (self.old,self.new):
            outcome=self.scan_photo(after,m); self.assertTrue(outcome['reused']); self.assertTrue(outcome['sameIssueHeld'])
        # The read contract refuses an already occupied receipt slot; no automatic repeat.
        self.archive=after
        with self.assertRaisesRegex(Held,'already occupied'):self.link()

    def test_new_receipt_at_old_slot_is_rejected_by_exact_stable(self):
        self.put(self.prior_path,self.new_block)
        with self.assertRaisesRegex(ValueError,'issue journal identity mismatch'):
            self.scan_photo(self.commit(),self.new)

    def test_exact_started_slot_must_authenticate_state_and_all_bindings(self):
        corrupt=self.started_block[:-1]+bytes([self.started_block[-1]^1]); self.put(self.start_path,corrupt); self.archive=self.commit()
        with self.assertRaisesRegex(Held,'authenticated storage observation unavailable'):
            self.link(started_ciphertext=corrupt)
        for fields in ({'state':'reserved'}, {'intentSha256':'0'*64}, {'operatorFenceSha256':'2'*64}, {'ledgerOid':'8'*40}):
            changed=self.seal(self.before|fields); self.put(self.start_path,changed); self.archive=self.commit()
            with self.subTest(fields=fields),self.assertRaisesRegex(Held,'not an authenticated started state'):
                self.link(started_ciphertext=changed)

    def test_receipt_must_match_same_hazard_run_and_complete_attachment(self):
        valid=self.read_binding(self.new_block)
        for wrong in (replace(valid,hazard_id='unrelated'),replace(valid,run_id='42'),
                      replace(valid,original='2'*64),replace(valid,complete_receipt=False)):
            with self.subTest(wrong=wrong),self.assertRaises(Held):
                self.link(verify_successor_receipt=lambda _:wrong)


if __name__ == '__main__':
    unittest.main()
