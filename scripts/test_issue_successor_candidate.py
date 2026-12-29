import base64
import json
import threading
import unittest

from owner_declared_successor import (ARCHIVE_REF, LEDGER_REF, OWNER_BASIS, RECORD_PREFIX, REPO,
                                      ExactIntent, Held, Snapshot, Successor, archive_cas_payload,
                                      blob_oid, read_fenced_snapshot)


class Transport:
    def __init__(self, intent):
        self.path = 'api-issues/' + intent.issue + '.aesgcm'
        self.next = 'api-issue-successors/' + intent.issue + '.aesgcm'
        self.entries = {self.path: intent.predecessor_blob, 'evidence/unrelated': 'f' * 40}
        self.archive = '1' * 40
        self.ledger = '2' * 40
        self.calls = 0
        self.records = []
        self.lock = threading.Lock()
        self.rendezvous = None
        self.fault = None

    def read(self):
        with self.lock:
            return Snapshot(self.archive, self.ledger, tuple(sorted(self.entries.items())), (("ledger.json", "d"*40),))

    def encrypt(self, record):
        self.records.append(record)
        return RECORD_PREFIX + b'0' * 48 + json.dumps(record).encode()

    def mutate(self, payload):
        expected = payload['variables']['input']
        if self.rendezvous:
            self.rendezvous.wait(timeout=2)
        with self.lock:
            self.calls += 1
            if expected['expectedHeadOid'] != self.archive:
                return {'errors': [{'type': 'STALE_DATA'}]}
            assert expected['branch'] == {'repositoryNameWithOwner': REPO, 'branchName': ARCHIVE_REF.split('/')[-1]}
            [addition] = expected['fileChanges']['additions']
            assert addition['path'] == self.next
            self.entries[self.next] = blob_oid(base64.b64decode(addition['contents']))
            self.archive = f'{self.calls+2:040x}'
            if self.fault == 'lost-ack':
                raise TimeoutError('synthetic')
            if self.fault == 'changed-ledger':
                self.ledger = '0' * 40
            if self.fault == 'other-writer':
                self.entries['evidence/unrelated'] = '0' * 40
            return {'data': {'createCommitOnBranch': {'commit': {'oid': self.archive}}}}


class SuccessorTest(unittest.TestCase):
    def setUp(self):
        self.intent = ExactIntent(*('a'*64, 'b'*40, 'c'*64, 'd'*64, 'e'*64, 'f'*64, 'a'*40,
                                    '1'*64, '2'*64, '1', 10))
        self.backend = Transport(self.intent)
        self.fence = '4' * 64
        self.clock = 0

    def attest(self, intent, basis, snapshot):
        self.assertEqual((intent, basis), (self.intent, OWNER_BASIS))
        return self.fence

    def controller(self):
        return Successor(self.intent, now=lambda: self.clock, attest=self.attest,
                         read_snapshot=self.backend.read, encrypt=self.backend.encrypt,
                         mutate=self.backend.mutate)

    def test_preserves_old_active_bytes_and_owner_provenance(self):
        c=self.controller(); c.reserve(); c.start()
        self.assertEqual(self.backend.entries[self.backend.path], self.intent.predecessor_blob)
        self.assertEqual([r['state'] for r in self.backend.records], ['reserved','started'])
        for r in self.backend.records:
            self.assertEqual(r['basis'], OWNER_BASIS)
            self.assertNotIn('municipalNonIntake',r)
            self.assertTrue(r['noReplay'])
        with self.assertRaises(Held): c.start()
        self.assertEqual(self.backend.calls,2)

    def test_existing_successor_never_resumes_in_new_worker(self):
        self.controller().reserve()
        with self.assertRaises(Held): self.controller().reserve()
        with self.assertRaises(Held): self.controller().start()
        self.assertEqual(self.backend.calls,1)

    def test_lost_ack_poison_and_no_repeat(self):
        self.backend.fault='lost-ack'; c=self.controller()
        with self.assertRaisesRegex(Held,'do not retry'): c.reserve()
        with self.assertRaises(Held): c.reserve()
        with self.assertRaises(Held): c.start()
        with self.assertRaises(Held): self.controller().reserve()
        self.assertEqual(self.backend.calls,1)

    def test_missing_fence_rejects_without_write(self):
        self.fence=None
        with self.assertRaises(Held): self.controller().reserve()
        self.assertEqual(self.backend.calls,0)

    def test_expired_intent_and_missing_old_hold_reject(self):
        self.clock=10
        with self.assertRaises(Held): self.controller().reserve()
        self.clock=0; del self.backend.entries[self.backend.path]
        with self.assertRaises(Held): self.controller().reserve()
        self.assertEqual(self.backend.calls,0)

    def test_no_start_on_ledger_change(self):
        c=self.controller(); c.reserve(); self.backend.ledger='3'*40
        with self.assertRaises(Held): c.start()
        self.backend.ledger='2'*40
        with self.assertRaises(Held): c.start()
        self.assertEqual(self.backend.calls,1)

    def test_readback_rejects_unrelated_tree_change_or_other_ref_change(self):
        for fault in ('other-writer','changed-ledger'):
            with self.subTest(fault=fault):
                self.backend=Transport(self.intent); self.backend.fault=fault
                with self.assertRaisesRegex(Held,'do not retry'): self.controller().reserve()
                self.assertEqual(self.backend.calls,1)

    def test_two_writers_only_one_cas_qualifies(self):
        self.backend.rendezvous=threading.Barrier(2); results=[]
        def attempt():
            try: results.append(self.controller().reserve())
            except Held: results.append(None)
        threads=[threading.Thread(target=attempt) for _ in range(2)]
        for t in threads: t.start()
        for t in threads: t.join(3)
        self.assertEqual(len(results),2)
        self.assertEqual(sum(r is not None for r in results),1)
        self.assertEqual(self.backend.calls,2)

    def test_no_old_claim_write_from_private_graphql_adapter(self):
        with self.assertRaises(Held):
            archive_cas_payload('1'*40,self.backend.path,RECORD_PREFIX+b'0'*48)


    def test_snapshot_adapter_requires_both_reads_match_and_ledger_is_complete(self):
        stable = [(ARCHIVE_REF,'1'*40), (LEDGER_REF,'2'*40)]
        maps = [self.backend.entries, {'ledger.json':'3'*40}]
        snap = read_fenced_snapshot({}, heads=lambda env: stable, trees=lambda env: maps)
        self.assertEqual(snap.archive(), self.backend.entries)
        moved = iter((stable, [(ARCHIVE_REF,'1'*40), (LEDGER_REF,'3'*40)]))
        with self.assertRaisesRegex(Held, 'moved'):
            read_fenced_snapshot({}, heads=lambda env: next(moved), trees=lambda env: maps)
        with self.assertRaisesRegex(Held, 'ledger'):
            read_fenced_snapshot({}, heads=lambda env: stable,
                                 trees=lambda env: [self.backend.entries, {'unrelated':'3'*40}])

    def test_snapshot_adapter_refuses_a_pair_of_the_wrong_refs(self):
        maps = [self.backend.entries, {'ledger.json':'3'*40}]
        for pair in ([(LEDGER_REF,'1'*40), (ARCHIVE_REF,'2'*40)],
                     [(ARCHIVE_REF,'1'*40), ('refs/heads/other','2'*40)],
                     [(ARCHIVE_REF,'1'*40), (LEDGER_REF,'2'*40), (ARCHIVE_REF,'3'*40)],
                     [(ARCHIVE_REF,'1'*40), (LEDGER_REF,'not-a-sha')]):
            with self.subTest(pair=pair), self.assertRaises(Held):
                read_fenced_snapshot({}, heads=lambda env, p=pair: p, trees=lambda env: maps)


if __name__=='__main__': unittest.main()
