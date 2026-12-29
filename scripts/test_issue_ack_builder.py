"""Synthetic tests for the REUSED_PHOTO acknowledgment builder (#954). No real data."""
import copy
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import issue_ack_builder as B

H = lambda c: c * 64
MANIFEST = dict(originals=[dict(sha256=H('a'))])
APPROVAL = dict(kind='nonvehicle', stableIssueId='synthetic-issue-1',
                admission=dict(issueIdentity=H('b'), manifestSha256=H('c')))


def build(state, approval=APPROVAL):
    with patch.object(B, 'scan_manifest', return_value=state):
        return B.acknowledged_approvals([MANIFEST], [approval], archive_snapshot=SimpleNamespace(entries={}), ledger_snapshot=SimpleNamespace(entries={}), photo_oids={},
                                        key_id='k', seed=b's', password=b'p', transport_path='batches/test-only/input.zip.enc')


class AckBuilderTest(unittest.TestCase):
    def test_reused_original_gets_bound_acknowledgment(self):
        out = build(dict(snapshot=H('d'), reused=True, sameIssueHeld=False))
        self.assertEqual(out[0]['admission']['acknowledgment'], dict(
            code='REUSED_PHOTO', originalSha256=H('a'), issueIdentity=H('b'),
            manifestSha256=H('c'), evidenceSnapshot=H('d')))
        self.assertNotIn('acknowledgment', APPROVAL['admission'])

    def test_input_is_not_mutated_and_output_shares_nothing(self):
        approval = dict(APPROVAL, admission=dict(APPROVAL['admission'], nested=dict(x=[1])))
        before = copy.deepcopy(approval)
        for reused in (True, False):
            out = build(dict(snapshot=H('d'), reused=reused, sameIssueHeld=False), approval)
            self.assertEqual(approval, before)
            out[0]['admission']['nested']['x'].append(2)
            self.assertEqual(approval, before)

    def test_fresh_original_is_unchanged(self):
        out = build(dict(snapshot=H('d'), reused=False, sameIssueHeld=False))
        self.assertEqual(out[0], APPROVAL)

    def test_same_issue_held_refuses(self):
        with self.assertRaises(B.AckRefused):
            build(dict(snapshot=H('d'), reused=True, sameIssueHeld=True))

    def test_vehicle_member_refuses(self):
        with self.assertRaises(B.AckRefused):
            build(dict(snapshot=H('d'), reused=True, sameIssueHeld=False), dict(APPROVAL, kind='vehicle'))

    def test_existing_acknowledgment_refuses(self):
        approval = dict(APPROVAL, admission=dict(APPROVAL['admission'], acknowledgment={}))
        with self.assertRaises(B.AckRefused):
            build(dict(snapshot=H('d'), reused=True, sameIssueHeld=False), approval)

    def test_manifest_without_originals_refuses(self):
        for bad in (dict(originals=[]), dict(), dict(originals=[dict()]), dict(originals='x')):
            with patch.object(B, 'scan_manifest', return_value=dict(snapshot=H('d'), reused=True, sameIssueHeld=False)):
                with self.assertRaises(B.AckRefused):
                    B.acknowledged_approvals([bad], [APPROVAL], archive_snapshot=None, ledger_snapshot=None, photo_oids={}, key_id='k', seed=b's', password=b'p')

    def test_list_mismatch_refuses(self):
        with self.assertRaises(B.AckRefused):
            B.acknowledged_approvals([MANIFEST], [], archive_snapshot=None, ledger_snapshot=None, photo_oids={}, key_id='k', seed=b's', password=b'p')


if __name__ == '__main__':
    unittest.main()
