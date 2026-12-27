"""Offline candidate: compare typed, trusted commit/tree observations, never package assertions."""
from dataclasses import dataclass
import re

SHA = re.compile(r'[0-9a-f]{40}\Z')
PATH = re.compile(r'batches/[A-Za-z0-9][A-Za-z0-9_-]{0,79}/input\.zip\.enc\Z')


@dataclass(frozen=True)
class ArchiveRevision:
    commit: str
    parents: tuple
    entries: dict


@dataclass(frozen=True)
class LedgerRevision:
    commit: str


def reuse_coordinates(*, approved_archive, approved_ledger, live_archive, live_ledger,
                      transport_path, pinned_blob_oid):
    """Return the same bound coordinates, or stop. Named args disallow role swapping."""
    if not isinstance(approved_archive, ArchiveRevision) or not isinstance(live_archive, ArchiveRevision):
        raise ValueError('archive roles required')
    if not isinstance(approved_ledger, LedgerRevision) or not isinstance(live_ledger, LedgerRevision):
        raise ValueError('ledger roles required')
    if not all(SHA.fullmatch(x) and x != '0'*40 for x in (approved_archive.commit,
               live_archive.commit, approved_ledger.commit, live_ledger.commit, pinned_blob_oid)):
        raise ValueError('exact immutable revision required')
    if not PATH.fullmatch(transport_path):
        raise ValueError('exact approved package path required')
    if approved_ledger.commit != live_ledger.commit:
        raise ValueError('ledger revision changed')
    if live_archive.parents != (approved_archive.commit,) or live_archive.commit == approved_archive.commit:
        raise ValueError('archive is not the exact direct transport child')
    if transport_path in approved_archive.entries:
        raise ValueError('transport upload must be a new path')
    added = live_archive.entries.get(transport_path)
    if (not isinstance(added, tuple) or len(added) != 4 or
            added[:3] != ('100644', 'blob', pinned_blob_oid) or
            type(added[3]) is not int or added[3] <= 0):
        raise ValueError('transport object differs from pin')
    if {k:v for k,v in live_archive.entries.items() if k != transport_path} != approved_archive.entries:
        raise ValueError('archive changed beyond the pinned upload')
    return approved_archive.commit, approved_ledger.commit
