"""Aggregate reservation for ONE untouched original legitimately shared by approved cases.

Two or more distinct municipal cases can carry the same untouched original photo (distinct
vehicles visible in one frame). No cropping, re-encoding or per-vehicle identity keys: the
claim identity stays the original's own SHA-256, exactly where the single route would put it,
so the read-only history check keeps holding it with no relaxation. The aggregate is created
fresh inside ONE batch with the underlying claim's create-only first save and is never
reopened, resumed or extended afterwards. Every member case is held independently: its
approved manifest, progress and receipt lives in its own slot, and every save persists the
WHOLE aggregate through the underlying claim's exact-revision compare-and-swap, so a failed
or uncertain write poisons the group, stops the batch and keeps every prior hold.

Slot count is bounded by the batch group limit, so the whole aggregate always stays far
below the underlying claim's record size cap. No CLI, credentials, network or retry here.
"""
import copy
import re

from approved_report import canonical
from live_batch_input import need


def envelope_state(cases):
    """Top-level aggregate state, derived from the slot states on every save - never stored
    independently, so it cannot drift from the per-case truth. Matches the single-route claim
    vocabulary: reserved until any member starts, complete only when EVERY member is complete."""
    states = {record.get('state') for record in cases.values()}
    if states == {'complete'}:
        return 'complete'
    if states == {'reserved'}:
        return 'reserved'
    return 'in-progress'


class SharedOriginalClaim:
    """One durable group reservation; per-case views write their own slot only."""

    def __init__(self, claim, original_sha256, run_id, slots):
        need(callable(getattr(claim, 'save', None)), 'shared original claim port refused')
        need(isinstance(original_sha256, str) and
             re.fullmatch('[0-9a-f]{64}', original_sha256) is not None, 'shared original identity refused')
        need(isinstance(run_id, str) and 0 < len(run_id) <= 100, 'shared original run refused')
        need(isinstance(slots, dict) and len(slots) >= 2, 'shared original slots refused')
        self._manifests = {}
        for report_id, record in slots.items():
            need(isinstance(report_id, str) and isinstance(record, dict) and
                 record.get('schemaVersion') == 1 and record.get('state') == 'reserved' and
                 record.get('runId') == run_id and record.get('noReplay') is True and
                 isinstance(record.get('manifest'), dict) and
                 record['manifest']['report']['reportId'] == report_id, 'shared original slot refused')
            self._manifests[report_id] = canonical(record['manifest'])
        self._claim, self._created, self._poisoned = claim, False, False
        # schemaVersion 2 distinguishes the aggregate envelope from the single-route records
        # (schemaVersion 1); each case slot inside stays a plain version-1 case record.
        self._aggregate = dict(schemaVersion=2, sharedOriginalSha256=original_sha256, runId=run_id,
                               state=envelope_state(slots), noReplay=True, cases=copy.deepcopy(slots),
                               note='one aggregate reservation for one untouched original shared by '
                                    'distinct approved cases; each case is held independently')

    def create(self):
        """Create-only first save of the whole group; a refusal leaves no orphan."""
        need(not self._created and not self._poisoned, 'shared original reservation refused')
        try:
            self._claim.save(copy.deepcopy(self._aggregate))
        except BaseException:
            self._poisoned = True
            raise
        self._created = True

    def slot(self, report_id):
        """The live per-case record; the caller mutates it and persists through the view."""
        need(report_id in self._manifests, 'shared original case refused')
        return self._aggregate['cases'][report_id]

    def view(self, report_id):
        need(report_id in self._manifests, 'shared original case refused')
        return _CaseView(self, report_id)

    def _save_slot(self, report_id, record):
        need(self._created and not self._poisoned,
             'shared original claim held after uncertain persistence')
        try:
            need(isinstance(record, dict) and record.get('schemaVersion') == 1 and
                 record.get('runId') == self._aggregate['runId'] and record.get('noReplay') is True and
                 isinstance(record.get('manifest'), dict) and
                 record['manifest']['report']['reportId'] == report_id and
                 canonical(record['manifest']) == self._manifests[report_id],
                 'shared original case identity changed')
            aggregate = copy.deepcopy(self._aggregate)
            aggregate['cases'][report_id] = copy.deepcopy(record)
            aggregate['state'] = envelope_state(aggregate['cases'])
            self._claim.save(aggregate)
        except BaseException:
            self._poisoned = True
            raise
        self._aggregate = aggregate


class _CaseView:
    """perform-compatible claim view bound to one case slot of one aggregate."""

    def __init__(self, aggregate, report_id):
        self._aggregate, self._report_id = aggregate, report_id

    def save(self, record):
        self._aggregate._save_slot(self._report_id, record)
