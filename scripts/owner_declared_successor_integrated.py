"""Offline successor finalization plan compatible with the versioned reader.

This supersedes the hypothetical old-slot replacement planner. There is no
executing writer, no workflow and no municipal transport in this module.
"""
from dataclasses import asdict, dataclass

from owner_declared_successor import OWNER_BASIS, RECORD_PREFIX, Snapshot, blob_oid, is_hex, require
from owner_declared_successor_reader_contract import inspect_link, verified


@dataclass(frozen=True, repr=False)
class IntegratedPlan:
    before: Snapshot
    additions: tuple
    expected_archive: tuple

    def verify_readback(self, acknowledged_oid, current, *, inspect_history):
        require(is_hex(acknowledged_oid, 40) and acknowledged_oid != self.before.archive_oid,
                'finalization acknowledgment unknown; hold without retry')
        require(type(current) is Snapshot and current.archive_oid == acknowledged_oid
                and current.ledger_oid == self.before.ledger_oid
                and current.ledger_entries == self.before.ledger_entries
                and current.archive() == dict(self.expected_archive),
                'finalization readback uncertain; hold without retry')
        # The callback must use the same immutable ref pair we just checked and
        # run the exact approved legacy reader independently for both photo inputs.
        evidence = verified(inspect_history, current)
        require(type(evidence) is HistoryReadback and evidence.archive_oid == current.archive_oid
                and evidence.ledger_oid == current.ledger_oid
                and evidence.old_photo_guard_confirmed is True
                and evidence.new_photo_guard_confirmed is True,
                'both photo lineages must remain held in exact history; no retry')
        return True


@dataclass(frozen=True)
class HistoryReadback:
    archive_oid: str
    ledger_oid: str
    old_photo_guard_confirmed: bool
    new_photo_guard_confirmed: bool


def plan(intent, *, started, current, predecessor_ciphertext, started_ciphertext,
         receipt_ciphertext, fence_digest, read_started, read_predecessor,
         verify_successor_receipt, encrypt_completion):
    """Prepare exactly two additions, never deleting or replacing the old hold.

    Two files move in the same commit: the new receipt at `api-issues/<new id>.aesgcm`, and the
    successor slot itself, which leaves its `started` ciphertext for the completion record. The
    predecessor's hold is the one that is only added beside; the successor slot is replaced in
    place, and the history test pins that.

    Independent live writer-inventory/fence attestation, a reviewed protected
    runtime and actual privacy clearance are release prerequisites. Equality of
    these observations and one-ref expected-head CAS are not cross-ref atomicity.
    """
    require(type(started) is Snapshot and type(current) is Snapshot and started == current,
            'archive or ledger moved since start; hold without retry')
    for cipher in (predecessor_ciphertext, started_ciphertext, receipt_ciphertext):
        require(type(cipher) is bytes and cipher.startswith(RECORD_PREFIX)
                and len(RECORD_PREFIX) + 43 < len(cipher) <= 1024 * 1024,
                'private ciphertext required')
    linked = inspect_link(intent, snapshot=current, predecessor_ciphertext=predecessor_ciphertext,
                          started_ciphertext=started_ciphertext, receipt_ciphertext=receipt_ciphertext,
                          fence_digest=fence_digest, read_started=read_started,
                          read_predecessor=read_predecessor,
                          verify_successor_receipt=verify_successor_receipt)
    finished = verified(encrypt_completion, {
        'schemaVersion': 1, 'basis': OWNER_BASIS, 'noReplay': True, 'state': 'complete',
        'intent': asdict(intent), 'intentSha256': intent.digest(),
        'operatorFenceSha256': fence_digest, 'startedRecordOid': linked['started_oid'],
        'receiptCiphertextSha256': linked['receipt_digest'], 'receiptCanonicalPath': linked['candidate_receipt_slot'],
        'priorArchiveOid': current.archive_oid, 'ledgerOid': current.ledger_oid,
    })
    require(type(finished) is bytes and finished.startswith(RECORD_PREFIX)
            and len(RECORD_PREFIX) + 43 < len(finished) <= 1024 * 1024,
            'private completion ciphertext required')
    oid = blob_oid(finished)
    require(oid not in (intent.predecessor_blob, linked['started_oid'], blob_oid(receipt_ciphertext)),
            'completed successor is not a distinct encrypted record')
    additions = ((linked['candidate_receipt_slot'], receipt_ciphertext), (linked['started_slot'], finished))
    expected = current.archive()
    require(linked['prior_slot'] not in dict(additions), 'cannot replace the predecessor slot')
    expected.update((path, blob_oid(value)) for path, value in additions)
    return IntegratedPlan(current, additions, tuple(sorted(expected.items())))
