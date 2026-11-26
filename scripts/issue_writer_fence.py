"""Inactive immutable-tree write fence allowing only this run's exact issue CAS writes.

Checks complete path/object identity maps, not commit counts or assumed sequential writers.
The production adapter must read current complete trees and call acknowledge only after the
claim backend verifies its exact ciphertext Git blob acknowledgment.
"""
import copy
import re
from live_batch_input import need

class WriterFence:
    def __init__(self, archive, ledger):
        self.archive=copy.deepcopy(archive);self.ledger=copy.deepcopy(ledger)
        self._valid(self.archive);self._valid(self.ledger)
    def _valid(self,tree):
        need(isinstance(tree,dict) and all(isinstance(p,str) and isinstance(oid,str) and
             re.fullmatch('[0-9a-f]{40}',oid) for p,oid in tree.items()),'complete immutable tree required')
    def acknowledge(self,identity,previous,new_oid):
        need(re.fullmatch('[0-9a-f]{64}',identity or '') and re.fullmatch('[0-9a-f]{40}',new_oid or ''),
             'issue write acknowledgment invalid')
        path='api-issues/'+identity+'.aesgcm'
        need(self.archive.get(path)==previous,'issue write revision changed')
        self.archive[path]=new_oid
    def check(self,archive,ledger):
        self._valid(archive);self._valid(ledger)
        need(archive==self.archive and ledger==self.ledger,'private writer fence moved')
