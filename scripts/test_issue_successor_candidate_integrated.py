"""One disposable Git state machine, exact Stable history reader, no city bridge."""
import unittest
import socket
import urllib.request
from unittest.mock import patch
from base64 import b64decode
from dataclasses import replace

from owner_declared_successor import Held, Successor
from owner_declared_successor_integrated import HistoryReadback, plan
# Import the module, not its TestCase, to avoid collecting its tests twice.
import test_issue_successor_candidate_reader_contract as reader_fixtures


class SyntheticJourney:
    """Only fake reserve/start transport and filesystem writes to temp Git."""
    def __init__(self, fixture):
        self.f = fixture; self.calls = 0
        (fixture.root/fixture.start_path).unlink()
        fixture.archive = fixture.commit()
        self.storage = Successor(fixture.intent, now=lambda:0, attest=lambda *_:fixture.fence,
                                 read_snapshot=fixture.snapshot, encrypt=fixture.seal, mutate=self.mock_cas)

    def mock_cas(self, message):
        write = message['variables']['input']
        self.calls += 1
        assert write['expectedHeadOid'] == self.f.archive
        [add] = write['fileChanges']['additions']
        assert add['path'] == self.f.start_path
        self.f.put(add['path'], b64decode(add['contents']))
        self.f.archive = self.f.commit()
        return {'data': {'createCommitOnBranch': {'commit': {'oid': self.f.archive}}}}

    def start(self):
        self.storage.reserve(); self.storage.start()
        f = self.f
        self.started = f.snapshot()
        self.cipher = (f.root/f.start_path).read_bytes()
        return self.started

    def plan(self, **kwargs):
        f=self.f
        args=dict(started=self.started, current=f.snapshot(), predecessor_ciphertext=f.prior_block,
                  started_ciphertext=self.cipher, receipt_ciphertext=f.new_block, fence_digest=f.fence,
                  read_started=f.open, read_predecessor=f.read_binding,
                  verify_successor_receipt=f.read_binding, encrypt_completion=f.seal)
        return plan(f.intent, **(args|kwargs))

    def apply_in_temp_only(self, p):
        f=self.f
        self.assert_before(p)
        for path, value in p.additions: f.put(path,value)
        f.archive=f.commit()
        return f.snapshot()

    def assert_before(self,p):
        assert self.f.snapshot()==p.before

    def history(self, snapshot):
        f=self.f
        states=[f.scan_photo(snapshot.archive_oid, m) for m in (f.old,f.new)]
        return HistoryReadback(snapshot.archive_oid, snapshot.ledger_oid,
                               states[0]['sameIssueHeld'] and states[0]['reused'],
                               states[1]['sameIssueHeld'] and states[1]['reused'])


class IntegratedTest(unittest.TestCase):
    def setUp(self):
        attempts = []
        def forbid(*args, **kwargs):
            attempts.append('unexpected socket/HTTP operation')
            raise AssertionError('network is disabled for the composed test')

        def assert_no_attempts():
            self.assertEqual(attempts, [])

        self.addCleanup(assert_no_attempts)
        for target, member in ((socket, 'getaddrinfo'), (socket, 'create_connection'),
                               (socket.socket, 'connect'), (socket.socket, 'connect_ex'),
                               (socket.socket, 'sendto'), (urllib.request, 'urlopen'),
                               (urllib.request.OpenerDirector, 'open')):
            patcher = patch.object(target, member, forbid)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.f = reader_fixtures.StableReadContractTest()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.j = SyntheticJourney(self.f)

    def test_reserve_start_commit_and_exact_history_readback_with_same_hazard_held(self):
        self.j.start(); self.assertEqual(self.j.calls,2)
        before=self.f.scan_photo(self.f.archive,self.f.new)
        self.assertTrue(before['sameIssueHeld']); self.assertFalse(before['reused'])
        p=self.j.plan(); self.assertNotIn(self.f.prior_path,dict(p.additions))
        actual=self.j.apply_in_temp_only(p)
        self.assertTrue(p.verify_readback(actual.archive_oid,actual,inspect_history=self.j.history))
        self.assertEqual((self.f.root/self.f.prior_path).read_bytes(),self.f.prior_block)
        self.assertEqual(self.f.open((self.f.root/self.f.start_path).read_bytes())['state'],'complete')
        self.assertTrue(self.f.scan_photo(self.f.archive,self.f.old)['sameIssueHeld'])
        self.assertTrue(self.f.scan_photo(self.f.archive,self.f.new)['sameIssueHeld'])
        self.assertEqual(self.j.calls,2)
        with self.assertRaises(Held):self.j.plan(current=actual)

    def test_partial_and_unknown_effects_leave_started_and_predecessor_bytes_intact(self):
        self.j.start()
        p=self.f.open(self.f.new_block); p['record']['state']='created'; p['record']['photosAttached']=False
        partial=self.f.seal(p)
        def uncertain(_):raise TimeoutError('synthetic missing verified receipt')
        for kwargs in (dict(receipt_ciphertext=partial),dict(verify_successor_receipt=uncertain)):
            with self.subTest(kwargs=kwargs),self.assertRaises(Held):self.j.plan(**kwargs)
            self.assertEqual(self.f.snapshot(),self.j.started)
            self.assertEqual((self.f.root/self.f.start_path).read_bytes(),self.j.cipher)
            self.assertEqual((self.f.root/self.f.prior_path).read_bytes(),self.f.prior_block)
        self.assertEqual(self.j.calls,2)

    def test_lost_ack_or_bad_history_holds_even_after_offline_commit(self):
        self.j.start(); p=self.j.plan(); actual=self.j.apply_in_temp_only(p)
        for ack, observer in ((None,self.j.history),
                              (actual.archive_oid,lambda s:replace(self.j.history(s),new_photo_guard_confirmed=False)),
                              (actual.archive_oid,lambda s:replace(self.j.history(s),ledger_oid='0'*40))):
            with self.subTest(ack=ack),self.assertRaises(Held):p.verify_readback(ack,actual,inspect_history=observer)
        self.assertEqual((self.f.root/self.f.prior_path).read_bytes(),self.f.prior_block)
        self.assertEqual(self.j.calls,2)


if __name__ == '__main__':
    unittest.main()
