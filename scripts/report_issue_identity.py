"""Pure identity/admission proposal. No live caller, persistence, credentials or effects.

A reused photo is evidence, not necessarily a duplicate complaint. Vehicle issues use a real
plate. Nonvehicle issues use a stable explicitly created opaque issue ID, never a fake plate
in the municipal payload. Unknown effect outcomes for the SAME issue remain held.
"""
import hashlib
import hmac
import json
import re

from live_batch_input import need

HEX = re.compile('[0-9a-f]{64}\\Z')
ISSUE = re.compile('[A-Za-z0-9][A-Za-z0-9_-]{0,79}\\Z')
# Plated municipal categories admitted on the issue route: parking (1144/1145),
# abandoned vehicle (1068) and private-parking obstruction (4418). Extending this
# set is a reviewed boundary change; these categories are vehicle-only.
PARKING = frozenset({'1144','1145','1068','4418'})


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def issue_identity(original_sha, *, key_id, seed, kind, category, real_plate=None, issue_id=None, plate_class='regular'):
    """Evidence SHA stays separate. Never infer kind from a missing plate alone.

    Future callers must resolve the authoritative municipal category semantics, independently
    verify real plates and explicitly create/persist issue_id. This module does not authenticate
    a category or treat these arguments as owner authority. Legacy identities need migration.
    """
    need(isinstance(key_id,str) and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.-]{0,63}',key_id) and
         isinstance(seed,bytes) and len(seed)>=16, 'guard key refused')
    def sign(value):
        encoded=json.dumps(value,sort_keys=True,separators=(',',':')).encode()
        return hmac.new(seed,encoded,hashlib.sha256).hexdigest()
    need(isinstance(original_sha,str) and HEX.fullmatch(original_sha), 'original identity refused')
    need(isinstance(category,str) and re.fullmatch('[1-9][0-9]{0,9}',category), 'category refused')
    if kind=='vehicle':
        need(category in PARKING and issue_id is None and isinstance(real_plate,str) and
             re.fullmatch('[0-9]{7,8}|[0-9]{2}-[0-9]{3}-[0-9]{2}|[0-9]{3}-[0-9]{2}-[0-9]{3}',real_plate) and
             plate_class=='regular', 'real vehicle identity refused')
        plate=real_plate.replace('-','')
        return sign(dict(domain='parking-report/photo-vehicle/v1',key_id=key_id,photo_sha256=original_sha,plate=plate))
    need(kind=='nonvehicle' and category not in PARKING and real_plate is None and
         plate_class=='regular' and isinstance(issue_id,str) and ISSUE.fullmatch(issue_id),
         'nonvehicle identity refused')
    # Category/text are NOT part of identity: changing them cannot quietly reset a held issue.
    return sign(dict(domain='parking-report/photo-issue/v1',key_id=key_id,photo_sha256=original_sha,issue=issue_id))


def warning(original_sha, identity, manifest_sha, evidence_snapshot):
    need(all(isinstance(v,str) and HEX.fullmatch(v) for v in (original_sha,identity,manifest_sha,evidence_snapshot)),
         'reuse warning binding refused')
    return dict(code='REUSED_PHOTO',originalSha256=original_sha,issueIdentity=identity,
                manifestSha256=manifest_sha,evidenceSnapshot=evidence_snapshot)


def admit(*, kind, original_sha, identity, manifest_sha, evidence_snapshot,
          evidence_reused, same_issue_held, acknowledgment=None):
    """Warn only for reused NONVEHICLE evidence, never for same-issue replay or corrupt input.

    Acknowledgment equality is a binding check, not proof of owner permission. Caller must
    establish conscious intent separately and validate historical inputs/legacy aliases.
    Vehicle evidence reuse alone is fine when identity differs, no Warning override of plates.
    """
    need(kind in {'vehicle','nonvehicle'} and type(evidence_reused) is bool and type(same_issue_held) is bool,
         'admission state refused')
    need(not same_issue_held, 'same issue held; reconcile without replay')
    bound=warning(original_sha,identity,manifest_sha,evidence_snapshot)
    if kind=='nonvehicle' and evidence_reused:
        # A non-vehicle request is its own issue: one photo may carry several of them, so reuse is
        # a Warning that reserves and files, not a refusal (user ruling 2026-11-15 and 2026-12-15).
        # The warning still binds the evidence it was raised for, and an acknowledgment that does
        # not match that binding is refused rather than ignored. The binding cannot be computed
        # before the run (evidenceSnapshot is a history digest), so requiring it here would make
        # every non-vehicle reuse unfileable.
        if acknowledgment is None:
            return dict(outcome='warning',mayReserve=True,warning=bound)
        if acknowledgment != bound:
            return dict(outcome='warning',mayReserve=False,warning=bound)
        return dict(outcome='acknowledged-warning',mayReserve=True,warning=bound)
    need(acknowledgment is None, 'unexpected reuse acknowledgment')
    return dict(outcome='ready',mayReserve=True)
