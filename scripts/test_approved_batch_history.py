"""Synthetic immutable Git history; no accounts, secrets or external calls."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from approved_batch_history import HistoryReason, HistoryRefusal, reconcile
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
        self.git('add','.');self.git('-c','commit.gpgsign=false','commit','--allow-empty','-qm','synthetic')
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

    def test_reason_preserves_json_alias_hold_without_exposing_content(self):
        self.write('app-reservations/held.json', json.dumps({
            'syntheticAlias': self.trials[0]['report']['text'],
        }).encode())
        with self.assertRaises(HistoryRefusal) as caught:
            self.scan()
        self.assertIs(caught.exception.reason, HistoryReason.HELD)
        self.assertEqual(str(caught.exception),
                         'historical document unavailable or conflicting; reconcile without replay')

    def test_invalid_json_is_not_reported_as_a_hold(self):
        self.write('reports/old/report.json', b'{')
        with self.assertRaises(HistoryRefusal) as caught:
            self.scan()
        self.assertIs(caught.exception.reason, HistoryReason.INVALID_EVIDENCE)

    def test_capacity_refusal_keeps_the_same_limit(self):
        with patch('approved_batch_history.MAX_TOTAL', 0), self.assertRaises(HistoryRefusal) as caught:
            self.scan()
        self.assertIs(caught.exception.reason, HistoryReason.CAPACITY)

    def test_shared_source_hold_blocks_changed_rendition_before_external_effect(self):
        from shared_original_hold import original_hold
        digest=self.trials[0]['originalSha256']
        path,record=original_hold(digest)
        self.write(path,json.dumps(record).encode())
        self.trials[0]['outgoingSha256']='e'*64
        self.oids={t[k]:'c'*40 for t in self.trials for k in ('originalSha256','outgoingSha256')}
        effects=[]
        def admit_then_create():
            self.scan()
            effects.append('create')
            effects.append('upload')
        with self.assertRaisesRegex(ValueError,'shared original already held'):
            admit_then_create()
        self.assertEqual(effects,[])
        self.trials[0]['originalSha256']='d'*64
        self.oids={t[k]:'c'*40 for t in self.trials for k in ('originalSha256','outgoingSha256')}
        admit_then_create()
        self.assertEqual(effects,['create','upload'])

    def test_shared_hold_path_binding_and_no_replay_are_not_optional(self):
        from shared_original_hold import original_hold
        path,record=original_hold('d'*64)
        self.write(path,json.dumps(dict(record,noReplay=False)).encode())
        with self.assertRaisesRegex(ValueError,'shared original hold record refused'):
            self.scan()
        (self.root/path).unlink()
        self.write(path,json.dumps(dict(record,originalSha256='e'*64)).encode())
        with self.assertRaisesRegex(ValueError,'shared original hold record refused'):
            self.scan()
        (self.root/path).unlink()
        self.write(path.removesuffix('.json'),json.dumps(record).encode())
        with self.assertRaisesRegex(ValueError,'shared original hold path refused'):
            self.scan()

    def test_same_blob_must_match_each_hold_path(self):
        from shared_original_hold import original_hold
        good,record=original_hold('d'*64)
        wrong,_=original_hold('e'*64)
        raw=json.dumps(record).encode()
        self.write(good,raw)
        self.write(wrong,raw)
        with self.assertRaisesRegex(ValueError,'shared original hold record refused'):
            self.scan()

    def test_shared_hold_across_two_refs_counts_one_unique_blob(self):
        from shared_original_hold import original_hold
        from unittest.mock import patch
        cap=self.scan()['checkedBytes']
        path,record=original_hold('d'*64)
        raw=json.dumps(record).encode()
        self.write(path,raw)
        with patch('approved_batch_history.MAX_TOTAL',cap+len(raw)):
            self.assertEqual(self.scan()['checkedBytes'],cap+len(raw))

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

if __name__=='__main__':unittest.main()
