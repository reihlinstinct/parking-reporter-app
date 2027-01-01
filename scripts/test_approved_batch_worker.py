"""Synthetic source/workflow contracts. No network, dispatch or live worker."""
from contextlib import redirect_stdout
from datetime import datetime, timezone, timedelta
import io
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
import approved_batch_worker as w
import submission_branch


class SourceTest(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,11,21,16,tzinfo=timezone.utc)
        self.env=dict(GITHUB_REPOSITORY=w.REPOSITORY,GITHUB_REPOSITORY_ID=w.REPOSITORY_ID,
                      GITHUB_ACTOR_ID=w.OWNER_ID,GITHUB_TRIGGERING_ACTOR='reihlinstinct',
                      GITHUB_REF='refs/heads/main',GITHUB_EVENT_NAME='workflow_dispatch',GITHUB_RUN_ATTEMPT='1',
                      GITHUB_SHA='a'*40,BATCH_CONFIRM='FILE_APPROVED_BATCH_ONCE',TRIAL_OTHER_WRITERS_FENCED='CONFIRMED',
                      SUBMISSION_EXPIRES_AT=(self.now+timedelta(hours=1)).isoformat(),
                      BATCH_PRIVATE_REF='b'*40,BATCH_PRIVATE_PATH='batches/synthetic/input.zip.enc',
                      BATCH_APPROVED_OUTER_SHA256='c'*64)
        self.checks=[dict(id=i, name=n,status='completed',conclusion='success')
                     for i,n in enumerate(sorted(w.REQUIRED_CHECKS),1)]

    def guard(self,changes=None,checks=None,head=None,total=None):
        rows=self.checks if checks is None else checks
        def read(path,env):
            if path=='/git/ref/heads/main':return {'object':{'sha':head or 'a'*40}}
            return dict(total_count=len(rows) if total is None else total,check_runs=rows)
        original=w.pin_inputs
        with patch.object(w,'pin_inputs',side_effect=lambda e:original(e,self.now)):
            w.source_guard(dict(self.env,**(changes or {})),read)

    def test_main_new_owner_dispatch_requires_exact_green_source_no_branch_or_pr(self):self.guard()

    def test_malformed_github_reads_fail_closed_and_identify_only_read_step(self):
        first = dict(total_count=101, check_runs=[dict(id=i) for i in range(1, 101)])
        ref = {'object': {'sha': 'a'*40}}
        for before, label in (
            ([], 'BRANCH_REF'),
            ([ref], 'CHECK_INVENTORY'),
            ([ref, first], 'CHECK_INVENTORY_PAGE'),
        ):
            for response in (b'<html>body-marker</html>', b'\xffbody-marker', b'[]', b'null'):
                with self.subTest(step=label, response=response):
                    replies = [json.dumps(x).encode() for x in before] + [response]
                    # A body that is not JSON at all is read once more before the guard refuses;
                    # a well-formed body of the wrong shape is refused on the first read.
                    invalid = response in (b'<html>body-marker</html>', b'\xffbody-marker')
                    if invalid:
                        replies = replies + [response] * (submission_branch.READ_ATTEMPTS - 1)
                    opener = Mock()
                    # A real response carries a status and a header map; without them the
                    # read diagnostic could only ever print unknown/other.
                    opener.open.return_value.__enter__ = Mock(side_effect=[
                        Mock(read=Mock(return_value=raw), status=200,
                             headers={'Content-Type': 'text/html; charset=utf-8'})
                        for raw in replies])
                    opener.open.return_value.__exit__ = Mock(return_value=False)
                    sink = io.StringIO()
                    routes, sleep = Mock(), Mock()
                    original = w.pin_inputs
                    with (patch.object(w, 'pin_inputs', side_effect=lambda e: original(e, self.now)),
                          patch('urllib.request.build_opener', return_value=opener),
                          patch.object(submission_branch, 'READ_BACKOFF_SECONDS', 0),
                          redirect_stdout(sink), self.assertRaises(ValueError) as raised):
                        w.admission_guard(lambda: w.source_guard(
                            dict(self.env, GITHUB_TOKEN='credential-marker'), wait=10, sleep=sleep), routes)
                    self.assertEqual(opener.open.call_count, len(replies))
                    routes.assert_not_called()
                    sleep.assert_not_called()
                    refusal = f'APPROVED_BATCH_GUARD_SOURCE_REFUSED reason=SOURCE_{label}_INVALID_JSON_OBJECT\n'
                    if invalid:
                        where = (' status=200 content_type=text/html body_bytes=' + str(len(response)) + '\n')
                        self.assertTrue(sink.getvalue().startswith(
                            'GITHUB_READ_RETRY reason=INVALID_JSON attempt=1 endpoint=/repos/' + w.REPOSITORY +
                            '/'), sink.getvalue())
                        self.assertIn('GITHUB_READ_REFUSED reason=INVALID_JSON endpoint=/repos/' +
                                      w.REPOSITORY + '/', sink.getvalue())
                        self.assertIn(where, sink.getvalue())
                        self.assertNotIn('content_type=other', sink.getvalue())
                        self.assertNotIn('status=unknown', sink.getvalue())
                        self.assertTrue(sink.getvalue().endswith(refusal), sink.getvalue())
                        self.assertNotIn('credential-marker', sink.getvalue())
                    else:
                        self.assertEqual(sink.getvalue(), refusal)
                    self.assertEqual(w.safe_batch_failure('ADMISSION_SOURCE', raised.exception),
                                     'APPROVED_BATCH_FAILURE phase=ADMISSION_SOURCE reason=INVALID_JSON')
                    self.assertIsNone(raised.exception.__cause__)

    def test_issue_dispatch_keeps_main_source_and_writer_fence(self):
        self.guard({'BATCH_CONFIRM':'FILE_APPROVED_ISSUE_BATCH_ONCE'})
        with self.assertRaises(ValueError):self.guard({'BATCH_CONFIRM':'FILE_APPROVED_ISSUE_BATCH_ONCE','TRIAL_OTHER_WRITERS_FENCED':'NO'})
        with self.assertRaises(ValueError):self.guard({'BATCH_CONFIRM':'FILE_APPROVED_ISSUE_BATCH_ONCE','GITHUB_REF':'refs/heads/feature'})

    def test_fork_pr_mirror_rerun_wrong_actor_and_unfenced_refused(self):
        for k,v in [('GITHUB_REPOSITORY','other/fork'),('GITHUB_REPOSITORY_ID','other'),
                    ('GITHUB_EVENT_NAME','pull_request'),('GITHUB_EVENT_NAME','workflow_run'),
                    ('GITHUB_REF','refs/heads/submission/abc'),('GITHUB_RUN_ATTEMPT','2'),
                    ('GITHUB_ACTOR_ID','other'),('GITHUB_TRIGGERING_ACTOR','other'),
                    ('BATCH_CONFIRM','FILE_ONE_APPROVED_CASE'),('TRIAL_OTHER_WRITERS_FENCED','NO')]:
            with self.assertRaises(ValueError):self.guard({k:v})


    def release_guard(self,changes=None,checks=None,head=None,total=None):
        rows=self.checks if checks is None else checks
        def read(path,env):
            if path.startswith('/git/ref/heads/'):return {'object':{'sha':head or 'a'*40}}
            return dict(total_count=len(rows) if total is None else total,check_runs=rows)
        original=w.pin_release_inputs
        with patch.object(w,'pin_release_inputs',side_effect=lambda e:original(e,self.now)):
            env=dict(self.env,BATCH_CONFIRM=w.RELEASE_CONFIRM,RELEASE_CLAIM_SHA256='d'*64)
            env.update(changes or {})
            w.release_source_guard(env,read)

    def test_release_route_new_owner_dispatch_exact_green_source(self):self.release_guard()

    def test_release_route_refuses_wrong_actor_attempt_expiry_and_confirm(self):
        for k,v in [('GITHUB_ACTOR_ID','other'),('GITHUB_TRIGGERING_ACTOR','other'),
                    ('GITHUB_RUN_ATTEMPT','2'),('GITHUB_EVENT_NAME','pull_request'),
                    ('BATCH_CONFIRM','FILE_APPROVED_BATCH_ONCE'),
                    ('SUBMISSION_EXPIRES_AT',self.now.isoformat()),
                    ('SUBMISSION_EXPIRES_AT',(self.now+timedelta(hours=7)).isoformat()),
                    ('RELEASE_CLAIM_SHA256','wrong'),('RELEASE_CLAIM_SHA256','')]:
            with self.assertRaises(ValueError):self.release_guard({k:v})

    def test_release_route_keeps_filing_ref_and_source_pins(self):
        self.release_guard({'GITHUB_REF':'refs/heads/submission/stable-main-20261205'})
        for k,v in [('GITHUB_REF','refs/heads/feature'),('GITHUB_SHA','b'*40)]:
            with self.assertRaises(ValueError):self.release_guard({k:v})

    def test_expiry_mutable_ref_path_and_digest_refused(self):
        for k,v in [('SUBMISSION_EXPIRES_AT',self.now.isoformat()),
                    ('SUBMISSION_EXPIRES_AT',(self.now+timedelta(hours=7)).isoformat()),
                    ('SUBMISSION_EXPIRES_AT','2026-11-21T17:00:00'),
                    ('BATCH_PRIVATE_REF','main'),('BATCH_PRIVATE_PATH','../input.zip.enc'),
                    ('BATCH_PRIVATE_PATH','batches/x/input.zip'),('BATCH_APPROVED_OUTER_SHA256','wrong')]:
            with self.assertRaises(ValueError):self.guard({k:v})

    def test_red_missing_pending_truncated_or_stale_source_refused(self):
        for kwargs in [dict(head='b'*40),dict(checks=self.checks[:-1]),dict(total=101),
                       dict(checks=self.checks+[dict(name='other',status='in_progress',conclusion=None)]),
                       dict(checks=self.checks+[dict(name='other',status='completed',conclusion='failure')])]:
            with self.assertRaises(ValueError):self.guard(**kwargs)

    def test_paginated_source_requires_complete_unique_green_evidence(self):
        rows = [dict(id=i+1, name='batch-source', status='completed', conclusion='failure')
                for i in range(100)]
        extra = [dict(row, id=i+101) for i,row in enumerate(self.checks)]
        def check(page_two, total=None, second_total=None):
            total = 100+len(extra) if total is None else total
            def read(path, env):
                if path.startswith('/git/ref/'): return {'object': {'sha': 'a'*40}}
                if path.endswith('&page=2'):
                    return dict(total_count=total if second_total is None else second_total, check_runs=page_two)
                self.assertTrue(path.endswith('?per_page=100'))
                return dict(total_count=total, check_runs=rows)
            original=w.pin_inputs
            with patch.object(w,'pin_inputs',side_effect=lambda e:original(e,self.now)):
                w.source_guard(self.env,read)
        check(extra)
        with self.assertRaises(ValueError): check(extra[:-1])
        with self.assertRaises(ValueError): check(extra, second_total=101)
        with self.assertRaises(ValueError): check(extra, total=1001)
        with self.assertRaises(ValueError): check([dict(extra[0], id=1), *extra[1:]])
        with self.assertRaises(ValueError): check([dict(extra[0], conclusion='failure'), *extra[1:]])

    def test_single_page_source_refuses_duplicate_or_malformed_ids(self):
        for value in (self.checks[0]['id'], None, True, 0, -1, '500'):
            # Require uniqueness before excluding the current workflow's rows.
            rows = self.checks + [dict(id=value, name='batch-source',
                                       status='completed', conclusion='success')]
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'checks incomplete'):
                self.guard(checks=rows)
        self.guard(checks=self.checks + [dict(id=500, name='batch-source',
                                             status='in_progress', conclusion=None)])

    def test_packaging_rows_do_not_close_the_batch_lane(self):
        # Packaging is dispatched on main, so its row lands on the head this lane files
        # from; a failed or running packaging attempt is not source evidence (#1220).
        self.guard(checks=self.checks + [dict(id=600, name='package',
                                             status='completed', conclusion='failure')])
        self.guard(checks=self.checks + [dict(id=601, name='package',
                                             status='in_progress', conclusion=None)])

    def test_running_own_checks_do_not_deadlock(self):
        self.guard(checks=self.checks+[dict(id=i,name=n,status='in_progress',conclusion=None)
                                      for i,n in enumerate(('batch-source','submit-batch'),500)])

    def test_default_off_main_only_workflow_shared_writer_and_encrypted_cleanup(self):
        # Text checks avoid an unpinned YAML test dependency.
        text=(Path(__file__).resolve().parents[1]/'.github/workflows/approved-case-batch.yml').read_text()
        for marker in ("vars.APPROVED_BATCH_ROUTE_ENABLED == 'APPROVED_BATCH_V1'",
                       "github.ref == 'refs/heads/main'",'github.run_attempt == 1',
                       'group: live-emulator-e2e','cancel-in-progress: false','environment: submission-no-review',
                       'approved_batch_worker.py --source-only','approved_batch_worker.py',
                       'up-bounded','if: always()','approved-case-batch-evidence.tgz.enc',
                       'rm -rf /tmp/approved-case-batch','shred -u /tmp/approved-case-batch-evidence.tgz'):
            self.assertIn(marker,text)
        for refused in ('pull_request:','workflow_run:','original_sha256:','json_sha256:','outgoing_sha256:'):
            self.assertNotIn(refused,text)
        self.assertEqual(text.count('workflow_dispatch:'),1)
        # The submit job restores the same read-only dependency cache as api-bridge.yml, never a cold online resolve.
        self.assertNotIn('cache: gradle',text)
        self.assertEqual(text.count('uses: actions/cache/restore@55cc8345863c7cc4c66a329aec7e433d2d1c52a9'),1)
        self.assertNotIn('actions/cache/save',text)
        self.assertIn('sh scripts/gradle_bridge_compile.sh',text)
        helper=(Path(__file__).resolve().parent/'gradle_bridge_compile.sh').read_text()
        self.assertIn('--dependency-verification strict',helper)
        self.assertLess(helper.index('--offline'),helper.index('online attempt'))
        self.assertNotIn('--dependency-verification off',helper)
        self.assertNotIn('--refresh-dependencies',helper)
        self.assertIn('tasks="${*:-writeBatchBridgeClasspath}"',helper)
        api=(Path(__file__).resolve().parents[1]/'.github/workflows/api-bridge.yml').read_text()
        self.assertIn('sh scripts/gradle_bridge_compile.sh --info test writeBatchBridgeClasspath',api)
        self.assertNotIn('sh gradlew',api)
        self.assertIn("-bridge-modules-v1-${{ hashFiles('api-bridge/*.gradle.kts', 'api-bridge/gradle/verification-metadata.xml', 'gradle/wrapper/**') }}",text)


class PreflightTest(unittest.TestCase):
    def test_preflight_refuses_an_unreadable_package_before_any_bridge_or_vpn(self):
        # The refusal this guards: a package the lane cannot read used to die in
        # PACKAGE/validate only after the bridge was up and the VPN was established.
        import contextlib, io, subprocess, tempfile, fetch_live_batch
        env=dict(APPROVED_BATCH_ROUTE_ENABLED='APPROVED_BATCH_V1',
                 BATCH_CONFIRM='FILE_APPROVED_REPORT_BATCH_ONCE', TRIAL_DATA_KEY='synthetic-key')
        seen={}
        def guard(e, wait=None): seen['guard']=True
        def stage(path, env=None, encrypted_only=False): Path(path).write_bytes(b'enc')
        def run(cmd, **kw):
            Path(cmd[cmd.index('-out')+1]).write_bytes(b'zip')
        def validate_package(root, e):
            seen['validated']=True
            raise w.InvalidBatch('batch ZIP inventory refused')
        def bridge(e): raise AssertionError('preflight must not take a bridge identity')
        fake=type('S',(),{'run':staticmethod(run),'DEVNULL':-3,
                          'CalledProcessError':subprocess.CalledProcessError,
                          'TimeoutExpired':subprocess.TimeoutExpired})
        with contextlib.redirect_stdout(io.StringIO()) as out:
            with patch.object(w,'source_guard',guard), patch.object(w,'validate_package',validate_package), \
                 patch.object(w,'subprocess',fake), patch.object(fetch_live_batch,'stage',stage), \
                 patch.object(w,'take_bridge_identity',bridge):
                self.assertEqual(w.preflight_package(env),1)
        text=out.getvalue()
        self.assertIn('APPROVED_BATCH_FAILURE phase=PACKAGE reason=VALIDATION',text)
        self.assertIn('APPROVED_BATCH_STOPPED_RECONCILE_NO_REPLAY',text)
        self.assertTrue(seen.get('validated'))
        self.assertEqual(list(Path(tempfile.gettempdir()).glob(w.PREFLIGHT_PREFIX + '*')), [])

    def test_preflight_passes_a_package_the_lane_can_read(self):
        import contextlib, io, subprocess, tempfile, fetch_live_batch
        env=dict(APPROVED_BATCH_ROUTE_ENABLED='APPROVED_BATCH_V1',
                 BATCH_CONFIRM='FILE_APPROVED_REPORT_BATCH_ONCE', TRIAL_DATA_KEY='synthetic-key')
        def stage(path, env=None, encrypted_only=False): Path(path).write_bytes(b'enc')
        def run(cmd, **kw): Path(cmd[cmd.index('-out')+1]).write_bytes(b'zip')
        fake=type('S',(),{'run':staticmethod(run),'DEVNULL':-3,
                          'CalledProcessError':subprocess.CalledProcessError,
                          'TimeoutExpired':subprocess.TimeoutExpired})
        with contextlib.redirect_stdout(io.StringIO()) as out:
            with patch.object(w,'source_guard',lambda e, wait=None: None), \
                 patch.object(w,'validate_package',lambda root, e: None), \
                 patch.object(w,'subprocess',fake), patch.object(fetch_live_batch,'stage',stage):
                self.assertEqual(w.preflight_package(env),0)
        self.assertIn('APPROVED_BATCH_PREFLIGHT_OK',out.getvalue())
        self.assertEqual(list(Path(tempfile.gettempdir()).glob(w.PREFLIGHT_PREFIX + '*')), [])


class WorkerTest(unittest.TestCase):
    def test_identity_is_handed_only_to_bridge_removed_before_other_subprocesses(self):
        import contextlib, io
        canary='synthetic-private-identity-canary'
        env=dict(PATH='/synthetic/bin',JAVA_HOME='/synthetic/java',REPORTER_ID_NUMBER=canary,
                 REPORTER_EMAIL=canary,J106_APP_PASSWORD=canary,TRIAL_DATA_KEY='synthetic-key',
                 BATCH_PRIVATE_CONTENTS_TOKEN='synthetic-token',GITHUB_TOKEN='synthetic-github')
        public=io.StringIO()
        with contextlib.redirect_stdout(public),contextlib.redirect_stderr(public):
            child=w.take_bridge_identity(env)
        for key in ('REPORTER_ID_NUMBER','REPORTER_EMAIL','J106_APP_PASSWORD'):
            self.assertEqual(child[key],canary);self.assertNotIn(key,env)
        for key in ('TRIAL_DATA_KEY','BATCH_PRIVATE_CONTENTS_TOKEN','GITHUB_TOKEN'):
            self.assertNotIn(key,child)
        self.assertNotIn(canary,public.getvalue())
        source=Path(w.__file__).read_text()
        self.assertLess(source.index('child = take_bridge_identity(env)'),source.index("subprocess.run(['openssl'"))
        self.assertLess(source.index('child = take_bridge_identity(env)'),source.index('snapshots = history_snapshot('))
        self.assertNotIn("'REPORTER_ID_NUMBER'",source)
        bridge=(Path(__file__).resolve().parents[1]/'app/src/test/java/io/github/reihlinstinct/reporter/municipal/ApprovedCaseBatchBridge.kt').read_text()
        self.assertNotIn('response.body',bridge)  # An echo cannot put reporter identity into diagnostics.
        workflow=(Path(__file__).resolve().parents[1]/'.github/workflows/approved-case-batch.yml').read_text()
        self.assertEqual(workflow.count('REPORTER_ID_NUMBER:'),1)
        self.assertEqual(workflow.count('secrets.REPORTER_ID_NUMBER'),1)
        self.assertNotIn('set -x',workflow)
        upload=workflow.split('uses: actions/upload-artifact@',1)[1]
        self.assertIn('path: /tmp/approved-case-batch-evidence.tgz.enc',upload)
        self.assertNotIn('path: /tmp/approved-case-batch\n',upload)

    def test_release_confirm_uses_release_guard_in_submit_path(self):
        env={'APPROVED_BATCH_ROUTE_ENABLED':'APPROVED_BATCH_V1','BATCH_CONFIRM':w.RELEASE_CONFIRM}
        with patch.object(w.sys,'argv',['worker']), patch.dict(w.os.environ,env,clear=True), \
             patch.object(w,'source_guard') as filing, patch.object(w,'release_source_guard') as release, \
             patch.object(w,'release_held_claim') as lift, patch.object(w,'take_bridge_identity') as bridge:
            self.assertEqual(w.main(),0)
            release.assert_called_once();filing.assert_not_called()
            lift.assert_called_once();bridge.assert_not_called()

    def test_filing_confirm_still_uses_filing_guard(self):
        env={'APPROVED_BATCH_ROUTE_ENABLED':'APPROVED_BATCH_V1','BATCH_CONFIRM':'FILE_APPROVED_REPORT_BATCH_ONCE'}
        with patch.object(w.sys,'argv',['worker']), patch.dict(w.os.environ,env,clear=True), \
             patch.object(w,'source_guard',side_effect=ValueError('stop')) as filing, \
             patch.object(w,'release_source_guard') as release, patch.object(w,'release_held_claim') as lift:
            self.assertEqual(w.main(),1)
            filing.assert_called_once();release.assert_not_called();lift.assert_not_called()

    def test_inactive_main_refuses_before_private_staging_or_any_transport(self):
        with patch.object(w.sys,'argv',['worker']), patch.dict(w.os.environ,{},clear=True), \
             patch.object(w,'source_guard') as guard, patch.object(w,'history_snapshot') as snapshot:
            self.assertEqual(w.main(),1)
            guard.assert_not_called();snapshot.assert_not_called()

    def test_refusal_logs_only_stage_token_and_exception_class(self):
        import io, contextlib
        out=io.StringIO()
        with patch.object(w.sys,'argv',['worker']), patch.dict(w.os.environ,{},clear=True), contextlib.redirect_stdout(out):
            self.assertEqual(w.main(),1)
        text=out.getvalue()
        self.assertIn('APPROVED_BATCH_STAGE stage=start error=',text)
        self.assertIn('APPROVED_BATCH_STOPPED_RECONCILE_NO_REPLAY',text)
        self.assertNotIn('batch route not activated',text)

    def test_stage_label_moves_past_guard_through_bridge_and_execution(self):
        source=Path(w.__file__).read_text()
        order=["stage_name = 'guard'\n        guard()","stage_name = 'bridge'","from live_batch_hybrid import BridgeAdapter",
               "stage_name = 'execute'","run_general_preserving_receipts(root"]
        positions=[source.index(item) for item in order[:-1]]+[source.rindex(order[-1])]
        self.assertEqual(positions,sorted(positions))
        # The label must not still read 'guard' when the bridge or execution can fail.
        after_guard=source.split("stage_name = 'guard'",1)[1].split('except BaseException as error:',1)[0]
        self.assertNotIn("stage_name = 'guard'",after_guard)

    def test_private_git_fetch_has_fixed_url_no_checkout_no_inherited_secrets(self):
        import tempfile, io, json
        env=dict(PATH='/synthetic/bin',BATCH_PRIVATE_CONTENTS_TOKEN='synthetic-token',UNRELATED_SECRET='do-not-inherit')
        tree=dict(truncated=False, tree=[dict(path='reports/synthetic/report.json', mode='100644',type='blob',sha='c'*40,size=100),
                                       dict(path='reports/synthetic/old.jpg',mode='100644',type='blob',sha='d'*40,size=25000000)])
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(w.subprocess,'run') as execute, patch.object(w.urllib.request,'build_opener') as opener:
            opener.return_value.open.side_effect=lambda *a,**k:io.BytesIO(json.dumps(tree).encode())
            result=w.history_snapshot(Path(directory),env,['a'*40,'b'*40],{})
            self.assertEqual(len(result),2)
            self.assertEqual(execute.call_count,2)
            command=execute.call_args_list[1].args[0]
            self.assertEqual(command[-1],'https://github.com/reihlinstinct/parking-reports.git')
            self.assertEqual(execute.call_args_list[1].kwargs['input'],('c'*40+'\n').encode())
            self.assertNotIn('checkout',command)
            child=execute.call_args_list[1].kwargs['env']
            self.assertNotIn('UNRELATED_SECRET',child)
            self.assertNotIn('synthetic-token',' '.join(command))
            self.assertEqual(child['GIT_CONFIG_VALUE_1'],'false')
            self.assertEqual(child['GIT_CONFIG_VALUE_2'],'')
            self.assertEqual(child['GIT_TERMINAL_PROMPT'],'0')



class NestedHistoryFetchTest(unittest.TestCase):
    def test_issue_second_pass_fetches_nested_only_with_bounds(self):
        import tempfile, io, json
        sha='a'*64
        env=dict(PATH='/synthetic/bin',BATCH_PRIVATE_CONTENTS_TOKEN='synthetic-token',
                 BATCH_CONFIRM='FILE_APPROVED_ISSUE_BATCH_ONCE')
        def row(path, oid, size=10):
            return dict(path=path,mode='100644',type='blob',sha=oid*40,size=size)
        rows=[row('reports/synthetic/report.json','c'),
              row('reports/synthetic/originals/photo-1.jpg','d'),
              row('reports/synthetic/photos/approved-1.jpg','e'),
              row('reports/other/photos/approved-1.jpg','f')]
        def run(size=10):
            rows[2]['size']=size
            with tempfile.TemporaryDirectory() as directory, patch.object(w.subprocess,'run') as execute, \
                 patch.object(w.urllib.request,'build_opener') as opener, \
                 patch.object(w.Snapshot,'read',return_value=json.dumps(dict(photo_sha256=sha)).encode()):
                opener.return_value.open.side_effect=lambda *a,**k:io.BytesIO(json.dumps(dict(truncated=False,tree=rows)).encode())
                w.history_snapshot(Path(directory),env,['1'*40,'2'*40],{sha:'d'*40})
                fetched=execute.call_args_list[-1].kwargs['input'].decode().splitlines()
                self.assertEqual(fetched,['e'*40])
                self.assertNotIn('f'*40,fetched)
        run()
        with self.assertRaisesRegex(ValueError,'historical object refused'):run(25*1024*1024+1)
        with patch('approved_batch_history.MAX_TOTAL',15), self.assertRaisesRegex(ValueError,'history capacity refused'):run()



class ReceiptPreservationTest(unittest.TestCase):
    """Worker-level: completed receipts persist in result.json.enc even when a later case stops."""

    def decrypt(self, blob, password):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
        from cryptography.hazmat.primitives import hashes
        self.assertEqual(blob[:13], b'api-trial-v1\x00')
        salt, nonce, body = blob[13:29], blob[29:41], blob[41:]
        key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt,
                         iterations=200000).derive(password)
        import json as js
        return js.loads(AESGCM(key).decrypt(nonce, body, b'api-trial-record-v1'))

    def test_completed_receipts_survive_an_uncertain_later_case(self):
        import tempfile
        from pathlib import Path
        import test_approved_report_batch as tb
        password = b'synthetic-password-16'
        ports = tb.Ports(fail_create_at=2)  # case 1 completes; case 2 create is uncertain
        items = [tb.case(1, '1280', 2)[0], tb.case(2, '1072', 1)[0]]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaises(ValueError):
                w.run_general_preserving_receipts(root, items, ports, ports.claim,
                                                  ports.reconcile, ports.guard, 'synthetic-run', password)
            # The exception propagates, which is what makes main() print the fixed stop line.
            receipt = self.decrypt((root/'result.json.enc').read_bytes(), password)
        reports = receipt['reports']
        self.assertEqual(len(reports), 1)  # exactly the completed case, never the uncertain one
        self.assertEqual(reports[0]['state'], 'complete')
        self.assertEqual(reports[0]['manifest']['report']['reportId'], 'case1')
        self.assertTrue(all(r['state'] != 'complete' for r in ports.saved[tb.case(2, '1072', 1)[0]['originals'][0]['sha256']]))


class HistoryReadinessTest(unittest.TestCase):
    def test_private_fence_tree_refuses_truncation_before_comparison(self):
        import io,json
        tree=dict(truncated=True,tree=[dict(path='synthetic',mode='100644',type='blob',sha='a'*40)])
        with patch.object(w,'private_heads',return_value=['b'*40,'c'*40]), patch.object(w.urllib.request,'build_opener') as opener:
            opener.return_value.open.side_effect=lambda *a,**k:io.BytesIO(json.dumps(tree).encode())
            with self.assertRaisesRegex(ValueError,'history metadata refused'):
                w.private_trees(dict(BATCH_PRIVATE_CONTENTS_TOKEN='synthetic'))

    def parse(self, raw):
        import contextlib,io
        out=io.StringIO()
        with contextlib.redirect_stdout(out):result=w.bounded_history_tree(raw)
        return result,out.getvalue()

    def test_exact_entry_and_byte_boundaries_and_count_only_visibility(self):
        import json
        raw=json.dumps(dict(truncated=False,tree=[{}]*50000)).encode()
        result,log=self.parse(raw)
        self.assertEqual(len(result['tree']),50000)
        self.assertIn('entries=50000',log)
        small=json.dumps(dict(truncated=False,tree=[dict(path='synthetic-private-path-canary')])).encode()
        padded=small+b' '*(8*1024*1024-len(small))
        self.assertEqual(len(self.parse(padded)[0]['tree']),1)
        self.assertNotIn('synthetic-private-path-canary',self.parse(small)[1])
        self.assertIn('maxBytes=8388608 maxEntries=50000',log)
        with self.assertRaises(ValueError):self.parse(padded+b' ')

    def test_truncated_empty_wrong_shape_and_over_entry_limit_refuse(self):
        import json
        for tree in [dict(truncated=True,tree=[{}]),dict(truncated=False,tree=[]),
                     dict(truncated=False,tree=[{}]*50001),dict(truncated=False,tree={}),[],{}]:
            with self.subTest(shape=type(tree).__name__),self.assertRaises(ValueError):self.parse(json.dumps(tree).encode())

    def test_refusals_emit_only_fixed_identifier_free_reason_tokens(self):
        import contextlib, io, json
        canary='private-path-identity-canary'
        cases=[(b' '*(8*1024*1024+1),'BYTE_LIMIT'),
               (json.dumps(dict(truncated=True,tree=[dict(path=canary)])).encode(),'TRUNCATED'),
               (json.dumps(dict(truncated=False,tree=[{}]*50001)).encode(),'ENTRY_LIMIT'),
               (json.dumps(dict(truncated=False,tree=[])).encode(),'EMPTY_TREE'),
               (json.dumps(dict(truncated=False,tree=canary)).encode(),'INVALID_SHAPE'),
               (('{'+canary).encode(),'INVALID_JSON')]
        for raw,token in cases:
            out=io.StringIO()
            with self.subTest(reason=token),contextlib.redirect_stdout(out),self.assertRaises(ValueError) as error:
                w.bounded_history_tree(raw)
            self.assertEqual(out.getvalue(),'APPROVED_BATCH_HISTORY_REFUSED reason='+token+'\n')
            self.assertNotIn(canary,str(error.exception))
            self.assertNotIn(canary,out.getvalue())

    def test_decoder_recursion_failure_is_constant_and_runtime_independent(self):
        import contextlib, io
        canary='private-path-identity-canary'
        out=io.StringIO()
        with patch.object(w.json,'loads',side_effect=RecursionError(canary)),contextlib.redirect_stdout(out),self.assertRaises(ValueError) as error:
            w.bounded_history_tree(b'{}')
        self.assertEqual(out.getvalue(),'APPROVED_BATCH_HISTORY_REFUSED reason=INVALID_JSON\n')
        self.assertNotIn(canary,str(error.exception))
        self.assertNotIn(canary,out.getvalue())

    def test_actual_deep_json_refuses_without_assuming_python_decoder_depth(self):
        import contextlib, io
        raw=b'['*2000+b'"private-depth-canary"'+b']'*2000
        out=io.StringIO()
        with contextlib.redirect_stdout(out),self.assertRaises(ValueError) as error:
            w.bounded_history_tree(raw)
        # Python decoder recursion limits differ by version. If decoding succeeds,
        # the root list is still invalid; either route must refuse without input.
        self.assertIn(out.getvalue(),['APPROVED_BATCH_HISTORY_REFUSED reason=INVALID_JSON\n',
                                     'APPROVED_BATCH_HISTORY_REFUSED reason=INVALID_SHAPE\n'])
        self.assertNotIn('private-depth-canary',str(error.exception))



class AdmissionGuardDiagnosticsTest(unittest.TestCase):
    def test_pending_source_is_identified_without_routes_or_retry(self):
        import contextlib, io
        from unittest.mock import Mock
        error = w.diagnostics.SourcePending('synthetic secret must not appear')
        error.token, error.detail = 'CHECKS_PENDING', 'pending=1 names=gate'
        source, routes = Mock(side_effect=error), Mock()
        output = io.StringIO()
        with contextlib.redirect_stdout(output), self.assertRaises(w.diagnostics.SourcePending):
            w.admission_guard(source, routes)
        self.assertEqual(output.getvalue(), 'APPROVED_BATCH_GUARD_SOURCE_REFUSED reason=CHECKS_PENDING pending=1 names=gate\n')
        source.assert_called_once_with(); routes.assert_not_called()

    def test_route_exception_is_private_and_propagates_without_retry(self):
        import contextlib, io
        from unittest.mock import Mock
        source, routes = Mock(), Mock(side_effect=RuntimeError('synthetic transport secret'))
        output = io.StringIO()
        with contextlib.redirect_stdout(output), self.assertRaises(RuntimeError):
            w.admission_guard(source, routes)
        self.assertEqual(output.getvalue(), 'APPROVED_BATCH_GUARD_ROUTE_REFUSED reason=ROUTE_CHECK_FAILED\n')
        source.assert_called_once_with(); routes.assert_called_once_with()

    def test_success_keeps_both_checks_and_no_output(self):
        import contextlib, io
        from unittest.mock import Mock
        source, routes = Mock(), Mock()
        output = io.StringIO()
        with contextlib.redirect_stdout(output): w.admission_guard(source, routes)
        self.assertEqual(output.getvalue(), '')
        source.assert_called_once_with(); routes.assert_called_once_with()


class SharedWorkerIntegrationTest(unittest.TestCase):
    def test_worker_passes_validated_groups_through_staging_and_execution(self):
        source=Path(w.__file__).read_text()
        self.assertIn('manifests, outgoing, trials, photo_oids, groups = general_batch.validate_batch_package', source)
        self.assertIn('general_batch.stage_photos(root, manifests, outgoing, groups=groups)', source)
        self.assertIn("reconcile_current, guard, env['GITHUB_RUN_ID'], password, groups=groups)", source)
        workflow=(Path(w.__file__).resolve().parents[1]/'.github/workflows/api-bridge.yml').read_text()
        self.assertIn("'scripts/shared_original_claim.py'", workflow)

    def test_worker_preserves_first_shared_receipt_and_uncertain_second(self):
        import tempfile
        import test_approved_report_batch as tb
        import approved_report_batch as batch
        password=b'synthetic-test-password'
        ports=tb.Ports(fail_create_at=2)
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                w.run_general_preserving_receipts(Path(directory), [c[0] for c in tb.shared_batch()], ports, ports.claim,
                    ports.reconcile, ports.guard, 'synthetic-run', password, groups=tb.shared_groups())
            receipt=ReceiptPreservationTest().decrypt((Path(directory)/'result.json.enc').read_bytes(),password)
        self.assertEqual(len(receipt['reports']),1)
        self.assertEqual(receipt['reports'][0]['state'],'complete')
        aggregate=ports.saved[tb.SHARED_SHA][-1]
        self.assertEqual(aggregate['cases'][tb.shared_batch()[0][0]['report']['reportId']]['state'],'complete')
        self.assertEqual(aggregate['cases'][tb.shared_batch()[1][0]['report']['reportId']]['state'],'creating')

class SafeFailureTest(unittest.TestCase):
    def test_closed_phase_and_reason_never_echo_private_error_content(self):
        import urllib.error, subprocess
        canary='private-canary@example.invalid/secret-token'
        errors=[(ValueError(canary),'VALIDATION'),(RuntimeError(canary),'INTERNAL'),
                (OSError(canary),'LOCAL_IO'),(TimeoutError(canary),'TIMEOUT'),
                (urllib.error.URLError(canary),'TRANSPORT'),
                (subprocess.CalledProcessError(1,[canary],output=canary),'SUBPROCESS'),
                (urllib.error.HTTPError(canary,403,canary,{},None),'HTTP_403')]
        for phase in sorted(w.BATCH_PHASES):
            for error,reason in errors:
                result=w.safe_batch_failure(phase,error)
                self.assertEqual(result,'APPROVED_BATCH_FAILURE phase='+phase+' reason='+reason)
                self.assertNotIn(canary,result)
        self.assertEqual(w.safe_batch_failure(canary,ValueError(canary)),
                         'APPROVED_BATCH_FAILURE phase=INPUTS reason=VALIDATION')

    def test_history_reasons_are_fixed_and_only_used_in_history_phases(self):
        from approved_batch_history import HistoryRefusal, HistoryReason
        marker = 'private-history-canary@example.invalid'
        for reason in HistoryReason:
            with self.subTest(reason=reason):
                error = HistoryRefusal(reason, marker)
                self.assertEqual(w.safe_batch_failure('HISTORY_RECONCILE', error),
                                 'APPROVED_BATCH_FAILURE phase=HISTORY_RECONCILE reason='+reason.value)
                self.assertEqual(w.safe_batch_failure('FETCH', error),
                                 'APPROVED_BATCH_FAILURE phase=FETCH reason=VALIDATION')
        invalid = HistoryRefusal(marker, marker)
        self.assertEqual(w.safe_batch_failure('HISTORY_RECONCILE', invalid),
                         'APPROVED_BATCH_FAILURE phase=HISTORY_RECONCILE reason=VALIDATION')

    def test_bridge_phases_are_derived_only_from_typed_controller_failures(self):
        from live_batch_hybrid import BridgeAdapter, BridgeLoginFailure, BridgePrepareFailure
        from live_batch_input import InvalidBatch

        canary = 'SYNTHETIC_BRIDGE_DETAIL_MUST_NOT_REACH_PUBLIC_OUTPUT'
        for fault, expected_type, expected_calls, phase in (
            ('prepare', BridgePrepareFailure, ['prepare'], 'BRIDGE_PREPARE'),
            ('login', BridgeLoginFailure, ['prepare', 'prepare', 'login'], 'BRIDGE_LOGIN'),
            ('create', InvalidBatch, ['prepare', 'prepare', 'login', 'create'], 'CONTROLLER'),
        ):
            with self.subTest(fault=fault):
                adapter = object.__new__(BridgeAdapter)
                calls = []

                def request(operation, **payload):
                    calls.append(operation)
                    if operation == fault:
                        raise InvalidBatch(canary)
                    return {'success': True}

                adapter.request = request
                with self.assertRaises(expected_type) as caught:
                    adapter.preflight([{'synthetic': canary}, {}])
                    if fault == 'create':
                        adapter.create({})
                self.assertIs(type(caught.exception), expected_type)
                self.assertEqual(calls, expected_calls)
                result = w.safe_batch_failure('CONTROLLER', caught.exception)
                self.assertEqual(result, 'APPROVED_BATCH_FAILURE phase=' + phase + ' reason=VALIDATION')
                self.assertNotIn(canary, result)
                if fault != 'create':
                    self.assertNotIn(canary, str(caught.exception))
                    self.assertEqual(w.safe_batch_failure(phase, InvalidBatch(canary)),
                                     'APPROVED_BATCH_FAILURE phase=INPUTS reason=VALIDATION')
                    self.assertEqual(w.safe_batch_failure('BRIDGE_SETUP', caught.exception),
                                     'APPROVED_BATCH_FAILURE phase=BRIDGE_SETUP reason=VALIDATION')

    def test_fetch_structured_reason_revalidated_and_content_free(self):
        from fetch_live_batch import BatchFetchFailure
        for value in ['HTTP_403','HTTP_599','TIMEOUT','TRANSPORT','LOCAL_IO','VALIDATION','REDIRECT','DIGEST','SIZE','INTERNAL']:
            error=BatchFetchFailure(value)
            self.assertTrue(w.safe_batch_failure('FETCH',error).endswith('reason='+value))
        error=BatchFetchFailure('HTTP_403');error.reason='private-token@example.invalid'
        self.assertTrue(w.safe_batch_failure('FETCH',error).endswith('reason=INTERNAL'))
        self.assertEqual(str(error),'private batch staging failed')

    def test_http_status_is_bounded_and_not_coerced(self):
        import urllib.error
        for code in ['403',True,299,600]:
            error=urllib.error.HTTPError('https://example.invalid',code,'private',{},None)
            self.assertTrue(w.safe_batch_failure('FETCH',error).endswith('reason=INTERNAL'))

    def test_main_fetch_failure_reports_phase_before_any_bridge_or_claim(self):
        import contextlib,io,tempfile,fetch_live_batch
        public=io.StringIO()
        previous_umask=w.os.umask(0o077);self.addCleanup(w.os.umask,previous_umask)
        with tempfile.TemporaryDirectory() as directory:
            real_path=Path
            def path(value):
                return real_path(directory)/'root' if str(value)=='/tmp/approved-case-batch' else real_path(value)
            with patch.object(w,'Path',side_effect=path),patch.object(w.sys,'argv',['worker']), \
                 patch.dict(w.os.environ,{'APPROVED_BATCH_ROUTE_ENABLED':'APPROVED_BATCH_V1',
                    'BATCH_PRIVATE_REF':'b'*40,'BATCH_PRIVATE_PATH':'batches/synthetic/input.zip.enc',
                    'BATCH_APPROVED_OUTER_SHA256':'c'*64,'PRIVATE_LOOKUP_READ_TOKEN':'synthetic'}), \
                 patch.object(w,'source_guard'),patch.object(w,'take_bridge_identity',return_value={}), \
                 patch.object(fetch_live_batch.urllib.request,'build_opener') as factory, \
                 patch.object(w,'PrivateTrialClaim') as claim,contextlib.redirect_stdout(public):
                factory.return_value.open.side_effect=__import__('urllib.error',fromlist=['HTTPError']).HTTPError(
                    'https://example.invalid/private-token',403,'private-body',{},None)
                result=w.main()
                factory.return_value.open.assert_called_once()
            self.assertEqual(result,1);claim.assert_not_called()
        self.assertIn('APPROVED_BATCH_FAILURE phase=FETCH reason=HTTP_403',public.getvalue())
        self.assertNotIn('example.invalid',public.getvalue())
        self.assertNotIn('private-body',public.getvalue())

if __name__=='__main__':unittest.main()
