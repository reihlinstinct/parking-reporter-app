from dataclasses import replace
import unittest

from owner_declared_successor import ExactIntent, Held
from owner_declared_successor_preflight import BoundEvidence, PredecessorObservation, classify_for_review


class PreflightTest(unittest.TestCase):
    def setUp(self):
        self.new_intent = ExactIntent('a'*64, 'b'*40, 'c'*64, 'd'*64, 'e'*64,
                                      'f'*64, 'a'*40, '1'*64, '2'*64, '43', 50)
        self.prior = PredecessorObservation(self.new_intent.issue, 'b'*40, 'creating', '42')

    def status(self, p=None, *, owner=False, receipt=False, owner_verify=None, receipt_verify=None):
        p = p or self.prior
        def proof(source, digest):
            return BoundEvidence(source, p.issue, p.hold_oid, p.predecessor_run,
                                 self.new_intent.digest(), digest)
        return classify_for_review(
            self.new_intent, p, photo_recognized_new=True,
            verify_owner_declaration=owner_verify or (lambda *_: proof(
                'authenticated_owner_declaration', p.owner_declaration_digest) if owner else None),
            verify_prior_receipt=receipt_verify or (lambda *_: proof(
                'authenticated_prior_receipt', p.receipt_evidence_digest) if receipt else None),
        )

    def test_missing_confirmation_holds_without_claiming_filed_or_not_filed(self):
        value = self.status()
        self.assertTrue(value.new_photo)
        self.assertEqual(value.prior_intake, 'unresolved')
        self.assertFalse(value.can_submit)

    def test_owner_declared_is_kept_distinct_from_municipal_evidence(self):
        p = replace(self.prior, owner_declaration_digest=self.new_intent.owner_assertion_sha256)
        self.assertEqual(self.status(p).prior_intake, 'unresolved')
        v = self.status(p, owner=True)
        self.assertEqual(v.prior_intake, 'owner_declared_not_submitted')
        self.assertEqual(v.next_gate, 'reviewed_fence_and_exact_stable')
        self.assertFalse(v.can_submit)

    def test_receipt_verifier_wins_over_declaration_and_uncertain_receipt_holds(self):
        p = replace(self.prior, owner_declaration_digest=self.new_intent.owner_assertion_sha256,
                    receipt_evidence_digest='4'*64)
        self.assertEqual(self.status(p, owner=True).source, 'unverified_prior_receipt')
        v = self.status(p, owner=True, receipt=True)
        self.assertEqual(v.prior_intake, 'confirmed_prior_intake')
        self.assertEqual(v.next_gate, 'reconcile_separate_request')
        self.assertFalse(v.can_submit)

    def test_wrong_hazard_or_reusing_old_run_is_rejected(self):
        for p in (replace(self.prior, issue='9'*64), replace(self.prior, hold_oid='1'*40),
                  replace(self.prior, predecessor_run=self.new_intent.run_id)):
            with self.subTest(p=p), self.assertRaises(Held):
                self.status(p)

    def test_verifier_failure_or_boolean_is_not_authenticated_evidence(self):
        def broken(*args):
            raise OSError('synthetic data must not reach the caller')

        p = replace(self.prior, owner_declaration_digest='1'*64, receipt_evidence_digest='4'*64)
        for verify in (broken, lambda *_: True):
            with self.subTest(verify=verify):
                result = self.status(p, owner=True, receipt_verify=verify)
                self.assertEqual(result.source, 'unverified_prior_receipt')
                self.assertFalse(result.can_submit)
                result = self.status(replace(p, receipt_evidence_digest=None), owner_verify=verify)
                self.assertEqual(result.prior_intake, 'unresolved')
                self.assertFalse(result.can_submit)

    def test_wrong_source_claim_predecessor_run_and_successor_digest_are_held(self):
        p = replace(self.prior, receipt_evidence_digest='4'*64)
        valid = BoundEvidence('authenticated_prior_receipt', p.issue, p.hold_oid, p.predecessor_run,
                              self.new_intent.digest(), p.receipt_evidence_digest)
        for proof in (replace(valid, source='authenticated_owner_declaration'),
                      replace(valid, issue='8'*64), replace(valid, hold_oid='2'*40),
                      replace(valid, predecessor_run='41'), replace(valid, successor_intent_digest='8'*64),
                      replace(valid, evidence_digest='9'*64)):
            with self.subTest(proof=proof):
                result = self.status(p, receipt_verify=lambda *_: proof)
                self.assertEqual(result.prior_intake, 'unresolved')
                self.assertFalse(result.can_submit)

    def test_state_not_creating_is_not_disposition_authority(self):
        p = replace(self.prior, state='complete', owner_declaration_digest='1'*64)
        self.assertEqual(self.status(p, owner=True).source, 'unexpected_predecessor_state')
        self.assertFalse(self.status(p, owner=True).can_submit)


if __name__ == '__main__':
    unittest.main()
