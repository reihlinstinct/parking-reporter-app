"""Offline status classification. This module cannot create or clear a hold."""
from dataclasses import dataclass

from owner_declared_successor import ExactIntent, OWNER_BASIS, is_hex, require


@dataclass(frozen=True)
class PredecessorObservation:
    issue: str
    hold_oid: str
    state: str
    predecessor_run: str
    owner_declaration_digest: str | None = None
    receipt_evidence_digest: str | None = None


@dataclass(frozen=True)
class BoundEvidence:
    source: str
    issue: str
    hold_oid: str
    predecessor_run: str
    successor_intent_digest: str
    evidence_digest: str


def _matches(verifier, expected, *arguments):
    try:
        actual = verifier(*arguments)
    except Exception:
        # Do not propagate a verifier error or try a fallback classification.
        return False
    return type(actual) is BoundEvidence and actual == expected


@dataclass(frozen=True)
class PreflightStatus:
    new_photo: bool
    prior_intake: str
    source: str
    next_gate: str
    can_submit: bool = False


def classify_for_review(intent, predecessor, *, photo_recognized_new,
                        verify_owner_declaration, verify_prior_receipt):
    """Negative facts and owner assertions never manufacture a verified receipt.

    A positive prior receipt can stop this successor route, but cannot by itself
    decide whether a separate new report is allowable. The caller must authenticate
    both verifiers and supply official exhibit identifiers to their private records.
    """
    require(type(intent) is ExactIntent and type(predecessor) is PredecessorObservation,
            'exact intent and canonical predecessor required')
    intent_digest = intent.digest()
    require(is_hex(predecessor.hold_oid, 40) and predecessor.issue == intent.issue
            and predecessor.hold_oid == intent.predecessor_blob
            and type(photo_recognized_new) is bool
            and isinstance(predecessor.predecessor_run, str)
            and predecessor.predecessor_run.isdecimal()
            and predecessor.predecessor_run != intent.run_id,
            'predecessor or new-photo observation does not bind')
    def expected(source, evidence_digest):
        return BoundEvidence(source, predecessor.issue, predecessor.hold_oid,
                             predecessor.predecessor_run, intent_digest, evidence_digest)

    if predecessor.receipt_evidence_digest is not None:
        if (is_hex(predecessor.receipt_evidence_digest, 64)
                and _matches(verify_prior_receipt,
                             expected('authenticated_prior_receipt', predecessor.receipt_evidence_digest),
                             predecessor, intent)):
            return PreflightStatus(photo_recognized_new, 'confirmed_prior_intake',
                                   'authenticated_prior_receipt', 'reconcile_separate_request')
        return PreflightStatus(photo_recognized_new, 'unresolved',
                               'unverified_prior_receipt', 'reconcile_predecessor')
    if predecessor.state != 'creating':
        return PreflightStatus(photo_recognized_new, 'unresolved',
                               'unexpected_predecessor_state', 'reconcile_predecessor')
    if (predecessor.owner_declaration_digest == intent.owner_assertion_sha256
            and _matches(verify_owner_declaration,
                         expected('authenticated_owner_declaration', predecessor.owner_declaration_digest),
                         predecessor, intent)):
        return PreflightStatus(photo_recognized_new, 'owner_declared_not_submitted',
                               OWNER_BASIS, 'reviewed_fence_and_exact_stable')
    return PreflightStatus(photo_recognized_new, 'unresolved',
                           'no_authenticated_intake_outcome', 'reconcile_predecessor')
