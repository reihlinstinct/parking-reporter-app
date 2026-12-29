"""Inert same-hazard successor read contract; this module cannot publish or dispatch.

Legacy single-photo issue IDs include the original photo. Preserve the predecessor
at its own canonical slot and verify the new receipt against its own real binding.
The stable hazard remains the same and is still held by the deployed scanner.
"""
from dataclasses import asdict, dataclass
from hashlib import sha256

from owner_declared_successor import (
    OWNER_BASIS, ExactIntent, Held, Snapshot, blob_oid, is_hex, opaque_path, require,
)


@dataclass(frozen=True)
class ClaimBinding:
    issue_oid: str
    hazard_id: str
    manifest_digest: str
    original: str
    outgoing: str
    run_id: str
    complete_receipt: bool


def verified(callback, *args):
    """Run one authenticated storage observation, holding instead of surfacing its failure.

    Public because the integrated writer calls it for both the history and the completion
    observation; the reader contract owns the seam, so both sides go through this one helper.
    """
    try:
        return callback(*args)
    except Exception:
        raise Held('authenticated storage observation unavailable') from None


def _verify_started(intent, snapshot, started_ciphertext, read_started, fence_digest):
    entries = snapshot.archive()
    slot = opaque_path('api-issue-successors', intent.issue)
    require(type(started_ciphertext) is bytes and entries.get(slot) == blob_oid(started_ciphertext),
            'started successor bytes do not match the authenticated slot')
    value = verified(read_started, started_ciphertext)
    required = {'schemaVersion': 1, 'basis': OWNER_BASIS, 'noReplay': True,
                'state': 'started', 'intent': asdict(intent), 'intentSha256': intent.digest(),
                'operatorFenceSha256': fence_digest, 'ledgerOid': snapshot.ledger_oid}
    require(type(value) is dict and set(value) == set(required) | {'priorArchiveOid'}
            and type(value.get('schemaVersion')) is int and value.get('noReplay') is True
            and all(value.get(k) == v for k, v in required.items())
            and is_hex(value.get('priorArchiveOid'), 40)
            and value.get('priorArchiveOid') != snapshot.archive_oid,
            'successor is not an authenticated started state for this intent')
    return slot, blob_oid(started_ciphertext)


def inspect_link(intent, *, snapshot, predecessor_ciphertext, started_ciphertext,
                 receipt_ciphertext, fence_digest, read_started, read_predecessor,
                 verify_successor_receipt):
    """Read and cross-check two individual photo bindings for one stable hazard.

    `read_started` and `read_predecessor` must authenticate/decrypt exact bytes;
    `verify_successor_receipt` must independently verify exact submitted intake,
    attachment, effect/run evidence and the legacy compatible manifest wrapper.
    The fence digest here is a pin, not a validated writer fence or authority.
    """
    require(type(intent) is ExactIntent and type(snapshot) is Snapshot,
            'exact intent and complete snapshot required')
    require(is_hex(fence_digest, 64), 'verified writer fence pin required')
    entries = snapshot.archive(); prior_path = opaque_path('api-issues', intent.issue)
    require(type(predecessor_ciphertext) is bytes and
            entries.get(prior_path) == intent.predecessor_blob == blob_oid(predecessor_ciphertext),
            'predecessor bytes do not match the authenticated canonical slot')
    slot, started_oid = _verify_started(intent, snapshot, started_ciphertext, read_started, fence_digest)
    old = verified(read_predecessor, predecessor_ciphertext)
    new = verified(verify_successor_receipt, receipt_ciphertext)
    require(type(old) is ClaimBinding and type(new) is ClaimBinding,
            'both photo-specific claim bindings must be authenticated')
    for item in (old, new):
        require(all(is_hex(v, 64) for v in (item.issue_oid, item.manifest_digest, item.original, item.outgoing))
                and isinstance(item.hazard_id, str) and bool(item.hazard_id)
                and isinstance(item.run_id, str) and bool(item.run_id), 'claim binding shape unavailable')
    require(old.issue_oid == intent.issue and new.issue_oid != old.issue_oid
            and old.hazard_id == new.hazard_id and old.run_id != new.run_id
            and old.original != new.original and old.outgoing != new.outgoing,
            'same hazard and distinct bound photos and runs required')
    require(new.complete_receipt is True and type(receipt_ciphertext) is bytes and
            (new.manifest_digest, new.original, new.outgoing, new.run_id) == (
                intent.manifest_sha256, intent.original_sha256, intent.outgoing_sha256, intent.run_id),
            'receipt does not bind the exact new approved manifest, photos and run')
    proposed_receipt_slot = opaque_path('api-issues', new.issue_oid)
    require(proposed_receipt_slot not in entries, 'new receipt slot already occupied; reconcile')
    # Diagnostics only: no payload for an executing transport, no mutation, and
    # no instruction to the legacy admission gate to release a canonical hold.
    return {'prior_slot': prior_path, 'started_slot': slot, 'started_oid': started_oid,
            'candidate_receipt_slot': proposed_receipt_slot,
            'receipt_digest': sha256(receipt_ciphertext).hexdigest(),
            'same_hazard_remains_held': True}
