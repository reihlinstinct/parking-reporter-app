import unittest
from dataclasses import replace
from issue_transport_lineage import ArchiveRevision, LedgerRevision, reuse_coordinates


class Lineage(unittest.TestCase):
    def test_exact_transport_only(self):
        source = ArchiveRevision('a'*40, ('f'*40,), {'claim': ('100644','blob','c'*40,20)})
        ledger = LedgerRevision('d'*40)
        path = 'batches/test-only/input.zip.enc'
        entry = ('100644','blob','e'*40,40)
        live = ArchiveRevision('b'*40, (source.commit,), {**source.entries,path:entry})
        kw = dict(approved_archive=source,approved_ledger=ledger,live_archive=live,live_ledger=ledger,
                  transport_path=path,pinned_blob_oid='e'*40)
        self.assertEqual(reuse_coordinates(**kw),(source.commit,ledger.commit))
        cases = {
            'same tree, unrelated parent':dict(live_archive=replace(live,parents=('4'*40,))),
            'extra intervening commit':dict(live_archive=replace(live,parents=('2'*40,))),
            'merge commit':dict(live_archive=replace(live,parents=(source.commit,'3'*40))),
            'identical ledger contents but different commit':dict(live_ledger=LedgerRevision('1'*40)),
            'swapped roles':dict(live_archive=ledger,live_ledger=live),
            'upload replacement':dict(approved_archive=replace(source,entries={**source.entries,path:entry})),
            'wrong blob':dict(pinned_blob_oid='9'*40),
            'second package':dict(live_archive=replace(live,entries={**live.entries,'other':entry})),
            'claim movement':dict(live_archive=replace(live,entries={path:entry})),
            'symlink':dict(live_archive=replace(live,entries={**live.entries,path:('120000','blob','e'*40,40)})),
            'wrong path':dict(transport_path='batches/other/input.zip.enc'),
        }
        for name, overrides in cases.items():
            with self.subTest(name=name), self.assertRaises(ValueError):
                reuse_coordinates(**(kw|overrides))
