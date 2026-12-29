"""Offline regressions for owner-approved claim release (RELEASE_HELD_CLAIM)."""
import base64
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from audit_legacy_history import Snapshot
from approved_batch_history import reconcile
from supervised_api_trial import PrivateTrialRelease, encrypt_record
import approved_batch_worker as worker

PASSWORD = b'claim-release-test-password'
X, Y, Z = '1' * 64, '2' * 64, '9' * 64
TEXT = 'approved report text'
TRIALS = [{'originalSha256': X, 'outgoingSha256': Y, 'report': {'text': TEXT}}]
PHOTO_OIDS = {X: 'f' * 40, Y: 'e' * 40}


def claim_record():
    return dict(schemaVersion=1, originalHash=X, outgoingHash=Y,
                report={'text': TEXT}, runId='1', state='reserved')


def release_record(claim=X):
    return dict(schemaVersion=1, kind='claim-release', claimSha256=claim, runId='77')


def git_repo(files):
    """Real immutable commit over {path: bytes}; Snapshot refuses anything else."""
    root = tempfile.TemporaryDirectory()
    env = {'GIT_AUTHOR_NAME': 't', 'GIT_AUTHOR_EMAIL': 't@t', 'GIT_COMMITTER_NAME': 't',
           'GIT_COMMITTER_EMAIL': 't@t', 'PATH': __import__('os').defpath}
    def git(*args):
        subprocess.run(['git', '-C', root.name, *args], check=True, env=env,
                       capture_output=True, timeout=30)
    git('init', '-q')
    for name, data in files.items():
        target = Path(root.name) / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    git('add', '.')
    git('commit', '-q', '-m', 'test')
    commit = subprocess.run(['git', '-C', root.name, 'rev-parse', 'HEAD'], check=True,
                            env=env, capture_output=True, timeout=30).stdout.decode().strip()
    return root, commit


def snapshots(archive_files, ledger_files=None):
    archive, acommit = git_repo(archive_files)
    ledger, lcommit = git_repo(ledger_files or {'ledger.json': b'{"entries": []}'})
    return [archive, ledger], [Snapshot(archive.name, acommit), Snapshot(ledger.name, lcommit)]


def base_archive():
    return {'reports/2026-01-01/note.json': b'{"note": "unrelated"}',
            'api-trials/' + X + '.aesgcm': encrypt_record(claim_record(), PASSWORD)}


class ReconcileReleaseTest(unittest.TestCase):
    def test_unreleased_claim_still_holds(self):
        keep, snaps = snapshots(base_archive())
        with self.assertRaisesRegex(ValueError, 'original already held'):
            reconcile(snaps, TRIALS, PASSWORD, PHOTO_OIDS)
        [r.cleanup() for r in keep]

    def test_valid_release_lifts_claim_hold_and_aliases(self):
        files = base_archive()
        files['api-trials/' + X + RELEASE] = encrypt_record(release_record(), PASSWORD)
        keep, snaps = snapshots(files)
        result = reconcile(snaps, TRIALS, PASSWORD, PHOTO_OIDS)
        self.assertEqual(snaps[0].commit, result['archiveCommit'])
        self.assertEqual(snaps[1].commit, result['ledgerCommit'])
        [r.cleanup() for r in keep]

    def test_malformed_release_fails_closed(self):
        files = base_archive()
        files['api-trials/' + X + RELEASE] = b'not-an-envelope'
        keep, snaps = snapshots(files)
        with self.assertRaises(ValueError):
            reconcile(snaps, TRIALS, PASSWORD, PHOTO_OIDS)
        [r.cleanup() for r in keep]

    def test_release_naming_another_claim_fails_closed(self):
        files = base_archive()
        files['api-trials/' + X + RELEASE] = encrypt_record(release_record(claim=Z), PASSWORD)
        keep, snaps = snapshots(files)
        with self.assertRaisesRegex(ValueError, 'release record refused'):
            reconcile(snaps, TRIALS, PASSWORD, PHOTO_OIDS)
        [r.cleanup() for r in keep]

    def test_release_for_other_identity_does_not_lift(self):
        files = base_archive()
        files['api-trials/' + Z + RELEASE] = encrypt_record(release_record(claim=Z), PASSWORD)
        keep, snaps = snapshots(files)
        with self.assertRaisesRegex(ValueError, 'original already held'):
            reconcile(snaps, TRIALS, PASSWORD, PHOTO_OIDS)
        [r.cleanup() for r in keep]

    def test_release_with_extra_keys_fails_closed(self):
        record = dict(release_record(), note='surprise')
        files = base_archive()
        files['api-trials/' + X + RELEASE] = encrypt_record(record, PASSWORD)
        keep, snaps = snapshots(files)
        with self.assertRaisesRegex(ValueError, 'release record refused'):
            reconcile(snaps, TRIALS, PASSWORD, PHOTO_OIDS)
        [r.cleanup() for r in keep]

    def test_release_path_with_bad_identity_fails_closed(self):
        files = base_archive()
        files['api-trials/not-hex' + RELEASE] = encrypt_record(release_record(), PASSWORD)
        keep, snaps = snapshots(files)
        with self.assertRaisesRegex(ValueError, 'release identity refused'):
            reconcile(snaps, TRIALS, PASSWORD, PHOTO_OIDS)
        [r.cleanup() for r in keep]


RELEASE = '.release.aesgcm'


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self, limit):
        return self.payload


class FakeOpener:
    """Captures the create body and acknowledges with its true Git blob id."""
    def __init__(self, fail=False):
        self.fail, self.requests = fail, []
    def open(self, request, timeout=None):
        self.requests.append(request)
        if self.fail:
            raise OSError('transport down')
        body = json.loads(request.data)
        blob = base64.b64decode(body['content'])
        sha = hashlib.sha1(b'blob ' + str(len(blob)).encode() + b'\x00' + blob).hexdigest()
        return FakeResponse(json.dumps({'content': {'sha': sha}}).encode())


class PrivateTrialReleaseTest(unittest.TestCase):
    def test_create_only_single_save(self):
        opener = FakeOpener()
        release = PrivateTrialRelease(X, 'token', PASSWORD, opener=opener)
        release.save(release_record())
        self.assertTrue(release.done)
        self.assertEqual(1, len(opener.requests))
        self.assertIn(X + RELEASE, opener.requests[0].full_url)
        self.assertNotIn(b'"sha"', opener.requests[0].data)  # create-only: no CAS revision
        with self.assertRaisesRegex(ValueError, 'already persisted'):
            release.save(release_record())

    def test_record_must_name_its_claim(self):
        release = PrivateTrialRelease(X, 'token', PASSWORD, opener=FakeOpener())
        with self.assertRaisesRegex(ValueError, 'does not match its claim'):
            release.save(release_record(claim=Z))

    def test_transport_failure_poisons(self):
        release = PrivateTrialRelease(X, 'token', PASSWORD, opener=FakeOpener(fail=True))
        with self.assertRaisesRegex(ValueError, 'reconcile before continuing'):
            release.save(release_record())
        with self.assertRaisesRegex(ValueError, 'uncertain persistence'):
            release.save(release_record())


def base_env(**overrides):
    env = dict(GITHUB_REPOSITORY='reihlinstinct/parking-reporter-app',
               GITHUB_REPOSITORY_ID='1411863751', GITHUB_EVENT_NAME='workflow_dispatch',
               GITHUB_RUN_ATTEMPT='1', GITHUB_REF='refs/heads/main',
               GITHUB_ACTOR_ID='337939899', GITHUB_TRIGGERING_ACTOR='reihlinstinct',
               BATCH_CONFIRM=worker.RELEASE_CONFIRM, TRIAL_OTHER_WRITERS_FENCED='CONFIRMED',
               GITHUB_SHA='a' * 40, RELEASE_CLAIM_SHA256=X,
               SUBMISSION_EXPIRES_AT=(datetime.now(timezone.utc) + timedelta(hours=1)).isoformat())
    env.update(overrides)
    return env


class PinReleaseInputsTest(unittest.TestCase):
    def test_owner_dispatch_on_main_and_frozen_lane_accepted(self):
        worker.pin_release_inputs(base_env())
        worker.pin_release_inputs(base_env(GITHUB_REF='refs/heads/submission/stable-main-20261203'))

    def test_arbitrary_branch_refused(self):
        with self.assertRaises(ValueError):
            worker.pin_release_inputs(base_env(GITHUB_REF='refs/heads/feature/x'))

    def test_batch_confirm_refused_on_release_route(self):
        with self.assertRaises(ValueError):
            worker.pin_release_inputs(base_env(BATCH_CONFIRM='FILE_APPROVED_BATCH_ONCE'))

    def test_exact_claim_identity_required(self):
        for bad in ('', 'g' * 64, 'A' * 64, X[:-1]):
            with self.assertRaises(ValueError):
                worker.pin_release_inputs(base_env(RELEASE_CLAIM_SHA256=bad))

    def test_expired_approval_refused(self):
        past = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        with self.assertRaises(ValueError):
            worker.pin_release_inputs(base_env(SUBMISSION_EXPIRES_AT=past))

    def test_batch_route_pins_accept_frozen_lane(self):
        env = base_env(BATCH_CONFIRM='FILE_APPROVED_BATCH_ONCE',
                       GITHUB_REF='refs/heads/submission/stable-main-20261203',
                       BATCH_PRIVATE_REF='b' * 40,
                       BATCH_PRIVATE_PATH='batches/test-1/input.zip.enc',
                       BATCH_APPROVED_OUTER_SHA256='c' * 64)
        worker.pin_inputs(env)


if __name__ == '__main__':
    unittest.main()
