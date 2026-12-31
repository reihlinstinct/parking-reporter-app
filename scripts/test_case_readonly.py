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

    def test_case_lookup_reads_from_the_given_day_and_keeps_only_requested_numbers(self):
        x=self.fake([dict(case_number='2610-0000001',status='synthetic open',createdon='2026-10-27T10:00:00'),
                     dict(case_number='2610-0000002',status='synthetic other',createdon='2026-10-28T10:00:00'),
                     dict(note='mentions 2610-0000001 only inside a sentence')])
        got=self.read(self.lookup_env(),x)
        self.assertEqual(got['day_records'],[dict(case_number='2610-0000001',status='synthetic open',createdon='2026-10-27T10:00:00')])
        self.assertEqual((got['total_records'],got['excluded_records'],got['from'],got['case_numbers']),(3,2,'2026-10-27',['2610-0000001']))
        self.assertEqual([c.method for c in x.calls],['POST','GET'])
        self.assertIn('/123456782?from=2026-10-27&caseType=2',x.calls[1].full_url)
    def test_case_lookup_matches_only_allowlisted_top_level_fields_and_reports_field_names(self):
        n='2610-0000001'
        x=self.fake([dict(case_number=n,s='a'),dict(WebCaseIdInCRM=' '+n+' '),dict(meta=dict(case_number=n)),
                     dict(note=n),dict(other=n),dict(case_number=n+'9'),dict(case_number=[n])])
        got=self.read(self.lookup_env(),x)
        # The WebCaseIdInCRM-only record is not selectable now: identity is the anchored case_number.
        self.assertEqual(len(got['day_records']),1);self.assertEqual(got['excluded_records'],6)
        self.assertEqual(got['field_names'],['WebCaseIdInCRM','case_number','meta','note','other','s'])
    def test_case_lookup_matches_case_number_field_named_by_offline_schema(self):
        # Synthetic key-only fixture. Field names follow the offline schema evidence for the list route
        # (case_number, createdon, statusname, streetname, hasFiles); it is not a live response.
        n='2610-0000001'
        x=self.fake([dict(case_number=n,createdon='2026-10-27T10:00:00',statusname='synthetic',streetname='synthetic',hasFiles=True),
                     dict(case_number=' '+n+' '),dict(case_number='2610-0000002'),dict(case_number=[n]),dict(meta=dict(case_number=n))])
        got=self.read(self.lookup_env(),x)
        self.assertEqual(len(got['day_records']),2);self.assertEqual(got['matched_numbers'],[n]);self.assertEqual(got['unmatched_numbers'],[])
        self.assertTrue(got['schema_recognized']);self.assertEqual(got['ambiguous_records'],0);self.assertTrue(got['list_readable_for_lookup'])
        self.assertEqual(got['field_names'],['case_number','createdon','hasFiles','meta','statusname','streetname'])
    def test_case_number_disagreeing_with_an_older_candidate_field_is_ambiguous(self):
        n='2610-0000001'
        got=self.read(self.lookup_env(),self.fake([dict(case_number=n,WebCaseIdInCRM='2610-0000002'),dict(case_number='2610-0000003',WebCaseIdInCRM=n)]))
        self.assertEqual(got['day_records'],[]);self.assertEqual(got['ambiguous_records'],2);self.assertFalse(got['list_readable_for_lookup'])
        self.assertEqual(got['unmatched_numbers'],[n])
    def test_case_lookup_unrecognized_schema_is_not_readable_for_lookup(self):
        got=self.read(self.lookup_env(),self.fake([dict(somethingElse='2610-0000001',createdon='2026-10-27T10:00:00')]))
        self.assertEqual(got['day_records'],[]);self.assertFalse(got['schema_recognized']);self.assertFalse(got['list_readable_for_lookup'])
        self.assertEqual(got['field_names'],['createdon','somethingElse']);self.assertEqual(got['unmatched_numbers'],['2610-0000001'])
    def test_case_lookup_recognized_miss_and_hit_report_per_number_results_without_claiming_absence(self):
        miss=self.read(self.lookup_env(),self.fake([dict(case_number='2610-0000009')]))
        self.assertTrue(miss['list_readable_for_lookup']);self.assertEqual(miss['day_records'],[]);self.assertEqual(miss['matched_numbers'],[]);self.assertEqual(miss['unmatched_numbers'],['2610-0000001'])
        hit=self.read(self.lookup_env(),self.fake([dict(case_number='2610-0000001')]))
        self.assertEqual(len(hit['day_records']),1);self.assertEqual(hit['matched_numbers'],['2610-0000001']);self.assertEqual(hit['unmatched_numbers'],[])
    def test_case_lookup_blank_or_nonstring_allowlisted_fields_do_not_recognize_schema(self):
        got=self.read(self.lookup_env(),self.fake([dict(case_number='  '),dict(WebCaseIdInCRM=5),dict(case_number=None)]))
        self.assertFalse(got['schema_recognized']);self.assertFalse(got['list_readable_for_lookup'])
    def test_case_lookup_conflicting_record_makes_the_list_unreadable_for_lookup(self):
        n='2610-0000001'
        got=self.read(self.lookup_env(),self.fake([dict(case_number=n,WebCaseIdInCRM='2610-0000002'),dict(case_number='2610-0000009')]))
        self.assertEqual(got['day_records'],[]);self.assertEqual(got['ambiguous_records'],1)
        self.assertTrue(got['schema_recognized']);self.assertFalse(got['list_readable_for_lookup'])
    def test_case_lookup_recognizes_schema_beyond_the_field_name_sample(self):
        n='2610-0000001'
        many=[dict({'k%02d'%i:1}) for i in range(60)]+[dict(case_number=n)]
        got=self.read(self.lookup_env(),self.fake(many))
        self.assertEqual(len(got['day_records']),1);self.assertTrue(got['schema_recognized']);self.assertTrue(got['list_readable_for_lookup'])
    def test_case_lookup_suffixed_form_is_an_exact_match_miss_only(self):
        got=self.read(self.lookup_env(),self.fake([dict(case_number='2610-0000001/1')]))
        self.assertEqual(got['day_records'],[]);self.assertEqual(got['unmatched_numbers'],['2610-0000001'])
    def test_case_lookup_multiple_numbers_are_reported_individually(self):
        env=dict(self.env,READ_CASE_NUMBERS='2610-0000001,2610-0000002',READ_FROM='2026-10-27')
        got=self.read(env,self.fake([dict(case_number='2610-0000001')]))
        self.assertEqual(got['matched_numbers'],['2610-0000001']);self.assertEqual(got['unmatched_numbers'],['2610-0000002'])
    def test_case_lookup_empty_list_returns_no_matches_and_no_field_names(self):
        got=self.read(self.lookup_env(),self.fake([]))
        self.assertEqual(got['day_records'],[]);self.assertEqual(got['field_names'],[]);self.assertEqual(got['total_records'],0);self.assertFalse(got['list_readable_for_lookup'])
    def test_case_lookup_field_names_union_covers_sparse_first_record_and_is_bounded(self):
        n='2610-0000001'
        got=self.read(self.lookup_env(),self.fake([dict(a=1),dict(case_number=n,b=2)]))
        self.assertEqual(got['field_names'],['a','b','case_number'])
        many=[dict({'k%02d'%i:1}) for i in range(60)]
        self.assertEqual(len(self.read(self.lookup_env(),self.fake(many))['field_names']),50)
    def test_case_lookup_fails_closed_when_candidate_fields_conflict(self):
        n='2610-0000001'
        got=self.read(self.lookup_env(),self.fake([dict(case_number='2610-0000002',WebCaseIdInCRM=n),dict(case_number=n,WebCaseIdInCRM='2610-0000002')]))
        self.assertEqual(got['day_records'],[])
    def test_case_lookup_candidate_fields_absent_blank_agreeing_or_single(self):
        n='2610-0000001'
        # A record with no top-level case_number is never selected: only the field the offline evidence
        # names can carry the identity (issue #950), so the WebCaseIdInCRM-only record is not a match.
        got=self.read(self.lookup_env(),self.fake([dict(case_number=n,WebCaseIdInCRM=' '+n),dict(case_number='',WebCaseIdInCRM=n),dict(case_number=n),dict(x=1),dict(case_number='  ',WebCaseIdInCRM='  ')]))
        self.assertEqual(len(got['day_records']),2)
    def test_case_lookup_drops_records_outside_the_window_and_never_matches_non_ascii_digits(self):
        n='2610-0000001'
        got=self.read(self.lookup_env(),self.fake([dict(case_number=n,createdon='2001-01-01T00:00:00'),
                                                   dict(case_number='\u0662610-0000001',createdon='2026-10-27T10:00:00')]))
        # read_from bounds the lookup on both sides, so the 2001 record is outside the window.
        self.assertEqual(len(got['day_records']),0)
    def test_case_lookup_never_selects_on_an_unverified_field_alone(self):
        # Issue #950: only case_number names the case in the offline evidence, so a record that carries
        # the number only in CaseNumberInCRM or WebCaseIdInCRM is never a hit.
        n='2610-0000001'
        got=self.read(self.lookup_env(),self.fake([dict(CaseNumberInCRM=n,createdon='2026-10-27T10:00:00'),
                                                   dict(WebCaseIdInCRM=n,createdon='2026-10-27T10:00:00')]))
        self.assertEqual(got['day_records'],[]);self.assertEqual(got['matched_numbers'],[])
        self.assertEqual(got['unmatched_numbers'],[n]);self.assertTrue(got['schema_recognized'])
    def test_case_lookup_drops_a_record_older_than_the_window(self):
        n='2610-0000001'
        got=self.read(self.lookup_env(),self.fake([dict(case_number=n,createdon='2026-10-26T10:00:00'),
                                                   dict(case_number=n,createdon='2026-10-27T10:00:00')]))
        self.assertEqual([r['createdon'] for r in got['day_records']],['2026-10-27T10:00:00'])
    def test_case_lookup_on_an_empty_list_matches_nothing_and_reports_no_fields(self):
        # Issue #953: an empty incidents list in lookup mode must produce zero matches and an
        # empty field_names sample, not an error and not a claim about the schema.
        got = self.read(self.lookup_env(), self.fake([]))
        self.assertEqual([], got['day_records'])
        self.assertEqual([], got['field_names'])
        self.assertEqual([], got['matched_numbers'])
        self.assertEqual(['2610-0000001'], got['unmatched_numbers'])
        self.assertEqual(0, got['total_records'])
        self.assertFalse(got['schema_recognized'])
        self.assertFalse(got['list_readable_for_lookup'])

    def test_case_lookup_treats_disagreeing_allowlisted_fields_as_ambiguous(self):
        # Issue #953: two allowlisted fields holding different numbers is ambiguity, never a match
        # and never a clean readability signal.
        record = dict(case_number='2610-0000001', WebCaseIdInCRM='2610-0000002')
        got = self.read(self.lookup_env(), self.fake([record]))
        self.assertEqual([], got['day_records'])
        self.assertEqual([], got['matched_numbers'])
        self.assertEqual(1, got['ambiguous_records'])
        self.assertFalse(got['list_readable_for_lookup'])
        self.assertTrue(got['schema_recognized'])
        self.assertEqual(['WebCaseIdInCRM', 'case_number'], sorted(got['field_names']))

    def test_case_lookup_scope_strips_whitespace_and_refuses_non_ascii_digits(self):
        # Issue #953: the scope parser strips surrounding whitespace but only accepts ASCII digits,
        # and a refused scope never reaches the network.
        got = self.read(dict(self.lookup_env(), READ_CASE_NUMBERS=' 2610-0000001 , 2610-0000002 '),
                        self.fake([dict(case_number='2610-0000001')]))
        self.assertEqual(['2610-0000001', '2610-0000002'], got['case_numbers'])
        self.assertEqual(1, len(got['day_records']))
        # Trailing ASCII whitespace and a trailing no-break space are both stripped, so the number
        # is still accepted; non-ASCII digits are not ASCII and are refused before any network.
        for numbers in ('2610-0000001\u00a0', ' 2610-0000001\t'):
            with self.subTest(numbers=numbers):
                got = self.read(dict(self.lookup_env(), READ_CASE_NUMBERS=numbers),
                                self.fake([dict(case_number='2610-0000001')]))
                self.assertEqual(['2610-0000001'], got['case_numbers'])
                self.assertEqual(1, len(got['day_records']))
        for numbers in ('\u0662\u0666\u0661\u0660-\u0660\u0660\u0660\u0660\u0660\u0660\u0661',):
            with self.subTest(numbers=numbers):
                transport = Fake([])
                with self.assertRaises(r.ReadFailure) as caught:
                    self.read(dict(self.lookup_env(), READ_CASE_NUMBERS=numbers), transport)
                self.assertEqual(('CASE_SCOPE', []), (caught.exception.code, transport.calls))

    def lookup_env(self,**extra):
        return dict(self.env,READ_CASE_NUMBERS='2610-0000001',READ_FROM='2026-10-27',**extra)
    def test_case_lookup_scope_refuses_before_any_network(self):
        base=self.lookup_env()
        bad=[dict(base,READ_CASE_NUMBERS='abc'),dict(base,READ_CASE_NUMBERS='2610-1;2610-0000002'),
             dict(base,READ_CASE_NUMBERS='2610-0000001,2610-0000001'),
             dict(base,READ_CASE_NUMBERS=','.join('2610-000000%d'%i for i in range(1,7))),
             dict(self.env,READ_CASE_NUMBERS='2610-0000001')]
        for env in bad:
            with self.subTest(env=sorted(set(env)-set(self.env))):
                x=Fake([])
                with self.assertRaises(r.ReadFailure) as caught:self.read(env,x)
                self.assertEqual((caught.exception.code,x.calls),('CASE_SCOPE',[]))
        # The window itself is main's READ_FROM contract, so its refusals are DAY_SCOPE, still before network.
        for value in ('','2026-11-24','nope','2026-01-01'):
            with self.subTest(window=value):
                x=Fake([])
                with self.assertRaises(r.ReadFailure) as caught:self.read(dict(base,READ_FROM=value),x)
                self.assertEqual((caught.exception.code,x.calls),('DAY_SCOPE',[]))
    def test_case_lookup_window_edges_and_five_numbers_are_allowed(self):
        five=','.join('2610-000000%d'%i for i in range(1,6))
        for start in ('2026-09-22','2026-08-25'):
            with self.subTest(start=start):
                ok=dict(self.env,READ_FROM=start,READ_CASE_NUMBERS=five)
                self.assertEqual(self.read(ok,self.fake([]))['from'],start)
        got=self.read(dict(self.env,READ_FROM='2026-11-23',READ_CASE_NUMBERS='2610-0000001/1'),self.fake([]))
        self.assertEqual(got['from'],'2026-11-23')
    def test_blank_lookup_inputs_are_the_ordinary_current_day_read(self):
        x=self.fake([dict(createdon='2026-11-23T12:00:00')])
        got=self.read(dict(self.env,READ_CASE_NUMBERS=''),x)
        self.assertEqual(len(got['day_records']),1);self.assertIn('?from=2026-11-23&caseType=2',x.calls[1].full_url)
        self.assertNotIn('case_numbers',got)
    def test_case_lookup_workflow_passes_only_the_one_window_input_and_no_new_secret_or_write_path(self):
        # Issue #953: parse the workflow instead of matching substrings of its text.
        import yaml
        workflow=yaml.safe_load((Path(__file__).resolve().parents[1]/'.github/workflows/case-readonly.yml').read_text())
        self.assertEqual({'workflow_dispatch'},set(workflow[True]))
        self.assertEqual({'contents':'read'},workflow['permissions'])
        jobs=workflow['jobs'];self.assertEqual(['category-read'],list(jobs))
        inputs=workflow[True]['workflow_dispatch']['inputs']
        self.assertIn('case_numbers',inputs);self.assertFalse(inputs['case_numbers'].get('required',False))
        self.assertNotIn('from_day',inputs)
        steps=jobs['category-read']['steps']
        env={key:value for step in steps for key,value in (step.get('env') or {}).items()}
        self.assertEqual('${{ inputs.case_numbers }}',env['READ_CASE_NUMBERS'])
        self.assertEqual('${{ inputs.read_from }}',env['READ_FROM'])
        text=json.dumps(workflow)
        self.assertEqual(1,text.count('secrets.J106_APP_PASSWORD'))
        self.assertNotIn('write',json.dumps(workflow['permissions']))
        guard=json.dumps(workflow['jobs']['category-read'].get('if',''))
        self.assertIn('READ_OWN_CURRENT_DAY_CASES_ONCE',guard)

    def test_case_lookup_never_keeps_a_record_dated_after_the_read_day(self):
        n='2610-0000001'
        got=self.read(self.lookup_env(),self.fake([
            dict(case_number=n,createdon='2026-11-24T09:00:00'),
            dict(case_number=n,createdon='2026-10-27T09:00:00'),
            dict(case_number=n)]))
        self.assertEqual([r.get('createdon') for r in got['day_records']],['2026-10-27T09:00:00',None])
        self.assertEqual(got['matched_numbers'],[n])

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
        self.assertEqual(messages,['READ_ONLY_FAILED_LOGIN_REQUEST_HTTP_403_UNKNOWN_NO_CASE_WRITES'])
        self.assertNotIn(secret,''.join(messages));self.assertEqual(len(calls),1)
    def test_identity_checksum_fails_before_network(self):
        # 123456781 is nine digits but fails the Israeli ID checksum, so the reader
        # must refuse locally rather than spend a live GET that would 403 opaquely.
        status,messages,calls,saved=self.invoke([],env=dict(self.env,REPORTER_ID_NUMBER='123456781'))
        self.assertEqual(messages,['READ_ONLY_FAILED_PREFLIGHT_IDENTITY_NO_CASE_WRITES'])
        self.assertEqual((status,calls,saved),(1,[],False))
    def test_apim_error_source_is_reported_as_a_fixed_enum_only(self):
        from urllib.error import HTTPError
        for header,expected in [('gateway','GATEWAY'),('backend','BACKEND'),('Gateway','GATEWAY'),
                                ('PRIVATE-SYNTHETIC-VALUE','UNKNOWN'),(None,'UNKNOWN')]:
            headers={} if header is None else {'Ocp-Apim-Error-Source':header}
            error=HTTPError('https://example.invalid/SYNTHETIC-TOKEN',403,'SYNTHETIC-BODY',headers,None)
            status,messages,calls,saved=self.invoke([dict(Success=True,Token='synthetic'),error])
            self.assertEqual(messages,['READ_ONLY_FAILED_CASES_REQUEST_HTTP_403_'+expected+'_NO_CASE_WRITES'])
            self.assertNotIn('SYNTHETIC-TOKEN',''.join(messages))
            if header not in (None,'Gateway'):
                self.assertNotIn(header,''.join(messages))
    def test_get_http_failure_is_not_retried_or_logged_as_login_failure(self):
        from urllib.error import HTTPError
        error=HTTPError('https://example.invalid/SYNTHETIC-TOKEN',502,'SYNTHETIC-BODY',{},None)
        status,messages,calls,saved=self.invoke([dict(Success=True,Token='synthetic'),error])
        self.assertEqual(messages,['READ_ONLY_FAILED_CASES_REQUEST_HTTP_502_UNKNOWN_NO_CASE_WRITES'])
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
        for value,code in [(299,'INTERNAL'),(300,'HTTP_300_UNKNOWN'),(599,'HTTP_599_UNKNOWN'),(600,'INTERNAL'),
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

    def _trees(self, reviewed, head, changed=(), removed=(), compare=None, truncated=False):
        """A read() that answers the guard's three calls with synthetic trees."""
        from case_readonly_source_guard import protected_paths
        base = {path: 'blob-%d' % index for index, path in enumerate(sorted(protected_paths()))}
        executing = dict(base)
        for path in changed:
            executing[path] = 'blob-changed'
        for path in removed:
            executing.pop(path, None)
        def tree(mapping, readme):
            return dict(truncated=False, tree=[dict(path=k, type='blob', sha=v) for k, v in sorted(mapping.items())]
                        + [dict(path='README.md', type='blob', sha=readme)])
        calls = []
        def read(path, env):
            calls.append(path)
            if path.startswith('/commits/'):
                return self.GATE
            if path.startswith('/compare/'):
                return compare if compare is not None else dict(status='ahead', ahead_by=1, total_commits=1)
            if path.startswith('/git/trees/' + reviewed):
                return tree(base, 'readme-reviewed')
            if path.startswith('/git/trees/' + head):
                payload = tree(executing, 'readme-head')
                payload['truncated'] = truncated
                return payload
            raise AssertionError('unexpected read ' + path)
        return read, calls
    def test_reviewed_ancestor_without_protected_changes_passes(self):
        from case_readonly_source_guard import verify
        reviewed='a'*40; head='b'*40; env=dict(ReadOnly.env, READ_SOURCE_SHA=reviewed, GITHUB_SHA=head)
        read, calls = self._trees(reviewed, head)
        verify(env, read, now=NOW)
        self.assertEqual(calls, ['/commits/'+reviewed+'/status?per_page=100', '/compare/'+reviewed+'...'+head,
                                 '/git/trees/'+reviewed+'?recursive=1', '/git/trees/'+head+'?recursive=1'])
    def test_clean_merge_of_a_reviewed_head_passes(self):
        # The regression this guards: the compare endpoint returns no changed-file list for a
        # merge commit that introduces no tree change of its own. That must not read as a refusal
        # when the files the reader executes are byte-identical to the reviewed source.
        from case_readonly_source_guard import verify
        reviewed='a'*40; head='b'*40; env=dict(ReadOnly.env, READ_SOURCE_SHA=reviewed, GITHUB_SHA=head)
        read, calls = self._trees(reviewed, head, compare=dict(status='ahead', ahead_by=1, total_commits=1))
        verify(env, read, now=NOW)
        self.assertEqual(len(calls), 4)
    def test_protected_path_changed_after_review_is_refused(self):
        from case_readonly_source_guard import verify, protected_paths, Refusal
        reviewed='a'*40; head='b'*40; env=dict(ReadOnly.env, READ_SOURCE_SHA=reviewed, GITHUB_SHA=head)
        for name in protected_paths():
            with self.subTest(path=name):
                read, _ = self._trees(reviewed, head, changed=[name])
                with self.assertRaises(Refusal) as caught:
                    verify(env, read, now=NOW)
                self.assertEqual(caught.exception.code, 'PROTECTED_DELTA')
    def test_removed_protected_path_is_refused(self):
        from case_readonly_source_guard import verify, Refusal
        reviewed='a'*40; head='b'*40; env=dict(ReadOnly.env, READ_SOURCE_SHA=reviewed, GITHUB_SHA=head)
        read, _ = self._trees(reviewed, head, removed=['scripts/case_readonly.py'])
        with self.assertRaises(Refusal) as caught:
            verify(env, read, now=NOW)
        self.assertEqual(caught.exception.code, 'PROTECTED_DELTA')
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
        from case_readonly_source_guard import verify, Refusal
        reviewed='a'*40; head='b'*40; env=dict(ReadOnly.env, READ_SOURCE_SHA=reviewed, GITHUB_SHA=head)
        for payload in [dict(status='ahead', ahead_by=250, total_commits=250),
                        dict(status='ahead', ahead_by=3, total_commits=250),
                        dict(status='ahead', ahead_by=400, total_commits=400)]:
            with self.subTest(payload=(payload['ahead_by'], payload['total_commits'])):
                read, _ = self._trees(reviewed, head, compare=payload)
                with self.assertRaises(Refusal) as caught:
                    verify(env, read, now=NOW)
                self.assertEqual(caught.exception.code, 'INVENTORY')
    def test_truncated_tree_is_refused(self):
        from case_readonly_source_guard import verify, Refusal
        reviewed='a'*40; head='b'*40; env=dict(ReadOnly.env, READ_SOURCE_SHA=reviewed, GITHUB_SHA=head)
        read, _ = self._trees(reviewed, head, truncated=True)
        with self.assertRaises(Refusal) as caught:
            verify(env, read, now=NOW)
        self.assertEqual(caught.exception.code, 'INVENTORY')
    def test_non_ancestor_compare_is_refused(self):
        from case_readonly_source_guard import verify, Refusal
        reviewed='a'*40; head='b'*40; env=dict(ReadOnly.env, READ_SOURCE_SHA=reviewed, GITHUB_SHA=head)
        for payload in [dict(status='diverged', ahead_by=1, behind_by=1, total_commits=2),
                        dict(status='behind', ahead_by=0, behind_by=4, total_commits=4)]:
            with self.subTest(payload=payload['status']):
                read, _ = self._trees(reviewed, head, compare=payload)
                with self.assertRaises(Refusal) as caught:
                    verify(env, read, now=NOW)
                self.assertEqual(caught.exception.code, 'ANCESTOR')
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
        self.assertEqual(refused.stderr,'READ_ONLY_SOURCE_REFUSED_DAY_SCOPE\n')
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
