"""Owner-side staging sequence. No CLI, credentials, or dispatch operation."""
import base64
from dataclasses import dataclass

from issue_ack_transport_producer import prepare_upload
from issue_transport_lineage import LedgerRevision, reuse_coordinates
from live_batch_input import need


@dataclass(frozen=True)
class StagedPins:
    private_ref: str
    private_path: str
    outer_sha256: str
    ledger_ref: str


def stage_owner_upload(package, *, archive_snapshot, ledger_snapshot, path, key_id, seed,
                       password, archive_root, read_heads, read_revision, read_encrypted,
                       write_git, fence):
    """Use caller-owned, authorized Git Data ports; return pins only after readback.

    write_git(endpoint, payload, status, method) is the existing bounded private
    archive adapter. read_revision(commit) returns (ArchiveRevision, root_tree_oid)
    from trusted provider metadata; read_encrypted(ref, path, sha256) uses the
    existing immutable digest-pinned fetcher. A failed write is never retried.
    Caller establishes approval and holds an exclusive writer lease across stages.
    """
    upload = prepare_upload(package, archive_snapshot=archive_snapshot,
                            ledger_snapshot=ledger_snapshot, transport_path=path,
                            key_id=key_id, seed=seed, password=password)
    base, ledger = upload.archive_base, upload.ledger_base
    fence()
    need(tuple(read_heads()) == (base, ledger), 'acknowledged heads changed')
    parent, root = read_revision(base)
    need(parent.commit == base and parent.entries == archive_snapshot.entries and root == archive_root,
         'archive parent readback differs')
    result = write_git('git/blobs', dict(content=base64.b64encode(upload.ciphertext).decode(),
                                        encoding='base64'), 201, 'POST')
    need(result.get('sha') == upload.blob_oid, 'exact ciphertext blob was not staged')
    tree = write_git('git/trees', dict(base_tree=root, tree=[dict(path=upload.transport_path,
                     mode='100644', type='blob', sha=upload.blob_oid)]), 201, 'POST')['sha']
    child_sha = write_git('git/commits', dict(message='Stage one encrypted approved filing package',
                           tree=tree, parents=[base]), 201, 'POST')['sha']
    child, child_tree = read_revision(child_sha)
    need(child.commit == child_sha and child_tree == tree, 'new archive object readback differs')
    # Verify the immutable object before publishing its ref, then repeat against
    # the exact current refs. No unexpected delta can receive usable dispatch pins.
    frozen_ledger = LedgerRevision(ledger)
    reuse_coordinates(approved_archive=parent, approved_ledger=frozen_ledger,
        live_archive=child, live_ledger=frozen_ledger, transport_path=upload.transport_path,
        pinned_blob_oid=upload.blob_oid)
    ciphertext = read_encrypted(child_sha, upload.transport_path, upload.ciphertext_sha256)
    upload.verify_readback(archive_parent=parent, ledger_parent=frozen_ledger, child=child,
                           ledger_now=frozen_ledger, ciphertext=ciphertext)
    fence()
    need(tuple(read_heads()) == (base, ledger), 'writer moved before archive advance')
    advanced = write_git('git/refs/heads/main', dict(sha=child_sha, force=False), 200, 'PATCH')
    need(advanced.get('object', {}).get('sha') == child_sha, 'archive advance not acknowledged')
    fence()
    observed = tuple(read_heads())
    need(observed == (child_sha, ledger), 'archive or ledger moved after upload')
    saved_child, saved_tree = read_revision(observed[0])
    need(saved_tree == child_tree, 'published tree differs from staged tree')
    ciphertext = read_encrypted(observed[0], upload.transport_path, upload.ciphertext_sha256)
    upload.verify_readback(archive_parent=parent, ledger_parent=frozen_ledger, child=saved_child,
                           ledger_now=LedgerRevision(observed[1]), ciphertext=ciphertext)
    need(tuple(read_heads()) == observed, 'archive or ledger moved during readback')
    return StagedPins(child_sha, upload.transport_path, upload.ciphertext_sha256, ledger)
