import io
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
import sys
import unittest
from datetime import datetime, timezone
NOW = datetime(2026, 11, 23, 12, tzinfo=timezone.utc)
sys.path.insert(0,str(Path(__file__).resolve().parent))
import case_readonly as r

class Fake:
    def __init__(self, replies): self.replies=list(replies);self.calls=[]
    def open(self,request,timeout):
        self.calls.append(request);assert timeout==45
        v=self.replies.pop(0)
        return io.BytesIO(v if isinstance(v,bytes) else json.dumps(v).encode())
class ReadOnly(unittest.TestCase):
    # Conventional invented fixture, never read from reporter secrets or records.
    env=dict(REPORTER_ID_NUMBER='123456782',J106_SUBSCRIPTION_KEY='key',J106_APP_USERNAME='user',J106_APP_PASSWORD='password', READ_DAY='2026-11-23', READ_EXPIRES_AT='2026-11-23T18:00:00+02:00')
    def read(self, env, opener, clock=None):
        return r.run(env, opener, clock=clock or (lambda: NOW))
    def fake(self,cases):return Fake([dict(Success=True,Token='private/token'),dict(is_success=True,incidents=cases)])
    def test_one_login_one_get_returns_own_day_records_for_private_matching(self):
        x=self.fake([dict(description='synthetic record A',case_number='TEST-A',createdon='2026-11-23T12:00:00'),dict(description='synthetic record B',createdon='2026-11-23T13:00:00')]);got=self.read(self.env,x)
        self.assertEqual(len(got['day_records']),2);self.assertEqual(got['total_records'],2)
        self.assertEqual([c.method for c in x.calls],['POST','GET']);self.assertTrue(x.calls[0].full_url.endswith('/Login'));self.assertIn('/GetContactCases/private%2Ftoken/100000000/123456782?from=2026-11-23&caseType=2',x.calls[1].full_url)
    def test_explicit_current_day_is_reusable_without_source_changes(self):
        now=datetime(2026,11,25,8,tzinfo=timezone.utc)
        env=dict(self.env,READ_DAY='2026-11-25',READ_EXPIRES_AT='2026-11-25T12:00:00+02:00')
        transport=self.fake([dict(createdon='2026-11-25T10:00:00+02:00'),dict(createdon='2026-11-23T10:00:00+02:00')])
        got=self.read(env,transport,clock=lambda:now)
        self.assertEqual(got['date'],'2026-11-25')
        self.assertEqual(got['day_records'],[dict(createdon='2026-11-25T10:00:00+02:00')])
        self.assertIn('?from=2026-11-25&caseType=2',transport.calls[1].full_url)
    def test_history_window_reads_from_start_and_keeps_only_window_records(self):
        env=dict(self.env,READ_FROM='2026-11-20')
        x=self.fake([dict(createdon='2026-11-19T10:00:00+02:00',m='old'),dict(createdon='2026-11-20T10:00:00+02:00',m='a'),dict(createdon='2026-11-23T09:00:00+02:00',m='b')])
        got=self.read(env,x)
        self.assertEqual([c['m'] for c in got['day_records']],['a','b']);self.assertEqual(got['from'],'2026-11-20')
        self.assertEqual([c.method for c in x.calls],['POST','GET']);self.assertIn('?from=2026-11-20&caseType=2',x.calls[1].full_url)
    def test_history_window_bounds_refuse_before_login(self):
        for bad in ('2026-11-24','2026-08-24','2026-11-2','x',''):
            x=self.fake([])
            with self.assertRaises(r.ReadFailure):self.read(dict(self.env,READ_FROM=bad),x)
            self.assertEqual(x.calls,[],bad)
        ok=self.read(dict(self.env,READ_FROM='2026-08-25'),self.fake([]))
        self.assertEqual(ok['from'],'2026-08-25')
    def test_future_dated_records_are_dropped_locally_and_never_staged(self):
        env=dict(self.env,READ_FROM='2026-11-20')
        got=self.read(env,self.fake([dict(createdon='2026-11-24T00:00:01+02:00',m='future'),dict(createdon='2027-01-01T10:00:00+02:00',m='far'),dict(createdon='2026-11-21T10:00:00+02:00',m='ok')]))
        self.assertEqual([c['m'] for c in got['day_records']],['ok']);self.assertEqual(got['excluded_records'],2)
    def test_result_keeps_existing_keys_and_adds_from_and_exclusion_counts(self):
        got=self.read(self.env,self.fake([]))
        self.assertEqual(set(got),{'date','from','day_records','total_records','excluded_records',
            'excluded_malformed_timestamps','excluded_ambiguous_timezone','excluded_outside_authorized_day'})
        self.assertEqual((got['excluded_malformed_timestamps'],got['excluded_ambiguous_timezone'],got['excluded_outside_authorized_day']),(0,0,0))
    def test_no_read_from_keeps_single_day(self):
        self.assertEqual(self.read(self.env,self.fake([]))['from'],'2026-11-23')
    def test_missing_wrong_future_past_and_overlong_scope_refuse_before_login(self):
        bad=[{},dict(READ_DAY='2026-11-24'),dict(READ_DAY='2026-11-22'),
             dict(READ_DAY='2026-11-23junk'),dict(READ_EXPIRES_AT='2026-11-23T12:00:00'),
             dict(READ_EXPIRES_AT='2026-11-23T12:00:00Z'),
             dict(READ_EXPIRES_AT='2026-11-24T12:00:00Z'),dict(READ_EXPIRES_AT='2026-11-23T20:00:00Z')]
        for changes in bad:
            env=dict(self.env,**changes)
            if not changes:env.pop('READ_DAY')
            transport=self.fake([])
            with self.assertRaises(r.ReadFailure):self.read(env,transport)
            self.assertEqual(transport.calls,[])
    def test_selected_day_filters_actual_aware_dates_not_old_constant(self):
        from datetime import date
        for stamp,expected in [('2026-11-25T10:00:00+02:00',True),('2026-11-25T08:00:00Z',True),('2026-11-23T10:00:00+02:00',False),('2026-11-24T21:59:59Z',False),('2026-11-24T22:00:00Z',True),('2026-11-25T22:00:00Z',False)]:
            self.assertEqual(r.exclusion_reason(dict(createdon=stamp),date(2026,11,25)) is None,expected,stamp)
    def test_reader_source_contains_no_fixed_calendar_date(self):
        source=Path(r.__file__).read_text()
        self.assertNotRegex(source,r'2026|Nov23|20261123')
    def test_empty_day_has_no_records(self):
        self.assertEqual(self.read(self.env,self.fake([]))['day_records'],[])
    def test_bad_identity_no_network(self):
        x=Fake([])
        with self.assertRaises(ValueError):self.read(dict(self.env,REPORTER_ID_NUMBER='bad'),x)
        self.assertEqual(x.calls,[])
    def test_failed_login_no_get(self):
        x=Fake([dict(Success=False,Token='bad')])
        with self.assertRaises(ValueError):self.read(self.env,x)
        self.assertEqual(len(x.calls),1)
    def test_missing_token_no_get(self):
        with self.assertRaises(ValueError):self.read(self.env,Fake([dict(Success=True)]))
    def test_oversized_cases_refused(self):
        with self.assertRaises(ValueError):self.read(self.env,Fake([dict(Success=True,Token='ok'),b'x'*(r.MAX_BYTES+1)]))
    def test_non_dict_case_refused(self):
        with self.assertRaises(ValueError):self.read(self.env,self.fake(['invalid']))
    def test_expired_read_entry_has_no_login(self):
        for stamp in ['2026-11-22T21:59:59+00:00','2026-11-23T22:00:00+00:00']:
            x=self.fake([])
            with self.assertRaisesRegex(ValueError,'current-day'):
                self.read(self.env,x,clock=lambda:datetime.fromisoformat(stamp))
            self.assertEqual(x.calls,[])
    def test_login_crossing_midnight_has_no_get(self):
        x=self.fake([]);times=iter([NOW,datetime(2026,11,24,tzinfo=timezone.utc)])
        with self.assertRaisesRegex(ValueError,'current-day'):
            self.read(self.env,x,clock=lambda:next(times))
        self.assertEqual([c.method for c in x.calls],['POST'])
    def test_get_crossing_midnight_does_not_retain_records(self):
        x=self.fake([]);times=iter([NOW,NOW,datetime(2026,11,24,tzinfo=timezone.utc)])
        with self.assertRaisesRegex(ValueError,'current-day'):
            self.read(self.env,x,clock=lambda:next(times))
        self.assertEqual([c.method for c in x.calls],['POST','GET'])
    def test_cases_need_explicit_success(self):
        for reply in [dict(incidents=[]),dict(is_success=False,incidents=[]),dict(is_success=1,incidents=[]),dict(Success=True,incidents=[])]:
            with self.assertRaisesRegex(ValueError,'case shape'):
                self.read(self.env,Fake([dict(Success=True,Token='ok'),reply]))
    def test_naive_clock_is_refused(self):
        x=self.fake([])
        with self.assertRaisesRegex(ValueError,'aware time'):
            self.read(self.env,x,clock=lambda:datetime(2026,11,23))
        self.assertEqual(x.calls,[])
    def test_only_jerusalem_day_records_retained(self):
        stamps=[('2026-11-22T21:59:59Z',False),
                ('2026-11-22T22:00:00Z',True),
                ('2026-11-23T21:59:59Z',True),
                ('2026-11-23T22:00:00Z',False),
                ('2026-11-23T00:00:00',True),
                ('2026-11-24T00:00:00',False),
                ('2026-11-22T23:59:59',False),
                ('2026-11-23T23:59:59',False),
                ('2026-11-23T00:00:00+02:00',True),
                ('2026-11-24T00:30:00+03:00',True),
                ('2026-11-22T23:30:00-01:00',True)]
        cases=[dict(createdon=stamp,marker=str(i)) for i,(stamp,keep) in enumerate(stamps)]
        got=self.read(self.env,self.fake(cases))
        self.assertEqual(got['day_records'],[case for case,(_,keep) in zip(cases,stamps) if keep])
        self.assertEqual(got['total_records'],len(cases))
        self.assertEqual(got['excluded_records'],len([1 for _,keep in stamps if not keep]))
    def test_missing_or_invalid_createdon_never_retained(self):
        cases=[{},*[dict(createdon=x)for x in [None,False,3,[],{},'', '2026-11-23',
            'not-a-date','2026-11-23T25:00:00','2026-11-23T12:00:00junk']]]
        got=self.read(self.env,self.fake(cases))
        self.assertEqual(got['day_records'],[])
        self.assertEqual(got['excluded_records'],len(cases))
        self.assertEqual(got['excluded_malformed_timestamps'],len(cases))
        self.assertEqual((got['excluded_ambiguous_timezone'],got['excluded_outside_authorized_day']),(0,0))
    def test_exclusion_counts_separate_malformed_ambiguous_and_outside_day(self):
        cases=[dict(createdon='2026-11-23T25:00:00'),        # malformed
               dict(createdon='not-a-date'),                 # malformed
               dict(createdon='2026-11-23T23:30:00'),        # naive: local in day, UTC+2 reading falls on 11-24 -> ambiguous
               dict(createdon='2026-11-22T10:00:00'),        # both readings before the day -> outside
               dict(createdon='2026-11-24T10:00:00+02:00'),  # zoned after the day -> outside
               dict(createdon='2026-11-23T12:00:00',m='kept')]
        got=self.read(self.env,self.fake(cases))
        self.assertEqual([c.get('m') for c in got['day_records']],['kept'])
        self.assertEqual(got['excluded_records'],5)
        self.assertEqual(got['excluded_malformed_timestamps'],2)
        self.assertEqual(got['excluded_ambiguous_timezone'],1)
        self.assertEqual(got['excluded_outside_authorized_day'],2)
    def test_source_has_no_city_write_endpoints(self):
        source=Path(r.__file__).read_text()
        for endpoint in ['CreateCase','AddCaseFile','RegisterContact']:self.assertNotIn(endpoint,source)

class CleanupFailure(unittest.TestCase):
    def test_staging_removal_is_independent_of_failed_vpn_teardown(self):
        workflow=(Path(__file__).resolve().parents[1]/'.github/workflows/case-readonly.yml').read_text()
        steps=re.split(r'^      - name: ', workflow, flags=re.M)[1:]
        tunnel=next(step for step in steps if step.startswith('Always remove tunnel\n'))
        staging=next(step for step in steps if step.startswith('Always remove private staging independently\n'))
        self.assertIn('if: ${{ always() }}',tunnel)
        self.assertIn('if: ${{ always() }}',staging)
        self.assertLess(workflow.index(tunnel),workflow.index(staging))
        tunnel_command=tunnel.split('        run: ',1)[1].strip()
        staging_command=staging.split('        run: ',1)[1].strip()
        self.assertEqual(tunnel_command,'sudo timeout 120 python3 trial/l2tp.py down')
        self.assertEqual(staging_command,'rm -rf /tmp/city-readonly')
        with tempfile.TemporaryDirectory() as root:
            target=Path(root)/'private-staging';target.mkdir(mode=0o700)
            # Model an interrupted JSON write, before the encryption step/trap runs.
            (target/'day-records.json').write_text('synthetic incomplete JSON {')
            env=dict(os.environ,STAGING_TEST=str(target))
            teardown=subprocess.run(['bash','-e','-o','pipefail','-c',
                'sudo() { return 23; };\n'+tunnel_command],env=env,capture_output=True)
            self.assertEqual(teardown.returncode,23)
            self.assertTrue(target.exists())
            cleanup=subprocess.run(['bash','-e','-o','pipefail','-c',
                staging_command.replace('/tmp/city-readonly','"$STAGING_TEST"')],
                env=env,capture_output=True)
            self.assertEqual(cleanup.returncode,0)
            self.assertFalse(target.exists())

class SafeDiagnostics(unittest.TestCase):
    env = ReadOnly.env
    def invoke(self, replies, env=None, staging=None, clock=None):
        messages=[]
        class Transport(Fake):
            def open(self, request, timeout):
                if self.replies and isinstance(self.replies[0], Exception):
                    self.calls.append(request)
                    raise self.replies.pop(0)
                return super().open(request, timeout)
        transport=Transport(replies)
        with tempfile.TemporaryDirectory() as root:
            output=Path(root)/'private' if staging is None else staging
            result=r.main(env=self.env if env is None else env, opener=transport,
                          clock=clock or (lambda: NOW), emit=messages.append, staging=output)
            saved=(output/'day-records.json').exists()
        return result,messages,transport.calls,saved
    def test_success_stages_do_not_change_one_login_one_get(self):
        phases=[];fake=ReadOnly().fake([])
        r.run(self.env,fake,clock=lambda: NOW,phase=phases.append)
        self.assertEqual(phases,['LOGIN_REQUEST','LOGIN_RESPONSE','CASES_REQUEST','CASES_RESPONSE'])
        status,messages,calls,saved=self.invoke([dict(Success=True,Token='synthetic'),dict(is_success=True,incidents=[])])
        self.assertEqual((status,messages,saved),(0,['READ_ONLY_COMPLETE_PRIVATE_ARTIFACT'],True))
        self.assertEqual([x.method for x in calls],['POST','GET'])
    def test_login_response_codes_refuse_without_get(self):
        for response,code in [(b'[]','LOGIN_SHAPE'),(dict(Token='synthetic'),'LOGIN_RESULT_MISSING'),
                              (dict(Success=False,Token='synthetic'),'LOGIN_RESULT'),
                              (dict(Success=1,Token='synthetic'),'LOGIN_RESULT'),
                              (dict(Success=True,Token=8),'LOGIN_TOKEN'),
                              (b'x'*65537,'LOGIN_SIZE'),(b'PRIVATE-SYNTHETIC-INVALID-JSON','INVALID_JSON')]:
            with self.subTest(code=code):
                status,messages,calls,saved=self.invoke([response])
                self.assertEqual(messages,['READ_ONLY_FAILED_LOGIN_RESPONSE_'+code+'_NO_CASE_WRITES'])
                self.assertEqual((status,len(calls),saved),(1,1,False))
    def test_configuration_and_identity_fail_before_network(self):
        for env,code in [({},'DAY_SCOPE'),(dict(self.env,REPORTER_ID_NUMBER='invalid'),'IDENTITY')]:
            status,messages,calls,saved=self.invoke([],env=env)
            self.assertEqual(messages,['READ_ONLY_FAILED_PREFLIGHT_'+code+'_NO_CASE_WRITES'])
            self.assertEqual((status,calls,saved),(1,[],False))
    def test_http_error_never_echoes_login_url_or_error_body(self):
        from urllib.error import HTTPError
        secret='SYNTHETIC-PRIVATE-TOKEN'
        error=HTTPError('https://example.invalid/'+secret,403,secret,{},io.BytesIO(secret.encode()))
        status,messages,calls,saved=self.invoke([error])
        self.assertEqual(messages,['READ_ONLY_FAILED_LOGIN_REQUEST_HTTP_403_NO_CASE_WRITES'])
        self.assertNotIn(secret,''.join(messages));self.assertEqual(len(calls),1)
    def test_get_http_failure_is_not_retried_or_logged_as_login_failure(self):
        from urllib.error import HTTPError
        error=HTTPError('https://example.invalid/SYNTHETIC-TOKEN',502,'SYNTHETIC-BODY',{},None)
        status,messages,calls,saved=self.invoke([dict(Success=True,Token='synthetic'),error])
        self.assertEqual(messages,['READ_ONLY_FAILED_CASES_REQUEST_HTTP_502_NO_CASE_WRITES'])
        self.assertEqual((status,len(calls),saved),(1,2,False))
    def test_cases_response_shape_and_json_errors_do_not_emit_payloads(self):
        for reply,code in [(b'[]','CASES_SHAPE'),(dict(is_success=1,incidents=[]),'CASES_RESULT'),
                           (dict(incidents=[]),'CASES_RESULT_MISSING'),
                           (dict(is_success=True,incidents=None),'CASES_LIST'),
                           (dict(is_success=True,incidents=['PRIVATE-SYNTHETIC-RECORD']),'CASES_ITEM'),
                           (b'PRIVATE-SYNTHETIC-NOT-JSON','INVALID_JSON')]:
            status,messages,calls,saved=self.invoke([dict(Success=True,Token='synthetic'),reply])
            self.assertEqual(messages,['READ_ONLY_FAILED_CASES_RESPONSE_'+code+'_NO_CASE_WRITES'])
            self.assertEqual((status,len(calls),saved),(1,2,False))
    def test_unexpected_error_text_is_not_a_diagnostic(self):
        status,messages,calls,saved=self.invoke([RuntimeError('PRIVATE-SYNTHETIC-ERROR')])
        self.assertEqual(messages,['READ_ONLY_FAILED_LOGIN_REQUEST_INTERNAL_NO_CASE_WRITES'])
        self.assertEqual((status,len(calls),saved),(1,1,False))
    def test_staging_collision_does_not_overwrite_or_echo_existing_data(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root);target=path/'day-records.json';target.write_text('PRIVATE-SYNTHETIC-EXISTING')
            status,messages,calls,saved=self.invoke([dict(Success=True,Token='synthetic'),dict(is_success=True,incidents=[])],staging=path)
            self.assertEqual(messages,['READ_ONLY_FAILED_STAGING_WRITE_LOCAL_IO_NO_CASE_WRITES'])
            self.assertEqual(target.read_text(),'PRIVATE-SYNTHETIC-EXISTING')
    def test_expired_day_reports_fixed_code_without_network(self):
        status,messages,calls,saved=self.invoke([],clock=lambda:datetime(2026,11,24,tzinfo=timezone.utc))
        self.assertEqual(messages,['READ_ONLY_FAILED_PREFLIGHT_DAY_SCOPE_NO_CASE_WRITES'])
        self.assertEqual((status,calls,saved),(1,[],False))
    def test_public_classifier_uses_only_fixed_codes_and_bounded_http_integers(self):
        from urllib.error import HTTPError, URLError
        for error,code in [(TimeoutError('private'),'TIMEOUT'),(URLError('private'),'TRANSPORT'),
                           (UnicodeError('private'),'INVALID_ENCODING'),(OSError('private'),'LOCAL_IO'),
                           (KeyError('private'),'CONFIG_MISSING'),
                           (HTTPError('private','private','private',{},None),'INTERNAL'),
                           (HTTPError('private',True,'private',{},None),'INTERNAL'),
                           (r.ReadFailure('private','private'),'INTERNAL')]:
            self.assertEqual(r.safe_failure_code(error),code)
    def test_http_status_boundaries_and_non_int_codes(self):
        from urllib.error import HTTPError
        # These are classifier allowlist edges, not HTTP protocol boundaries.
        for value,code in [(299,'INTERNAL'),(300,'HTTP_300'),(599,'HTTP_599'),(600,'INTERNAL'),
                           (None,'INTERNAL'),(500.0,'INTERNAL'),('500','INTERNAL'),(True,'INTERNAL')]:
            self.assertEqual(r.safe_failure_code(HTTPError('private',value,'private',{},None)),code,value)
    def test_response_read_interruptions_are_transport_not_local_io(self):
        import http.client, ssl
        for error in [ConnectionResetError('private'),ConnectionAbortedError('private'),
                      BrokenPipeError('private'),ssl.SSLError('private'),
                      http.client.RemoteDisconnected('private'),
                      http.client.IncompleteRead(b'private')]:
            self.assertEqual(r.safe_failure_code(error),'TRANSPORT',type(error))
        self.assertEqual(r.safe_failure_code(ssl.SSLError('private'), 'STAGING_WRITE'), 'TRANSPORT')
        # Staging-side device failures keep their own class.
        self.assertEqual(r.safe_failure_code(OSError('private')),'LOCAL_IO')
        for error in (BrokenPipeError('private'), ConnectionAbortedError('private')):
            self.assertEqual(r.safe_failure_code(error, 'STAGING_WRITE'), 'LOCAL_IO')
            self.assertEqual(r.safe_failure_code(error, 'CASES_RESPONSE'), 'TRANSPORT')

class SourceReview(unittest.TestCase):
    GATE = dict(total_count=1, statuses=[dict(context='Independent review gate', state='success')])

    def test_exact_head_passes_with_one_read(self):
        from case_readonly_source_guard import verify
        sha='a'*40; env=dict(ReadOnly.env, READ_SOURCE_SHA=sha, GITHUB_SHA=sha); calls=[]
        def read(path,env):
            calls.append(path); return self.GATE
        verify(env, read, now=NOW)
        self.assertEqual(calls, ['/commits/'+sha+'/status?per_page=100'])

    def test_reviewed_ancestor_without_protected_changes_passes(self):
        from case_readonly_source_guard import verify
        reviewed='a'*40; head='b'*40; env=dict(ReadOnly.env, READ_SOURCE_SHA=reviewed, GITHUB_SHA=head); calls=[]
        def read(path,env):
            calls.append(path)
            if path.startswith('/commits/'): return self.GATE
            return dict(status='ahead', ahead_by=3, total_commits=3,
                        files=[dict(filename='README.md'), dict(filename='docs/SUBMISSION_BRANCH.md')])
        verify(env, read, now=NOW)
        self.assertEqual(calls, ['/commits/'+reviewed+'/status?per_page=100', '/compare/'+reviewed+'...'+head])

    def test_protected_path_changed_after_review_is_refused(self):
        from case_readonly_source_guard import verify, protected_paths
        reviewed='a'*40; head='b'*40; env=dict(ReadOnly.env, READ_SOURCE_SHA=reviewed, GITHUB_SHA=head)
        for name in protected_paths():
            with self.subTest(path=name):
                def read(path,env):
                    if path.startswith('/commits/'): return self.GATE
                    return dict(status='ahead', ahead_by=1, total_commits=1, files=[dict(filename=name)])
                with self.assertRaisesRegex(ValueError,'protected source changed'):
                    verify(env, read, now=NOW)

    def test_closure_is_computed_from_the_reader_imports(self):
        from case_readonly_source_guard import protected_paths
        closure = protected_paths()
        for name in ('scripts/case_readonly_source_guard.py', 'scripts/case_readonly.py',
                     'scripts/submission_branch.py', 'scripts/source_diagnostics.py',
                     'scripts/supervised_api_trial.py', 'trial/l2tp.py',
                     '.github/workflows/case-readonly.yml'):
            with self.subTest(path=name):
                self.assertIn(name, closure)

    def test_compare_at_the_api_caps_is_refused(self):
        from case_readonly_source_guard import verify
        reviewed='a'*40; head='b'*40; env=dict(ReadOnly.env, READ_SOURCE_SHA=reviewed, GITHUB_SHA=head)
        payloads = [dict(status='ahead', ahead_by=250, total_commits=250, files=[dict(filename='README.md')]),
                    dict(status='ahead', ahead_by=3, total_commits=250, files=[dict(filename='README.md')]),
                    dict(status='ahead', ahead_by=3, total_commits=3,
                         files=[dict(filename='README.md') for _ in range(300)])]
        for payload in payloads:
            with self.subTest(payload=(payload['ahead_by'], payload['total_commits'], len(payload['files']))):
                def read(path,env,payload=payload):
                    if path.startswith('/commits/'): return self.GATE
                    return payload
                with self.assertRaisesRegex(ValueError,'inventory refused'):
                    verify(env, read, now=NOW)

    def test_renamed_protected_path_is_refused(self):
        from case_readonly_source_guard import verify
        reviewed='a'*40; head='b'*40; env=dict(ReadOnly.env, READ_SOURCE_SHA=reviewed, GITHUB_SHA=head)
        def read(path,env):
            if path.startswith('/commits/'): return self.GATE
            return dict(status='ahead', ahead_by=1, total_commits=1,
                        files=[dict(filename='scripts/case_readonly_renamed.py',
                                    previous_filename='scripts/case_readonly.py')])
        with self.assertRaisesRegex(ValueError,'protected source changed'):
            verify(env, read, now=NOW)

    def test_non_ancestor_and_unknown_compare_are_refused(self):
        from case_readonly_source_guard import verify
        reviewed='a'*40; head='b'*40; env=dict(ReadOnly.env, READ_SOURCE_SHA=reviewed, GITHUB_SHA=head)
        for payload in [dict(status='diverged', ahead_by=1, behind_by=1, total_commits=2, files=[dict(filename='README.md')]),
                        dict(status='behind', ahead_by=0, behind_by=4, total_commits=4, files=[dict(filename='README.md')]),
                        dict(status='ahead', ahead_by=1, total_commits=1, files=[]),
                        dict(status='ahead', ahead_by=400, total_commits=400, files=[dict(filename='README.md')]),
                        dict(status='ahead', ahead_by=1, total_commits=1)]:
            with self.subTest(payload=payload):
                def read(path,env,payload=payload):
                    if path.startswith('/commits/'): return self.GATE
                    return payload
                with self.assertRaises(ValueError):
                    verify(env, read, now=NOW)

    def test_unreviewed_source_refuses_before_compare(self):
        from case_readonly_source_guard import verify
        reviewed='a'*40; head='b'*40; env=dict(ReadOnly.env, READ_SOURCE_SHA=reviewed, GITHUB_SHA=head); calls=[]
        for response in [dict(total_count=0,statuses=[]),
                         dict(total_count=1,statuses=[dict(context='Independent review gate',state='pending')]),
                         dict(total_count=2,statuses=[dict(context='Independent review gate',state='success')])]:
            with self.subTest(response=response):
                def read(path,env,response=response):
                    calls.append(path); return response
                with self.assertRaises(ValueError):
                    verify(env, read, now=NOW)
                self.assertEqual([c for c in calls if c.startswith('/compare/')], [])

    def test_malformed_source_bindings_refuse_without_network(self):
        from case_readonly_source_guard import verify
        sha='a'*40
        for env in [dict(ReadOnly.env, READ_SOURCE_SHA='nope', GITHUB_SHA=sha),
                    dict(ReadOnly.env, READ_SOURCE_SHA=sha, GITHUB_SHA=''),
                    dict(ReadOnly.env, READ_SOURCE_SHA=sha.upper(), GITHUB_SHA=sha)]:
            with self.subTest(env=env.get('READ_SOURCE_SHA')):
                with self.assertRaises(ValueError):
                    verify(env, lambda *a: self.fail('network before source binding'), now=NOW)
    def test_readonly_guard_main_pins_exact_stop_line_and_exit(self):
        import subprocess, sys
        script=str(Path(r.__file__).resolve().parent/'case_readonly_source_guard.py')
        env={k:v for k,v in os.environ.items() if k in ('PATH','HOME','LANG')}
        refused=subprocess.run([sys.executable,script],env=env,capture_output=True,text=True,timeout=30)
        # No source binding env: refuses before any network, exact fixed line on stderr, nothing on stdout.
        self.assertEqual(refused.returncode,1)
        self.assertEqual(refused.stdout,'')
        self.assertEqual(refused.stderr,'READ_ONLY_SOURCE_REFUSED\n')
    def test_fixed_day_boundaries_use_valid_source_and_reader(self):
        from case_readonly_source_guard import verify
        sha='a'*40;env=dict(ReadOnly.env,READ_SOURCE_SHA=sha,GITHUB_SHA=sha)
        for stamp, allowed in [
            ('2026-11-22T21:59:59+00:00',False),
            ('2026-11-22T22:00:00+00:00',True),
            ('2026-11-23T21:59:59+00:00',True),
            ('2026-11-23T22:00:00+00:00',False)]:
            with self.subTest(stamp=stamp):
                calls=[]
                def success_reader(path,env):
                    calls.append(path)
                    return dict(total_count=1,statuses=[dict(context='Independent review gate',state='success')])
                if allowed:
                    verify(dict(env, READ_EXPIRES_AT=('2026-11-23T01:00:00+02:00' if '22T22:' in stamp else '2026-11-23T23:59:59.999999+02:00')),success_reader,now=datetime.fromisoformat(stamp))
                    self.assertEqual(len(calls),1)
                else:
                    with self.assertRaisesRegex(ValueError,'current-day'):
                        verify(dict(env, READ_EXPIRES_AT=('2026-11-23T01:00:00+02:00' if '22T22:' in stamp else '2026-11-23T23:59:59.999999+02:00')),success_reader,now=datetime.fromisoformat(stamp))
                    self.assertEqual(calls,[])
    def test_workflow_private_payload_only_encrypted_and_shared_fence(self):
        s=(Path(__file__).resolve().parents[1]/'.github/workflows/case-readonly.yml').read_text()
        self.assertIn('persist-credentials: false',s)
        self.assertIn('group: live-emulator-e2e',s);self.assertIn('environment: submission-no-review',s)
        self.assertIn('path: /tmp/city-readonly/day-records.json.enc',s)
        self.assertNotIn('path: /tmp/city-readonly/day-records.json\n',s)
        self.assertLess(s.index('case_readonly_source_guard.py'),s.index('up-bounded'))
        self.assertLess(s.index('openssl enc'),s.index('actions/upload-artifact@'))
        ci=(Path(__file__).resolve().parents[1]/'.github/workflows/repository-checks.yml').read_text();self.assertIn('scripts/test_case_readonly.py',ci)

if __name__=='__main__':unittest.main()
