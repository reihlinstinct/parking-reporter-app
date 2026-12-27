"""Build the explicit REUSED_PHOTO acknowledgment for a nonvehicle issue member (#954).

The acknowledgment is bound to the exact history snapshot the run will use, the
original, the issue identity and the manifest. Building it is not owner authority:
the caller must have the owner's explicit approval to file this issue on a reused photo.
Same-issue replay and vehicle members are refused. Nothing here writes or sends anything.
"""
import copy

from multi_original_issue import scan_manifest
from report_issue_identity import warning
from issue_transport_lineage import PATH


class AckRefused(Exception):
    pass


def _need(ok, why):
    if not ok:
        raise AckRefused(why)


def acknowledged_approvals(manifests, approvals, *, archive_snapshot, ledger_snapshot, photo_oids, key_id, seed, password, transport_path=None):
    """Return a new approvals list. Reused nonvehicle members get their bound acknowledgment.

    Members whose evidence is not reused are returned unchanged (no unneeded Warning).
    An already held issue stops the whole build. A mismatch between the member lists refuses.
    """
    _need(len(manifests) == len(approvals) and manifests, 'manifest and approval lists differ')
    result = []
    for manifest, approval in zip(manifests, approvals):
        originals = manifest.get('originals') if isinstance(manifest, dict) else None
        _need(isinstance(originals, list) and originals and all(isinstance(o, dict) and isinstance(o.get('sha256'), str) for o in originals),
              'manifest has no usable originals')
        _need(approval.get('kind') == 'nonvehicle', 'acknowledgment only applies to a nonvehicle issue')
        state = scan_manifest(manifest, approval, snapshots=(archive_snapshot,ledger_snapshot), photo_oids=photo_oids,
                              key_id=key_id, seed=seed, password=password, transport_path=transport_path)
        _need(not state['sameIssueHeld'], 'same issue held; reconcile without replay')
        admission = copy.deepcopy(approval['admission'])
        if state['reused']:
            _need(isinstance(transport_path,str) and PATH.fullmatch(transport_path), 'exact transport path required')
            _need(transport_path not in archive_snapshot.entries, 'transport path already exists')
            _need('acknowledgment' not in admission, 'acknowledgment already present')
            admission['acknowledgment'] = warning(
                manifest['originals'][0]['sha256'], admission['issueIdentity'],
                admission['manifestSha256'], state['snapshot'])
        result.append(dict(copy.deepcopy(approval), admission=admission))
    return result
