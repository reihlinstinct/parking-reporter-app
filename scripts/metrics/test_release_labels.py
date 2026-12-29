import io
import json
import unittest
from unittest.mock import Mock
from urllib.error import HTTPError
from urllib.request import Request

from release_labels import REPO, UnverifiedLabels, release_label

SHA = 'a' * 40
OTHER = 'b' * 40


class Response(io.BytesIO):
    def __init__(self, rows, *, link=''):
        super().__init__(json.dumps(rows).encode())
        self.headers = {'Link': link}


def row(sha=SHA, name='release'):
    return {'merge_commit_sha': sha, 'merged_at': '2026-01-01T00:00:00Z',
            'base': {'ref':'main', 'repo':{'full_name': REPO}}, 'labels':[{'name':name}]}


class ReleaseLabelsTests(unittest.TestCase):
    def run_lookup(self, inputs):
        reader = Mock(side_effect=inputs)
        sleeper = Mock()
        return reader, sleeper, lambda: release_label(REPO, SHA, 'dummy', open_=reader, sleep=sleeper)

    def test_one_request_and_release_only_for_exact_candidate(self):
        reader, wait, decision = self.run_lookup([Response([row(OTHER), row(name='other')])])
        self.assertFalse(decision())
        reader.assert_called_once()
        wait.assert_not_called()
        req = reader.call_args.args[0]
        self.assertIsInstance(req, Request)
        self.assertTrue(req.full_url.endswith('/commits/'+SHA+'/pulls?per_page=100'))
        _, _, decision = self.run_lookup([Response([row()])]); self.assertTrue(decision())

    def test_ambiguous_paged_or_unrelated_results_fail_closed(self):
        for response in (Response([row(OTHER)]), Response([row(),row()]), Response([row()], link='x; rel="next"')):
            reader, wait, decision = self.run_lookup([response])
            with self.assertRaises(UnverifiedLabels): decision()
            reader.assert_called_once(); wait.assert_not_called()

    def test_primary_quota_does_not_retry_or_treat_as_missing_label(self):
        reader, wait, decision = self.run_lookup([HTTPError('https://example.invalid',403,'private',
                                                  {'Retry-After':'2','X-RateLimit-Remaining':'0'},None)])
        with self.assertRaisesRegex(UnverifiedLabels, 'primary_quota'): decision()
        reader.assert_called_once(); wait.assert_not_called()

    def test_short_secondary_then_success_and_long_wait_refuses(self):
        def quota(timeout): return HTTPError('https://example.invalid',429,'private',{'Retry-After':str(timeout)},None)
        reader, wait, decision = self.run_lookup([quota(2), Response([row()])]); self.assertTrue(decision())
        self.assertEqual(reader.call_count,2); wait.assert_called_once_with(2)
        reader, wait, decision = self.run_lookup([quota(80)])
        with self.assertRaises(UnverifiedLabels): decision()
        reader.assert_called_once(); wait.assert_not_called()

    def test_invalid_result_is_not_no_label_but_empty_result_is(self):
        _, _, decision = self.run_lookup([Response({'labels':[]})])
        with self.assertRaises(UnverifiedLabels): decision()
        _, _, decision = self.run_lookup([Response([])]); self.assertFalse(decision())
