import base64
import copy
import hashlib
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from approved_batch_history import decrypt_claim
from approved_batch_worker import OWNER_ID, RECOVERY_CONFIRM, pin_inputs
from audit_legacy_history import Snapshot
from bound_issue_input import bind
from held_issue_recovery import execute, verify_old_run
from issue_batch_package import validate
from issue_key_derivation import identity_key
from multi_original_issue import scan_manifest
from supervised_api_trial import encrypt_record
from test_approved_report import Ports, fixture


def blob(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()


class MemorySnapshot(Snapshot):
    def __init__(self, files, commit):
        self.files = copy.deepcopy(files)
        self.commit = commit
        self.entries = {p: ('100644', 'blob', blob(d), len(d)) for p, d in self.files.items()}

    def read(self, path, limit=4*1024*1024):
        self.assert_valid(path, limit)
        return self.files[path]

    def assert_valid(self, path, limit):
        if path not in self.files or len(self.files[path]) > limit:
            raise ValueError('synthetic unavailable file')


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.manifest, self.pin, self.files = fixture(count=1, category='1280')
        self.password = b'synthetic-only-password'
        self.key_id = 'synthetic'
        self.seed = identity_key(self.password)
        binding = bind(self.manifest, key_id=self.key_id, seed=self.seed,
                       kind='nonvehicle', stable_issue_id='synthetic-issue')
        self.approval = dict(kind='nonvehicle', stableIssueId='synthetic-issue', admission=binding)
        self.path = 'api-issues/' + binding['issueIdentity'] + '.aesgcm'
        self.initial = dict(schemaVersion=3, noReplay=True,
            issue=dict(binding, stableIssueId='synthetic-issue', keyId=self.key_id),
            record=dict(schemaVersion=1, noReplay=True, runId='501', state='creating', manifest=self.manifest,
                        photos=[dict(sha256=self.manifest['report']['photos'][0]['sha256'], state='pending')]))
        self.archive = {}
        self.ledger = {'ledger.json': b'{"version":1,"reports":{},"photos":{}}'}
        self.oids = {hashlib.sha256(d).hexdigest(): blob(d) for p, d in self.files.items() if p != 'trial.json'}
        self.recovery = dict(heldRunId='501', nonIntake='OWNER_ATTESTS_CONFIRMED_NON_INTAKE',
                             evidenceSha256='a'*64)
        self.set_old()
        self.api = Ports()
        self.puts = []
        self.bad_ack = self.conflict = self.drift_after_put = False

    def set_old(self):
        data = encrypt_record(self.initial, self.password)
        self.archive[self.path] = data
        self.recovery['heldBlob'] = blob(data)

    def snapshots(self):
        return [MemorySnapshot(self.archive, 'a'*40), MemorySnapshot(self.ledger, 'b'*40)]

    def trees(self):
        return [{p: e[2] for p, e in s.entries.items()} for s in self.snapshots()]

    def open(self, request, timeout):
        self.assertEqual(self.path, request.full_url.split('/contents/')[1])
        body = json.loads(request.data)
        if self.conflict or body['sha'] != blob(self.archive[self.path]):
            raise ValueError('synthetic CAS conflict')
        stored = base64.b64decode(body['content'])
        self.puts.append(json.loads(decrypt_claim(stored, self.password)))
        self.archive[self.path] = stored
        if self.drift_after_put:
            self.ledger['unrelated.json'] = b'{}'
        return io.BytesIO(json.dumps(dict(content=dict(sha='f'*40 if self.bad_ack else blob(stored)))).encode())

    def run_recovery(self, run='502'):
        return execute(self.manifest, self.approval, self.recovery, snapshots=self.snapshots(), photo_oids=self.oids,
            key_id=self.key_id, seed=self.seed, password=self.password, token='synthetic', api=self.api,
            guard=self.api.guard, current_trees=self.trees, run_id=run, opener=self)

    def create_count(self):
        return sum(k[0]=='create' for k in self.api.events)

    def test_one_cas_then_create_and_attach_exact_recovery(self):
        result = self.run_recovery()
        self.assertTrue(result['photosAttached'])
        self.assertEqual(1,self.create_count())
        self.assertEqual(self.recovery,self.puts[0]['record']['recovery'])
        self.assertEqual('creating',self.puts[0]['record']['state'])
        with self.assertRaises(ValueError): self.run_recovery(run='503')
        self.assertEqual(1,self.create_count())

    def test_ordinary_scanner_remains_held(self):
        s = scan_manifest(self.manifest,self.approval,snapshots=self.snapshots(),photo_oids=self.oids,
                          key_id=self.key_id,seed=self.seed,password=self.password,allow_unclaimed=True)
        self.assertTrue(s['sameIssueHeld'])

    def test_wrong_held_revision_or_prior_run_refused(self):
        stale = copy.deepcopy(self.recovery)
        self.recovery['heldBlob']='f'*40
        with self.assertRaises(ValueError): self.run_recovery()
        self.recovery = dict(stale, heldRunId='505')
        with self.assertRaises(ValueError): self.run_recovery()
        self.assertEqual([],self.puts)

    def test_receipt_or_prior_recovery_refused_even_when_blob_matches(self):
        for extra in (dict(case={'WebCaseIdInCRM': 'synthetic'}), dict(recovery=copy.deepcopy(self.recovery))):
            old = copy.deepcopy(self.initial)
            self.initial['record'].update(extra)
            self.set_old()
            with self.assertRaises(ValueError): self.run_recovery()
            self.initial=old
        self.assertEqual([],self.puts)

    def test_duplicate_claim_on_ledger_refuses(self):
        self.ledger[self.path] = self.archive[self.path]
        with self.assertRaises(ValueError): self.run_recovery()
        self.assertEqual([],self.puts)

    def test_other_verified_issue_for_same_original_refuses(self):
        other = bind(self.manifest, key_id=self.key_id, seed=self.seed,
                     kind='nonvehicle', stable_issue_id='other-issue')
        prior = dict(self.initial, issue=dict(other, stableIssueId='other-issue', keyId=self.key_id))
        self.archive['api-issues/'+other['issueIdentity']+'.aesgcm'] = encrypt_record(prior, self.password)
        with self.assertRaises(ValueError): self.run_recovery()
        self.assertEqual([],self.puts)

    def test_an_unclaimed_record_for_the_same_original_refuses(self):
        # allow_unclaimed=True skips only the authenticated held record, never the whole history:
        # a second unclaimed archive record for the same original must still stop the recovery.
        other = bind(self.manifest, key_id=self.key_id, seed=self.seed,
                     kind='nonvehicle', stable_issue_id='other-issue')
        prior = dict(self.initial, issue=dict(other, stableIssueId='other-issue', keyId=self.key_id))
        prior['record'] = dict(prior['record'], state='started')
        self.archive['api-issues/'+other['issueIdentity']+'.aesgcm'] = encrypt_record(prior, self.password)
        with self.assertRaises(ValueError): self.run_recovery()
        self.assertEqual([],self.puts)

    def test_fence_drift_bad_ack_or_conflict_never_creates(self):
        for fault in ('drift_after_put','bad_ack','conflict'):
            with self.subTest(fault=fault):
                self.setUp()
                setattr(self,fault,True)
                with self.assertRaises(ValueError): self.run_recovery()
                self.assertEqual(0,self.create_count())

    def test_uncertain_create_does_not_reopen_even_on_new_revision(self):
        self.api.fail_create=True
        with self.assertRaises(ValueError): self.run_recovery()
        self.recovery.update(heldRunId='502',heldBlob=blob(self.archive[self.path]))
        with self.assertRaises(ValueError): self.run_recovery(run='503')
        self.assertEqual(1,self.create_count())

    def test_recovery_package_refused_in_regular_mode(self):
        with TemporaryDirectory() as td:
            path=Path(td)/'fixture.zip'
            head=dict(schemaVersion=3,cases=[self.pin],issueApprovals=[self.approval],recovery=self.recovery)
            with ZipFile(path,'w') as z:
                z.writestr('manifest.json',json.dumps(head))
                for p,data in self.files.items(): z.writestr('cases/000/'+p,data)
            with self.assertRaises(ValueError): validate(path)
            self.assertEqual(self.recovery,validate(path,recovery=True)[5])

    def test_not_enabled_by_ordinary_route_flag(self):
        from approved_batch_worker import REPOSITORY,REPOSITORY_ID,OWNER_ID
        from datetime import datetime,timezone,timedelta
        now=datetime.now(timezone.utc)
        env=dict(GITHUB_REPOSITORY=REPOSITORY,GITHUB_REPOSITORY_ID=REPOSITORY_ID,GITHUB_EVENT_NAME='workflow_dispatch',
                 GITHUB_RUN_ATTEMPT='1',GITHUB_REF='refs/heads/main',GITHUB_ACTOR_ID=OWNER_ID,
                 GITHUB_TRIGGERING_ACTOR='reihlinstinct',BATCH_CONFIRM=RECOVERY_CONFIRM,TRIAL_OTHER_WRITERS_FENCED='CONFIRMED',
                 GITHUB_SHA='d'*40,SUBMISSION_EXPIRES_AT=(now+timedelta(minutes=1)).isoformat(),BATCH_PRIVATE_REF='a'*40,
                 BATCH_PRIVATE_PATH='batches/synthetic/input.zip.enc',BATCH_APPROVED_OUTER_SHA256='b'*64,
                 APPROVED_BATCH_ROUTE_ENABLED='APPROVED_BATCH_V1')
        with self.assertRaises(ValueError): pin_inputs(env,now=now)
        env['APPROVED_HELD_ISSUE_RECOVERY_PIN']='c'*64
        with self.assertRaises(ValueError): pin_inputs(env,now=now)
        env['APPROVED_HELD_ISSUE_RECOVERY_PIN']='b'*64
        pin_inputs(env,now=now)
        env['GITHUB_RUN_ATTEMPT']='2'
        with self.assertRaises(ValueError): pin_inputs(env,now=now)

    def test_only_failed_exact_first_attempt_can_be_reconciled(self):
        run = dict(id=501,path='.github/workflows/approved-case-batch.yml',event='workflow_dispatch',
                   run_attempt=1,status='completed',conclusion='failure',actor={'id':int(OWNER_ID)})
        verify_old_run(self.recovery,lambda path: run,'502')
        for change in (dict(id=500),dict(status='in_progress'),dict(conclusion='success'),
                       dict(path='.github/workflows/unrelated.yml'),dict(run_attempt=2),dict(actor={'id':0})):
            with self.assertRaises(ValueError):
                verify_old_run(self.recovery,lambda path: dict(run,**change),'502')
