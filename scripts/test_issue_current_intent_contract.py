"""Offline synthetic model. No network, credentials, repo or filing code.

Models the invariants a proposed integration must meet, not a runnable route.
Trusted inputs are fixtures for independent attestation, privacy and operator
checks. In production those are authenticated before this transaction.
"""
from dataclasses import dataclass, replace
from hashlib import sha256
import json
import unittest


def h(value):
    return sha256(value.encode()).hexdigest()


class Refused(ValueError):
    pass


def need(condition):
    if not condition:
        raise Refused("synthetic intake prerequisite not met")


@dataclass(frozen=True)
class PriorHold:
    issue: str
    attempt: str
    payload_sha256: str
    exact_record_revision: str


@dataclass(frozen=True)
class Intent:
    issue: str
    intent: str
    payload_sha256: str
    source_sha256: str
    selected_sha256: str
    outgoing_sha256: str
    private_pin_sha256: str
    green_head: str
    route: str
    reporter_account: str
    not_after: int

    def commitment(self):
        return h('synthetic-new-intent-v1\0' + json.dumps(vars(self), sort_keys=True, separators=(',', ':')))


@dataclass(frozen=True)
class VerifiedNonIntake:
    # Synthetic stand-in for already-authenticated exact owner evidence;
    # missing email, absence of a number or terminal run state cannot make one.
    issue: str
    attempt: str
    held_revision: str
    through: int
    evidence_commitment: str


@dataclass(frozen=True)
class TrustedDecision:
    # These are test supplied, NOT fetched from the candidate package.
    approved_intent: str
    nonce: str
    non_intake_evidence_commitment: str
    protected_head: str
    exact_tree_privacy: str
    exact_native_review: bool
    approved_private_pin: str
    verified_evidence_chain: tuple
    writer_fence: str
    writer_domain: str
    route: str
    reporter_account: str

    def commitment(self):
        return h('synthetic-trusted-decision-v2\0' + json.dumps(vars(self), sort_keys=True, separators=(',', ':')))


@dataclass(frozen=True)
class IssueLedger:
    # A live design must coordinate this revision with ALL writers, not only
    # a second standalone file. This class is single-process synthetic state.
    revision: int
    prior: PriorHold
    writer_fence: str
    writer_domain: str = 'synthetic-single-shared-all-writers-domain'
    known_accepted_receipt: str | None = None
    new_intent: str | None = None
    new_payload: str | None = None
    new_state: str | None = None
    spent_nonce: str | None = None
    reserved_intent_commitment: str | None = None
    reserved_decision_commitment: str | None = None
    non_intake_through: int | None = None


def reserve_new_only(ledger, expected_revision, intent, proof, decision, now):
    """Pure transition for a future acknowledged, atomic, shared reservation."""
    need(expected_revision == ledger.revision)
    need(ledger.known_accepted_receipt is None and ledger.new_state is None and ledger.spent_nonce is None)
    need(type(proof) is VerifiedNonIntake and type(decision) is TrustedDecision)
    need(intent.issue == ledger.prior.issue == proof.issue)
    need(proof.attempt == ledger.prior.attempt and proof.held_revision == ledger.prior.exact_record_revision)
    need(proof.evidence_commitment == decision.non_intake_evidence_commitment and now <= proof.through)
    need(intent.intent != ledger.prior.attempt and intent.payload_sha256 != ledger.prior.payload_sha256)
    need(now < intent.not_after and intent.commitment() == decision.approved_intent and bool(decision.nonce))
    need(intent.green_head == decision.protected_head and decision.exact_tree_privacy == 'passed')
    need(decision.exact_native_review is True and decision.writer_fence == ledger.writer_fence)
    need(decision.writer_domain == ledger.writer_domain == 'synthetic-single-shared-all-writers-domain')
    need(intent.route == decision.route == 'synthetic-existing-green-route')
    need(intent.reporter_account == decision.reporter_account == 'synthetic-original-authority')
    need(intent.private_pin_sha256 == decision.approved_private_pin)
    need((intent.source_sha256, intent.selected_sha256, intent.outgoing_sha256) == decision.verified_evidence_chain)
    return replace(ledger, revision=ledger.revision + 1, new_intent=intent.intent,
                   new_payload=intent.payload_sha256, new_state='reserved', spent_nonce=decision.nonce,
                   reserved_intent_commitment=intent.commitment(),
                   reserved_decision_commitment=decision.commitment(), non_intake_through=proof.through)


def record_attempt_started(ledger, expected_revision, intent, current_decision, now):
    """Recheck freshly vouched-for scope and the shared fence before marking uncertainty.

    The caller must independently reconstruct current_decision from authoritative
    protected sources at this stage, then atomically persist this transition in
    the same all-writers ledger. The synthetic model cannot authenticate it.
    """
    need(expected_revision == ledger.revision and ledger.new_state == 'reserved')
    need(ledger.known_accepted_receipt is None)
    need((intent.intent, intent.payload_sha256) == (ledger.new_intent, ledger.new_payload))
    need(intent.commitment() == ledger.reserved_intent_commitment)
    need(now < intent.not_after and type(ledger.non_intake_through) is int and now <= ledger.non_intake_through)
    need(type(current_decision) is TrustedDecision)
    need(current_decision.commitment() == ledger.reserved_decision_commitment)
    need(current_decision.approved_intent == ledger.reserved_intent_commitment and
         current_decision.nonce == ledger.spent_nonce)
    need(current_decision.writer_domain == ledger.writer_domain == 'synthetic-single-shared-all-writers-domain')
    need(current_decision.writer_fence == ledger.writer_fence)
    # Future live create would be permitted only after acknowledged persistence
    # of this uncertainty hold. This module has no effect boundary.
    return replace(ledger, revision=ledger.revision + 1, new_state='effect-uncertain')


class FakeIssueCAS:
    """Test double for the existing two-tree/exact-object ACK contract.

    It deliberately uses one path per issue and whole immutable tree snapshots.
    This is not a production adapter. Its one-process hold cannot establish
    a durable cross-worker fence after a real transport failure.
    """
    def __init__(self, row):
        self.row = row
        self.path = 'api-issues/' + row.prior.issue + '.aesgcm'
        self._archive = {self.path: self.oid(row)}
        self._ledger = {'synthetic-existing-ledger': 'f'*40}
        self.local_unknown = False

    @staticmethod
    def oid(row):
        # An opaque fake object ID, not a Git blob implementation.
        return h(repr(row))[:40]

    def snapshot(self):
        return (tuple(sorted(self._archive.items())), tuple(sorted(self._ledger.items())))

    def save(self, prior_snapshot, row, *, lose_ack=False):
        need(not self.local_unknown and prior_snapshot == self.snapshot())
        need(row.revision == self.row.revision + 1 and row.prior is self.row.prior)
        old = self._archive[self.path]
        new = self.oid(row)
        need(old != new)
        self.row = row
        self._archive[self.path] = new
        if lose_ack:
            self.local_unknown = True
            raise Refused('synthetic save acknowledgement unavailable')
        return self.path, old, new


def verified_receipt(row, revision, intent, receipt, explicitly_verified):
    need(revision == row.revision and row.new_state == 'effect-uncertain')
    need(row.reserved_intent_commitment == intent.commitment())
    need(explicitly_verified is True and isinstance(receipt,str) and bool(receipt.strip()))
    return replace(row, revision=row.revision+1, new_state='accepted', known_accepted_receipt=receipt)


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.hold = PriorHold(h('stable issue'), 'old-attempt', h('prior body'), h('prior record'))
        self.ledger = IssueLedger(9, self.hold, h('global writer fence'))
        self.intent = Intent(self.hold.issue, 'current request', h('current exact body'),
                             h('source'), h('selected'), h('outgoing'), h('private pin'),
                             h('green head'), 'synthetic-existing-green-route',
                             'synthetic-original-authority', 100)
        self.proof = VerifiedNonIntake(self.hold.issue, self.hold.attempt, self.hold.exact_record_revision,
                                        95, h('authenticated existing attestation'))
        self.decision = TrustedDecision(self.intent.commitment(), 'nonce-1', self.proof.evidence_commitment,
                                        self.intent.green_head, 'passed', True, self.intent.private_pin_sha256,
                                        (self.intent.source_sha256, self.intent.selected_sha256,
                                         self.intent.outgoing_sha256), self.ledger.writer_fence,
                                        self.ledger.writer_domain, self.intent.route, self.intent.reporter_account)

    def call(self, *, ledger=None, rev=9, intent=None, proof=True, decision=None, now=90):
        return reserve_new_only(ledger or self.ledger, rev, intent or self.intent,
                                self.proof if proof is True else proof, decision or self.decision, now)

    def test_new_exact_intent_does_not_reopen_or_change_prior_hold(self):
        n = self.call()
        self.assertIs(n.prior, self.ledger.prior)
        self.assertEqual((n.new_intent,n.new_payload,n.new_state),
                         (self.intent.intent,self.intent.payload_sha256,'reserved'))
        self.assertEqual((self.ledger.revision,self.ledger.new_state),(9,None))

    def test_renaming_old_body_or_copying_old_identity_is_refused(self):
        for kwargs in ({'payload_sha256':self.hold.payload_sha256},{'intent':self.hold.attempt}):
            intent=replace(self.intent,**kwargs)
            with self.subTest(kwargs=kwargs), self.assertRaises(Refused):
                self.call(intent=intent,decision=replace(self.decision,approved_intent=intent.commitment()))

    def test_rewording_or_changing_issue_without_exact_authority_refuses(self):
        for kwargs in ({'payload_sha256':h('new unapproved words')},{'issue':h('different issue')}):
            with self.subTest(kwargs=kwargs), self.assertRaises(Refused):
                self.call(intent=replace(self.intent,**kwargs))

    def test_no_or_wrong_nonintake_and_existing_acceptance_refuses(self):
        for v in (None,replace(self.proof,held_revision=h('other revision')),replace(self.proof,attempt='other')):
            with self.subTest(v=v), self.assertRaises(Refused): self.call(proof=v)
        with self.assertRaises(Refused): self.call(ledger=replace(self.ledger,known_accepted_receipt='synthetic case'))
        with self.assertRaises(Refused): self.call(now=96)

    def test_privacy_flag_review_identity_and_private_custody_are_exact(self):
        for kwargs in ({'exact_tree_privacy':'wrapper-green'},{'exact_native_review':False},
                       {'protected_head':h('wrong head')},{'approved_private_pin':h('wrong pin')},
                       {'verified_evidence_chain':(h('source'),h('other'),h('outgoing'))}):
            with self.subTest(kwargs=kwargs), self.assertRaises(Refused):
                self.call(decision=replace(self.decision,**kwargs))

    def test_no_route_account_escalation_even_with_corresponding_binding(self):
        for key in ('route','reporter_account'):
            intent=replace(self.intent,**{key:'synthetic-unapproved-alternative'})
            altered=replace(self.decision,approved_intent=intent.commitment(),**{key:'synthetic-unapproved-alternative'})
            with self.subTest(key=key), self.assertRaises(Refused): self.call(intent=intent,decision=altered)

    def test_stale_writer_or_fence_refused(self):
        with self.assertRaises(Refused): self.call(rev=8)
        with self.assertRaises(Refused): self.call(ledger=replace(self.ledger,writer_fence=h('changed fence')))

    def test_uncertain_effect_refuses_duplicate_and_never_releases_old_hold(self):
        reserved=self.call()
        pending=record_attempt_started(reserved,reserved.revision,self.intent,self.decision,92)
        self.assertIs(pending.prior,self.hold)
        self.assertEqual(pending.new_state,'effect-uncertain')
        with self.assertRaises(Refused): self.call(ledger=pending,rev=pending.revision)
        with self.assertRaises(Refused): record_attempt_started(pending,pending.revision,self.intent,self.decision,93)

    def test_start_refuses_full_intent_mutation_with_same_body_and_id(self):
        reserved=self.call()
        for field in ('source_sha256','selected_sha256','outgoing_sha256','private_pin_sha256',
                      'green_head','route','reporter_account','issue'):
            mutated=replace(self.intent,**{field:h('different current '+field)})
            new_decision=replace(self.decision,approved_intent=mutated.commitment())
            with self.subTest(field=field), self.assertRaises(Refused):
                record_attempt_started(reserved,reserved.revision,mutated,new_decision,92)

    def test_start_refuses_stale_privacy_review_authority_and_fence(self):
        reserved=self.call()
        for kwargs in ({'exact_tree_privacy':'wrapper-green'},{'exact_native_review':False},
                       {'approved_private_pin':h('other')},{'writer_fence':h('changed fence')},
                       {'nonce':'another nonce'},{'non_intake_evidence_commitment':h('other attestation')}):
            with self.subTest(kwargs=kwargs), self.assertRaises(Refused):
                record_attempt_started(reserved,reserved.revision,self.intent,replace(self.decision,**kwargs),92)
        with self.assertRaises(Refused):
            record_attempt_started(reserved,reserved.revision-1,self.intent,self.decision,92)
        for changed in (replace(reserved,writer_fence=h('changed fence')),
                        replace(reserved,known_accepted_receipt='accepted elsewhere')):
            with self.assertRaises(Refused):
                record_attempt_started(changed,changed.revision,self.intent,self.decision,92)

    def test_start_refuses_expiry_or_unknown_authority(self):
        reserved=self.call()
        with self.assertRaises(Refused):
            record_attempt_started(reserved,reserved.revision,self.intent,self.decision,96)
        extended=replace(self.proof,through=102)
        reserved_again=self.call(proof=extended)
        with self.assertRaises(Refused):
            record_attempt_started(reserved_again,reserved_again.revision,self.intent,self.decision,100)
        with self.assertRaises(Refused):
            record_attempt_started(reserved,reserved.revision,self.intent,None,92)

    def test_shared_domain_required_at_reserve_and_start(self):
        other='synthetic-isolated-sibling-store'
        with self.assertRaises(Refused):
            self.call(ledger=replace(self.ledger,writer_domain=other),
                      decision=replace(self.decision,writer_domain=other))
        reserved=self.call()
        with self.assertRaises(Refused):
            record_attempt_started(replace(reserved,writer_domain=other),reserved.revision,
                                   self.intent,replace(self.decision,writer_domain=other),92)
        self.assertEqual(reserved.new_state,'reserved')
        self.assertIs(reserved.prior,self.hold)


    def test_shared_cas_competitors_and_complete_snapshot_guard(self):
        store=FakeIssueCAS(self.ledger)
        shared_snapshot=store.snapshot()
        first=self.call()
        other_intent=replace(self.intent,intent='other current request',payload_sha256=h('other current body'))
        other_decision=replace(self.decision,approved_intent=other_intent.commitment(),nonce='nonce-2')
        competing=self.call(intent=other_intent,decision=other_decision)
        self.assertEqual(store.save(shared_snapshot,first),(store.path,store.oid(self.ledger),store.oid(first)))
        with self.assertRaises(Refused): store.save(shared_snapshot,competing)
        self.assertIs(store.row.prior,self.hold)
        pinned_again=store.snapshot()
        started=record_attempt_started(first,first.revision,self.intent,self.decision,93)
        store._ledger['another-path']='9'*40  # unrelated writer invalidates complete snapshot
        with self.assertRaises(Refused): store.save(pinned_again,started)
        self.assertEqual(store.row.new_state,'reserved')

    def test_current_repository_writer_fence_checks_exact_fake_ack_and_both_trees(self):
        # Test-only use of the existing helper, never the issue store adapter,
        # endpoint, production credentials, or a live tree lookup.
        from issue_writer_fence import WriterFence
        from live_batch_input import InvalidBatch
        store=FakeIssueCAS(self.ledger)
        initial=store.snapshot()
        fence=WriterFence(dict(initial[0]),dict(initial[1]))
        fence.check(dict(initial[0]),dict(initial[1]))
        reserved=self.call()
        _,prev,new=store.save(initial,reserved)
        fence.acknowledge(self.hold.issue,prev,new)
        exact=store.snapshot()
        fence.check(dict(exact[0]),dict(exact[1]))
        for index in (0,1):
            drift=list(map(dict,exact)); drift[index]['unrelated-fake-path']='1'*40
            with self.subTest(index=index), self.assertRaises(InvalidBatch):
                fence.check(*drift)
        self.assertIs(store.row.prior,self.hold)

    def test_ambiguous_start_save_or_receipt_never_permits_second_attempt(self):
        store=FakeIssueCAS(self.ledger)
        first=self.call(); store.save(store.snapshot(),first)
        pinned_again=store.snapshot()
        started=record_attempt_started(first,first.revision,self.intent,self.decision,93)
        with self.assertRaises(Refused): store.save(pinned_again,started,lose_ack=True)
        self.assertTrue(store.local_unknown)
        self.assertEqual(store.row.new_state,'effect-uncertain')
        self.assertIs(store.row.prior,self.hold)
        for receipt, auth in ((None,False),('opaque response',False),('',True)):
            with self.subTest(receipt=receipt,auth=auth), self.assertRaises(Refused):
                verified_receipt(store.row,store.row.revision,self.intent,receipt,auth)
        with self.assertRaises(Refused): self.call(ledger=store.row,rev=store.row.revision)
        with self.assertRaises(Refused): store.save(pinned_again,started)
        self.assertEqual(store.row.new_state,'effect-uncertain')


if __name__ == '__main__':
    unittest.main()
