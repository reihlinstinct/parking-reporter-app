"""Synthetic immutable Git history; no accounts, secrets or external calls."""
import hashlib
import hmac
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from approved_batch_history import reconcile
from audit_legacy_history import Snapshot
from approved_case_batch import prepare
from supervised_api_trial import encrypt_record
from test_approved_case_batch import cases


class HistoryTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.git('init','-q');self.git('config','user.name','Synthetic');self.git('config','user.email','test@example.invalid')
        self.write('reports/old/report.json',json.dumps({'text':'old synthetic text'}).encode())
        self.write('ledger.json',b'{"version":1,"photos":{},"reports":{}}')
        self.trials=prepare(cases());self.password=b'synthetic-test-password'
        self.oids={t[k]:'c'*40 for t in self.trials for k in ('originalSha256','outgoingSha256')}

    def tearDown(self):self.temp.cleanup()
    def git(self,*args):return subprocess.check_output(['git','-C',str(self.root),*args],stderr=subprocess.DEVNULL).decode().strip()
    def write(self,path,raw):
        p=self.root/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
    def scan(self):
        self.git('add','.');self.git('-c','commit.gpgsign=false','commit','-qm','synthetic')
        snap=Snapshot(self.root,self.git('rev-parse','HEAD'))
        return reconcile([snap,snap],self.trials,self.password,self.oids)

    def test_exact_original_bytes_hold_without_download_of_unrelated_history(self):
        original=b'original0'
        identity=hashlib.sha256(original).hexdigest()
        self.assertEqual(identity,self.trials[0]['originalSha256'])
        self.oids[identity]=hashlib.sha1(b'blob '+str(len(original)).encode()+b'\x00'+original).hexdigest()
        self.write('reports/old/renamed-original.jpg',original)
        with self.assertRaises(ValueError):self.scan()

    def test_missing_original_or_outgoing_git_identity_refused(self):
        self.oids.pop(next(iter(self.oids)))
        with self.assertRaises(ValueError):self.scan()

    def test_nonmatching_snapshot_is_read_only(self):
        result=self.scan();self.assertGreater(result['checkedObjects'],0)
        self.assertEqual(self.git('status','--porcelain'),'')

    def test_original_transformed_text_and_ledger_aliases_hold_regardless_of_status(self):
        for field,value in [('originalSha256',self.trials[0]['originalSha256']),
                            ('photo_sha256',self.trials[0]['outgoingSha256']),
                            ('anything',self.trials[0]['report']['text'])]:
            self.write('app-reservations/held.json',json.dumps({'status':'unknown',field:value}).encode())
            with self.assertRaises(ValueError):self.scan()

    @unittest.skipUnless(importlib.util.find_spec('cryptography'), 'crypto coverage runs in pinned Python smoke environment')
    def test_encrypted_claim_indexes_transformed_and_text_aliases(self):
        record=dict(originalHash='a'*64,outgoingHash=self.trials[0]['outgoingSha256'],state='creating')
        self.write('api-trials/'+'a'*64+'.aesgcm',encrypt_record(record,self.password))
        with self.assertRaises(ValueError):self.scan()

    def test_original_claim_filename_blocks_even_before_decrypt(self):
        self.write('api-trials/'+self.trials[0]['originalSha256']+'.aesgcm',b'corrupt')
        with self.assertRaises(ValueError):self.scan()

    def test_bad_json_unreadable_claim_and_unhandled_journal_fail_closed(self):
        for path,raw in [('reports/old/report.json',b'{'),
                         ('api-trials/'+'b'*64+'.aesgcm',b'bad'),
                         ('journal/live-batch.sqlite.aesgcm',b'bad')]:
            self.write(path,raw)
            with self.assertRaises(ValueError):self.scan()


    @unittest.skipUnless(importlib.util.find_spec('cryptography'), 'crypto coverage runs in pinned Python smoke environment')
    def test_released_claim_lifts_exactly_its_own_hold(self):
        identity=self.trials[0]['originalSha256']
        release=dict(schemaVersion=1,kind='claim-release',claimSha256=identity,runId='synthetic-run')
        self.write('api-trials/'+identity+'.aesgcm',b'opaque')
        self.write('api-trials/'+identity+'.release.aesgcm',encrypt_record(release,self.password))
        result=self.scan();self.assertGreater(result['checkedObjects'],0)

    def test_held_but_not_released_claim_still_refuses(self):
        identity=self.trials[0]['originalSha256']
        self.write('api-trials/'+identity+'.aesgcm',b'opaque')
        with self.assertRaises(ValueError):self.scan()

    @unittest.skipUnless(importlib.util.find_spec('cryptography'), 'crypto coverage runs in pinned Python smoke environment')
    def test_release_for_another_claim_leaves_this_hold(self):
        identity=self.trials[0]['originalSha256']
        other='d'*64
        release=dict(schemaVersion=1,kind='claim-release',claimSha256=other,runId='synthetic-run')
        self.write('api-trials/'+identity+'.aesgcm',b'opaque')
        self.write('api-trials/'+other+'.release.aesgcm',encrypt_record(release,self.password))
        with self.assertRaises(ValueError):self.scan()

    @unittest.skipUnless(importlib.util.find_spec('cryptography'), 'crypto coverage runs in pinned Python smoke environment')
    def test_malformed_or_mismatched_release_refuses(self):
        identity=self.trials[0]['originalSha256']
        good=dict(schemaVersion=1,kind='claim-release',claimSha256=identity,runId='synthetic-run')
        cases=[('api-trials/zz.release.aesgcm',b'opaque'),
               ('api-trials/'+identity+'.release.aesgcm',b'corrupt'),
               ('api-trials/'+identity+'.release.aesgcm',encrypt_record(dict(good,kind='claim-hold'),self.password)),
               ('api-trials/'+identity+'.release.aesgcm',encrypt_record(dict(good,claimSha256='e'*64),self.password)),
               ('api-trials/'+identity+'.release.aesgcm',encrypt_record(dict(good,extra=1),self.password)),
               ('api-trials/'+identity+'.release.aesgcm',encrypt_record(dict(good,runId=''),self.password))]
        for path,raw in cases:
            self.write(path,raw)
            with self.assertRaises(ValueError):self.scan()
            (self.root/path).unlink()

    def test_missing_ledger_never_means_empty(self):
        (self.root/'ledger.json').unlink()
        with self.assertRaises(ValueError):self.scan()


    def test_negative_bool_or_oversize_metadata_refuses_before_object_read(self):
        self.git('add', '.'); self.git('-c', 'commit.gpgsign=false', 'commit', '-qm', 'synthetic')
        commit = self.git('rev-parse', 'HEAD')
        for size in (-1, True, 1024 * 1024 + 1):
            snapshot = Snapshot(self.root, commit)
            path = 'reports/old/report.json'
            mode, kind, oid, _ = snapshot.entries[path]
            snapshot.entries[path] = (mode, kind, oid, size)
            read = snapshot.read
            def guarded_read(requested, limit):
                if requested == path: raise AssertionError('invalid metadata must not read bytes')
                return read(requested, limit)
            snapshot.read = guarded_read
            with self.assertRaisesRegex(ValueError, 'size refused'):
                reconcile([snapshot, snapshot], self.trials, self.password, self.oids)




    def test_nested_shared_aggregate_alias_is_held_without_history_relaxation(self):
        record=dict(schemaVersion=1, sharedOriginalSha256='a'*64, noReplay=True,
                    cases={'synthetic-case': dict(state='complete',
                        manifest={'report':{'photos':[{'sha256':self.trials[0]['outgoingSha256']}]}})})
        self.write('api-trials/'+'a'*64+'.aesgcm',encrypt_record(record,self.password))
        with self.assertRaises(ValueError):self.scan()
    SEED = b'\x01' * 32

    def guard_key(self, photo, plate, key_id='parking-guard', seed=None):
        seed = self.SEED if seed is None else seed
        return hmac.new(seed, json.dumps(dict(domain='parking-report/photo-vehicle/v1', key_id=key_id,
                                              photo_sha256=photo, plate=plate),
                                         sort_keys=True, separators=(',', ':')).encode(),
                        hashlib.sha256).hexdigest()

    def write_guard_index(self, key_id='parking-guard', seed=None, guards=None, extensions=None):
        seed = self.SEED if seed is None else seed
        verifier = self.guard_key('', '', key_id=key_id, seed=seed) if False else hmac.new(
            seed, json.dumps(dict(domain='parking-report/photo-vehicle-key-verifier/v1',
                                  key_id=key_id, check='verify-key'),
                             sort_keys=True, separators=(',', ':')).encode(),
            hashlib.sha256).hexdigest()
        index = {'key': {'key_id': key_id, 'verifier': verifier},
                 'guards': guards or {}, 'extensions': extensions or {}}
        self.write('ledger.json', json.dumps({'version': 1, 'photos': {}, 'reports': {},
                                              'photo_vehicle': index}).encode())

    def scan_seed(self, seed=SEED):
        self.git('add','.');self.git('-c','commit.gpgsign=false','commit','-qm','synthetic')
        snap=Snapshot(self.root,self.git('rev-parse','HEAD'))
        return reconcile([snap,snap],self.trials,self.password,self.oids,guard_seed=seed)

    def shared_frame(self, plate=None, with_index=True):
        identity = self.trials[0]['originalSha256']
        original = b'original0'
        self.oids[identity]=hashlib.sha1(b'blob '+str(len(original)).encode()+b'\x00'+original).hexdigest()
        report = {'photo': identity}
        if plate is not None: report['plate'] = plate
        self.write('reports/old/photos/frame.jpg', original)
        self.write('reports/old/report.json', json.dumps(report).encode())
        if with_index: self.write_guard_index()
        return identity

    def test_shared_frame_new_plate_allowed_with_guard_index(self):
        self.shared_frame(plate='7654321')
        result = self.scan_seed()
        self.assertGreater(result['checkedObjects'], 0)

    def test_shared_frame_same_plate_holds_after_attribution(self):
        self.shared_frame(plate='1234567')
        with self.assertRaisesRegex(ValueError, 'photo and plate already held'):
            self.scan_seed()

    def test_unattributed_historical_intake_keeps_hold(self):
        self.shared_frame(plate=None)
        with self.assertRaisesRegex(ValueError, 'historical plate attribution unavailable'):
            self.scan_seed()

    def test_invalid_historical_plate_does_not_prove_distinct_vehicle(self):
        self.shared_frame(plate='not a plate')
        with self.assertRaisesRegex(ValueError, 'historical plate attribution unavailable'):
            self.scan_seed()

    @unittest.skipUnless(importlib.util.find_spec('cryptography'), 'crypto coverage runs in pinned Python smoke environment')
    def test_reused_ciphertext_is_attributed_to_each_claim_path(self):
        identity = self.trials[0]['originalSha256']
        self.assertNotEqual(identity, '0' * 64)
        self.write_guard_index()
        ciphertext = encrypt_record({'report': {'plate': '1234567'}}, self.password)
        self.write('api-trials/' + '0' * 64 + '.aesgcm', ciphertext)
        self.write('api-trials/' + identity + '.aesgcm', ciphertext)
        with self.assertRaisesRegex(ValueError, 'photo and plate already held'):
            self.scan_seed()

    @unittest.skipUnless(importlib.util.find_spec('cryptography'), 'crypto coverage runs in pinned Python smoke environment')
    def test_unattributed_claim_keeps_hold(self):
        identity = self.trials[0]['originalSha256']
        self.write_guard_index()
        self.write('api-trials/' + identity + '.aesgcm', encrypt_record({'report': {}}, self.password))
        with self.assertRaisesRegex(ValueError, 'historical plate attribution unavailable'):
            self.scan_seed()

    def test_existing_guard_pair_holds(self):
        identity = self.shared_frame(plate='7654321')
        self.write_guard_index(guards={self.guard_key(identity, '1234567'): 'c' * 64})
        with self.assertRaises(ValueError):
            self.scan_seed()

    def test_spent_extension_keeps_absolute_hold(self):
        identity = self.shared_frame(plate='7654321')
        self.write_guard_index(extensions={identity: 'c' * 64})
        with self.assertRaises(ValueError):
            self.scan_seed()

    def test_unplated_wanted_photo_keeps_absolute_hold(self):
        self.shared_frame(plate='7654321')
        self.trials[0]['report']['plate'] = ''
        with self.assertRaisesRegex(ValueError, 'historical photo held'):
            self.scan_seed()

    def test_guard_index_requires_seed(self):
        self.shared_frame(plate='7654321')
        self.git('add','.');self.git('-c','commit.gpgsign=false','commit','-qm','synthetic')
        snap=Snapshot(self.root,self.git('rev-parse','HEAD'))
        with self.assertRaisesRegex(ValueError, 'guard seed required'):
            reconcile([snap,snap],self.trials,self.password,self.oids)

    def test_wrong_seed_fails_closed(self):
        self.shared_frame(plate='7654321')
        with self.assertRaisesRegex(ValueError, 'verification failed'):
            self.scan_seed(seed=b'\x02' * 32)

    def test_unknown_key_id_fails_closed(self):
        self.shared_frame(plate='7654321')
        self.write_guard_index(key_id='other-key')
        with self.assertRaisesRegex(ValueError, 'guard key refused'):
            self.scan_seed()

    def test_malformed_guard_index_fails_closed(self):
        self.shared_frame(plate='7654321')
        self.write('ledger.json', json.dumps({'version': 1, 'photos': {}, 'reports': {},
                                              'photo_vehicle': {'key': {}}}).encode())
        with self.assertRaisesRegex(ValueError, 'guard index refused'):
            self.scan_seed()

    def test_pair_exemption_never_relaxes_text_aliases(self):
        self.shared_frame(plate='7654321')
        self.write('reports/old/note.json', json.dumps({'memo': self.trials[0]['report']['text']}).encode())
        with self.assertRaises(ValueError):
            self.scan_seed()

    @unittest.skipUnless(importlib.util.find_spec('cryptography'), 'crypto coverage runs in pinned Python smoke environment')
    def test_claim_same_frame_new_plate_allowed_same_plate_holds(self):
        from supervised_api_trial import encrypt_record
        identity = self.trials[0]['originalSha256']
        self.write_guard_index()
        self.write('api-trials/' + identity + '.aesgcm',
                   encrypt_record({'report': {'plate': '7654321'}}, self.password))
        result = self.scan_seed()
        self.assertGreater(result['checkedObjects'], 0)
        self.write('api-trials/' + identity + '.aesgcm',
                   encrypt_record({'report': {'plate': '1234567'}}, self.password))
        with self.assertRaisesRegex(ValueError, 'photo and plate already held'):
            self.scan_seed()


    def test_invalid_plate_string_never_qualifies_for_exception(self):
        self.shared_frame(plate='7654321')
        self.trials[0]['report']['plate'] = 'x1234567'
        with self.assertRaisesRegex(ValueError, 'historical photo held'):
            self.scan_seed()

    def test_nine_digit_plate_never_qualifies(self):
        self.shared_frame(plate='7654321')
        self.trials[0]['report']['plate'] = '123456789'
        with self.assertRaisesRegex(ValueError, 'historical photo held'):
            self.scan_seed()

    def test_standard_dashed_plate_form_normalizes(self):
        self.shared_frame(plate='7654321')
        self.trials[0]['report']['plate'] = '12-345-67'
        result = self.scan_seed()
        self.assertGreater(result['checkedObjects'], 0)

    def test_dashed_form_same_plate_still_holds(self):
        self.shared_frame(plate='1234567')
        self.trials[0]['report']['plate'] = '12-345-67'
        with self.assertRaisesRegex(ValueError, 'photo and plate already held'):
            self.scan_seed()

    def test_repeated_blob_oid_in_later_intake_still_attributes(self):
        identity = self.trials[0]['originalSha256']
        original = b'original0'
        self.oids[identity] = hashlib.sha1(b'blob ' + str(len(original)).encode() + b'\x00' + original).hexdigest()
        self.write('reports/old/photos/frame.jpg', original)
        self.write('reports/old/report.json', json.dumps({'plate': '7654321'}).encode())
        self.write('reports/other/photos/frame.jpg', original)
        self.write('reports/other/report.json', json.dumps({'plate': '1234567'}).encode())
        self.write_guard_index()
        with self.assertRaisesRegex(ValueError, 'photo and plate already held'):
            self.scan_seed()



if __name__=='__main__':unittest.main()
