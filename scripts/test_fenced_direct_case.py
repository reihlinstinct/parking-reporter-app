import base64
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
from threading import Barrier, Lock, Thread
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout

import approved_batch_worker as worker
from fenced_direct_case import CONFIRM, ENABLE, WORKFLOW, check_run, run_single
from private_original_hold import BRANCH, PrivateOriginalHold, REPO
from shared_original_hold import original_hold
from test_approved_report_batch import Ports, case, package


class Reply(io.BytesIO):
    status = 200

    def __init__(self, obj):
        super().__init__(json.dumps(obj).encode())


class SyntheticLedger:
    """Fake exact-head API. No network or production credential."""

    def __init__(self):
        self.archive = 'a' * 40
        self.head = 'b' * 40
        self.tree = {'ledger.json': ('100644', 'blob', 'a' * 40, 0)}
        self.records = {}
        self.cas = Lock()
        self.sync = None
        self.requests = []
        self.failure = None

    def snap(self):
        return SimpleNamespace(commit=self.head, entries=self.tree.copy())

    def open(self, req, *, timeout):
        self.requests.append((req.method, req.full_url))
        if req.method == 'POST':
            assert req.full_url == 'https://api.github.com/graphql'
            data = json.loads(req.data)['variables']['input']
            assert data['branch'] == {'repositoryNameWithOwner': REPO, 'branchName': BRANCH}
            if self.sync:
                self.sync.wait(timeout=3)
            with self.cas:
                if data['expectedHeadOid'] != self.head:
                    return Reply({'errors': [{'message': 'private conflict detail'}]})
                assert list(data['fileChanges']) == ['additions']
                addition, = data['fileChanges']['additions']
                path, raw = addition['path'], base64.b64decode(addition['contents'])
                assert path not in self.tree
                sha = hashlib.sha1(f'blob {len(raw)}\0'.encode() + raw, usedforsecurity=False).hexdigest()
                self.head = 'c' * 40
                self.tree[path] = ('100644', 'blob', sha, len(raw))
                self.records[(self.head, path)] = dict(path=path, type='file', size=len(raw), sha=sha, encoding='base64',
                                                       content=addition['contents'])
                if self.failure == 'ack':
                    raise TimeoutError('private synthetic transport detail')
                return Reply({'data': {'createCommitOnBranch': {'commit': {'oid': self.head}}}})
        assert req.method == 'GET' and req.full_url.startswith(f'https://api.github.com/repos/{REPO}/contents/')
        path, ref = req.full_url.split('/contents/')[1].split('?ref=')
        value = self.records[(ref, path)].copy()
        if self.failure == 'readback':
            value['path'] += '.wrong'
        if self.failure == 'moved':
            self.head = 'd' * 40
        return Reply(value)


class HoldTests(unittest.TestCase):
    def test_same_head_race_has_one_success_and_create_only_reentry_refuses(self):
        remote = SyntheticLedger()
        old = remote.snap()
        remote.sync = Barrier(2)
        results = []

        def reserve():
            try:
                results.append(PrivateOriginalHold('dummy', remote).claim('1' * 64, old))
            except ValueError as error:
                results.append(str(error))

        threads = [Thread(target=reserve), Thread(target=reserve)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(5)
            self.assertFalse(thread.is_alive())
        self.assertCountEqual(results, ['c' * 40, 'private hold commit unverified; reconcile without replay'])
        self.assertEqual(len(remote.records), 1)
        with self.assertRaisesRegex(ValueError, 'already held'):
            PrivateOriginalHold('dummy', remote).claim('1' * 64, remote.snap())
        self.assertEqual([method for method, _ in remote.requests].count('POST'), 2)

    def test_stale_expected_head_and_existing_descendant_refuse(self):
        remote = SyntheticLedger(); old = remote.snap()
        remote.head = 'f' * 40
        with self.assertRaisesRegex(ValueError, 'commit unverified'):
            PrivateOriginalHold('dummy', remote).claim('1' * 64, old)
        self.assertEqual(len(remote.records), 0)
        remote.tree[original_hold('2' * 64)[0] + '/nested'] = remote.tree['ledger.json']
        with self.assertRaisesRegex(ValueError, 'already held'):
            PrivateOriginalHold('dummy', remote).claim('2' * 64, remote.snap())
        self.assertEqual(len(remote.requests), 1)

    def run_fake(self, remote, ports, *, mutate=None):
        manifest, pin, _ = case(1, '1280', 1)
        archive_entries = {'reports/synthetic.json': ('100644', 'blob', '9' * 40, 0)}
        archive = SimpleNamespace(commit=remote.archive, entries=archive_entries)
        tree = {p: v[2] for p, v in archive.entries.items()}
        results = []
        save_count = 0

        def claim_factory(identity, acknowledge):
            nonlocal save_count
            ordinary = ports.claim(identity)
            path = 'api-trials/' + identity + '.aesgcm'

            def save(record):
                nonlocal save_count
                ordinary.save(record)
                prior = tree.get(path)
                save_count += 1
                tree[path] = f'{save_count:040x}'
                acknowledge(identity, prior, tree[path])
                if mutate and record['state'] == 'creating':
                    mutate(tree)

            return SimpleNamespace(save=save)

        def reconcile(trials):
            self.assertEqual(trials[0]['originalSha256'], pin['originalSha256'])
            self.assertEqual(trials[0]['outgoingSha256'], pin['outgoingSha256'])
            ports.reconcile(trials)

        run_single([manifest], api=ports, claim_factory=claim_factory, reconcile=reconcile, guard=ports.guard,
                   heads=lambda: [remote.archive, remote.head], archive_tree=lambda: tree,
                   snapshots=[archive, remote.snap()], hold=PrivateOriginalHold('dummy', remote),
                   run_id='50', results=results)
        return results

    def test_shared_hold_verified_before_first_municipal_request(self):
        remote, ports = SyntheticLedger(), Ports()
        original_preflight = ports.preflight

        def preflight(reports):
            self.assertEqual([m for m, _ in remote.requests], ['POST', 'GET'])
            self.assertEqual(len(remote.records), 1)
            original_preflight(reports)

        ports.preflight = preflight
        results = self.run_fake(remote, ports)
        self.assertEqual([r['state'] for r in results], ['complete'])
        self.assertEqual((ports.creates, ports.attaches), (1, 1))
        self.assertEqual(len(remote.records), 1)

    def test_ambiguous_hold_bad_readback_and_ref_movement_stop_before_login_or_create(self):
        for failure in ['ack', 'readback', 'moved']:
            with self.subTest(failure=failure):
                remote, ports = SyntheticLedger(), Ports()
                remote.failure = failure
                with self.assertRaises(ValueError) as err:
                    self.run_fake(remote, ports)
                self.assertNotIn('private synthetic transport detail', str(err.exception))
                self.assertNotIn('preflight', [e[0] for e in ports.events])
                self.assertEqual((ports.creates, ports.attaches), (0, 0))
                self.assertEqual(len(remote.records), 1)
                self.assertEqual([m for m, _ in remote.requests].count('POST'), 1)

    def test_uncertain_create_or_attachment_keeps_hold_and_prevents_replay(self):
        for knobs in [{'fail_create_at': 1}, {'fail_attach_at': 1}]:
            with self.subTest(knobs=knobs):
                remote, ports = SyntheticLedger(), Ports(**knobs)
                with self.assertRaisesRegex(ValueError, 'uncertain'):
                    self.run_fake(remote, ports)
                self.assertEqual(ports.creates, 1)
                self.assertEqual(len(remote.records), 1)
                with self.assertRaisesRegex(ValueError, 'already held'):
                    self.run_fake(remote, ports)
                self.assertEqual(ports.creates, 1)
                self.assertEqual([m for m, _ in remote.requests].count('POST'), 1)

    def test_unrelated_archive_change_stops_before_create(self):
        remote, ports = SyntheticLedger(), Ports()
        with self.assertRaisesRegex(ValueError, 'archive moved'):
            self.run_fake(remote, ports, mutate=lambda tree: tree.update({'reports/new.json': '0' * 40}))
        self.assertEqual(ports.creates, 0)
        self.assertEqual(len(remote.records), 1)

    def test_prior_history_refuses_without_even_attempting_hold(self):
        remote, ports = SyntheticLedger(), Ports(reconcile_fail=True)
        with self.assertRaisesRegex(ValueError, 'history held'):
            self.run_fake(remote, ports)
        self.assertEqual(remote.requests, [])
        self.assertEqual(ports.creates, 0)


class GateTests(unittest.TestCase):
    def setUp(self):
        repo = worker.REPOSITORY
        self.env = dict(GITHUB_REPOSITORY=repo, GITHUB_REPOSITORY_ID=worker.REPOSITORY_ID,
                        GITHUB_ACTIONS='true', GITHUB_REF='refs/heads/main', GITHUB_SHA='a' * 40,
                        GITHUB_EVENT_NAME='workflow_dispatch', GITHUB_RUN_ATTEMPT='1', GITHUB_RUN_ID='50',
                        GITHUB_ACTOR_ID=worker.OWNER_ID, GITHUB_TRIGGERING_ACTOR='reihlinstinct',
                        GITHUB_WORKFLOW_REF=f'{repo}/{WORKFLOW}@refs/heads/main',
                        BATCH_CONFIRM=CONFIRM, DIRECT_CASE_FALLBACK_ENABLED=ENABLE,
                        TRIAL_OTHER_WRITERS_FENCED='CONFIRMED', BATCH_PRIVATE_REF='b' * 40,
                        BATCH_APPROVED_OUTER_SHA256='c' * 64, BATCH_PRIVATE_PATH='batches/test/input.zip.enc',
                        SUBMISSION_EXPIRES_AT='2026-12-25T12:00:00+00:00')
        self.now = datetime(2026, 12, 25, 11, tzinfo=timezone.utc)

    def test_default_off_other_branch_sole_writer_or_local_refuses(self):
        worker.pin_inputs(self.env, self.now)
        for key, value in {'GITHUB_REF': 'refs/heads/submission/stable-main-20261224',
                           'TRIAL_OTHER_WRITERS_FENCED': '', 'DIRECT_CASE_FALLBACK_ENABLED': '',
                           'GITHUB_WORKFLOW_REF': '', 'GITHUB_ACTIONS': '', 'GITHUB_RUN_ATTEMPT': '2'}.items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                worker.pin_inputs(dict(self.env, **{key: value}), self.now)

    def test_fixed_workflow_and_verified_live_run(self):
        run = dict(id=50, run_attempt=1, event='workflow_dispatch', path=WORKFLOW, status='in_progress',
                   head_branch='main', head_sha='a' * 40,
                   repository={'full_name': worker.REPOSITORY, 'id': int(worker.REPOSITORY_ID)},
                   actor={'id': int(worker.OWNER_ID)})
        def check(value):
            check_run(value, self.env, worker.REPOSITORY, worker.REPOSITORY_ID, worker.OWNER_ID)
        check(run)
        for key in ['path', 'head_sha', 'event', 'status', 'id', 'run_attempt', 'head_branch']:
            with self.subTest(key=key), self.assertRaises(ValueError):
                check(dict(run, **{key: 'wrong'}))
        workflow = (Path(__file__).resolve().parents[1] / WORKFLOW).read_text()
        self.assertIn('\nconcurrency:\n  group: live-emulator-e2e\n  cancel-in-progress: false\n', workflow)
        # Three steps carry the dispatch inputs: the source-only gate, the package preflight
        # (same guard, run before the VPN) and the filing run itself.
        self.assertEqual(workflow.count('DIRECT_CASE_FALLBACK_ENABLED: ${{ vars.DIRECT_CASE_FALLBACK_ENABLED }}'), 3)
        self.assertNotIn('DIRECT_CASE_FALLBACK_ENABLED: FENCED_DIRECT_CASE_V1', workflow)


class WorkerWiringTests(unittest.TestCase):
    def test_worker_uses_tracked_fallback_and_failed_readback_never_reaches_preflight(self):
        root_dir = Path(__file__).resolve().parents[1]
        import sys
        sys.path.insert(0, str(root_dir))
        import fetch_live_batch
        import live_batch_hybrid
        import private_original_hold
        import trial.l2tp
        remote, ports = SyntheticLedger(), Ports()
        remote.failure = 'readback'
        input_zip = package([case(1, '1280', 1)])
        self.addCleanup(__import__('shutil').rmtree, input_zip.parent)
        archive = SimpleNamespace(commit=remote.archive, entries={})
        ledger = remote.snap()
        previous_umask = worker.os.umask(0o077)
        self.addCleanup(worker.os.umask, previous_umask)
        logs = io.StringIO()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / 'runtime'
            cp = Path(td) / 'classpath'
            cp.write_text('synthetic')

            def path(arg):
                if arg == '/tmp/approved-case-batch':
                    return root
                if arg == 'app/build/batch-bridge/classpath.txt':
                    return cp
                return Path(arg)

            def decrypt(*args, **kwargs):
                (root / 'input.zip').write_bytes(input_zip.read_bytes())

            with patch.object(worker, 'Path', side_effect=path), patch.object(worker.sys, 'argv', ['worker']), \
                 patch.dict(worker.os.environ, {'APPROVED_BATCH_ROUTE_ENABLED': 'APPROVED_BATCH_V1',
                     'BATCH_CONFIRM': CONFIRM, 'GITHUB_RUN_ID': '50', 'TRIAL_DATA_KEY': 'synthetic-key-21',
                     'BATCH_PRIVATE_CONTENTS_TOKEN': 'dummy'}, clear=True), \
                 patch.object(worker, 'source_guard'), patch.object(worker, 'take_bridge_identity', return_value={}), \
                 patch.object(worker.subprocess, 'run', side_effect=decrypt), patch.object(fetch_live_batch, 'stage'), \
                 patch.object(worker, 'private_heads', side_effect=lambda env: [remote.archive, remote.head]), \
                 patch.object(worker, 'private_trees', return_value=[{}, {}]), \
                 patch.object(worker, 'history_snapshot', return_value=[archive, ledger]), \
                 patch.object(worker, 'reconcile', return_value={}), \
                 patch.object(trial.l2tp, 'verify_municipal_routes'), \
                 patch.object(live_batch_hybrid, 'BridgeAdapter', return_value=ports), \
                 patch.object(ports, 'close', create=True), \
                 patch.object(private_original_hold, 'PrivateOriginalHold', return_value=PrivateOriginalHold('dummy', remote)), \
                 patch.object(worker, 'PrivateTrialClaim') as archive_claim, redirect_stdout(logs):
                self.assertEqual(worker.main(), 1)
                archive_claim.assert_not_called()
            self.assertTrue((root / 'result.json.enc').is_file())
        self.assertEqual([method for method, _ in remote.requests], ['POST', 'GET'])
        self.assertEqual(len(remote.records), 1)
        self.assertNotIn('preflight', [event[0] for event in ports.events])
        self.assertNotIn('shared-original-holds', logs.getvalue())


if __name__ == '__main__':
    unittest.main()
