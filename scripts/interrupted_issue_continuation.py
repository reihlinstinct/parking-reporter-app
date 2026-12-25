"""Inactive, one-issue continuation state machine for interrupted issue batches.

No CLI, transport, authority check implementation, or live activation. Adapters must
independently verify source, prior effects, custody, owner authority and CAS writes.
Do not use the filing path as a recovery adapter or change an issue's identity.
"""
import copy
import hashlib
import re

from approved_report import canonical, normalize
from live_batch_input import need
from supervised_api_trial import attachable_receipt


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def hex_id(value, size):
    return isinstance(value, str) and re.fullmatch(r'[a-f0-9]{%d}' % size, value) is not None


def establish_plan(issue, revision, claim, *, action, proved, case_inventory=None):
    """Return exact reviewable data, not permission. `proved` is a verified bundle digest.

    `case_inventory` is a complete, exact case's independently verified manifest of
    attached photo digests, not an email, empty UI, status label or failed query.
    The execution verifier is required to qualify both `proved` and the inventory.
    """
    need(hex_id(issue, 64) and hex_id(revision, 40) and hex_id(proved, 64), 'invalid continuation identity')
    need(isinstance(claim, dict) and set(claim) == {'schemaVersion', 'noReplay', 'issue', 'record'} and
         claim['schemaVersion'] == 3 and claim['noReplay'] is True and
         isinstance(claim['issue'], dict) and claim['issue'].get('issueIdentity') == issue,
         'exact issue journal required')
    rec = claim['record']
    need(isinstance(rec, dict) and rec.get('schemaVersion') == 1 and rec.get('noReplay') is True and
         isinstance(rec.get('runId'), str) and 0 < len(rec['runId']) <= 100, 'invalid original claim')
    manifest, frozen = normalize(rec.get('manifest'))
    need(claim['issue'].get('manifestSha256') == hashlib.sha256(frozen.encode()).hexdigest(), 'manifest binding changed')
    hashes = [p['sha256'] for p in manifest['report']['photos']]
    photos = rec.get('photos')
    need(isinstance(photos, list) and len(photos) == len(hashes) and
         all(isinstance(row, dict) and set(row) == {'sha256', 'state'} and row['sha256'] == expected and
             row['state'] in {'pending', 'attaching', 'attached'} for row, expected in zip(photos, hashes)),
         'photo journal mismatch')
    states = [row['state'] for row in photos]
    ordinal = {'attached': 0, 'attaching': 1, 'pending': 2}
    need(states == sorted(states, key=ordinal.__getitem__) and states.count('attaching') <= 1,
         'original photo states out of order')
    # The previous controller writes 'creating' before calling the municipality. It can
    # also stop after that call, so even a missing receipt does not prove non-intake.
    uncertain_proved_absent = []
    if action in {'complete_reserved', 'abort_reserved'}:
        need(rec['state'] == 'reserved' and rec.get('case') is None and
             'municipalCreateAccepted' not in rec and 'photosAttached' not in rec and
             all(s == 'pending' for s in states) and case_inventory is None,
             'cannot continue a possible create')
        present = []
        case = None
    elif action == 'attach_only':
        case = rec.get('case')
        need(rec['state'] in {'created', 'attaching'} and rec.get('municipalCreateAccepted') is True and
             rec.get('photosAttached') is False and attachable_receipt(case) and
             (rec['state'] != 'created' or all(s == 'pending' for s in states)), 'known attachable case required')
        need(isinstance(case_inventory, dict) and set(case_inventory) == {'case', 'attached', 'proof'} and
             case_inventory['case'] == case and hex_id(case_inventory['proof'], 64) and
             isinstance(case_inventory['attached'], list) and
             all(hex_id(x, 64) for x in case_inventory['attached']), 'exact case inventory required')
        present = case_inventory['attached']
        need(len(set(present)) == len(present) and set(present) <= set(hashes) and
             {h for h, state in zip(hashes, states) if state == 'attached'} <= set(present),
             'inventory conflicts with durable receipt')
        # An old attaching checkpoint alone proves neither absence nor presence.
        # Only the complete, independently qualified case inventory may classify it.
        uncertain_proved_absent = [h for h, state in zip(hashes, states)
                                  if state == 'attaching' and h not in present]
    else:
        raise ValueError('unknown continuation action')
    return dict(action=action, issue=issue, priorRevision=revision, claimSha256=digest(claim),
                priorRunId=rec['runId'], manifestSha256=claim['issue']['manifestSha256'],
                approvedProof=proved, municipalCase=copy.deepcopy(case), knownPresent=list(present),
                missing=[h for h in hashes if h not in present],
                priorUncertainProvedAbsent=uncertain_proved_absent, inventory=copy.deepcopy(case_inventory))


def execute(plan, claim, *, verify, current, journal, api):
    """Execute at most one exact continuation; a timeout never authorizes replay.

    The `journal` must enforce create-only at a fixed path keyed by the issue, and
    exact acknowledged CAS thereafter. `verify` must independently qualify the
    expected plan and authority and re-verify the live writer/proof on every phase.
    `current(issue)` returns the verified canonical source revision/claim.
    No port is implemented here. An attachment adapter needs no create capability.
    """
    supplied = canonical(plan)
    p = copy.deepcopy(plan)
    rederived = establish_plan(p['issue'], p['priorRevision'], claim, action=p['action'],
                               proved=p['approvedProof'], case_inventory=p['inventory'])
    need(canonical(rederived) == supplied, 'continuation plan changed')
    report = copy.deepcopy(claim['record']['manifest']['report'])
    expected = digest(p)
    if p['action'] == 'attach_only':
        need(not callable(getattr(api, 'create', None)), 'attachment adapter must not expose create')
    if p['action'] == 'complete_reserved':
        need(callable(getattr(api, 'create', None)) and callable(getattr(api, 'attach', None)),
             'reserved continuation adapter incomplete')
    if p['action'] == 'abort_reserved':
        need(api is None, 'abort must not expose municipal effects')
    case = copy.deepcopy(p['municipalCase'])
    record = dict(schemaVersion=1, issue=p['issue'], noReplay=True, plan=p, planSha256=expected,
                  state='opened', case=case, attached=list(p['knownPresent']), currentPhoto=None)

    def guard(phase):
        need(canonical(p) == supplied and canonical(plan) == supplied, 'continuation plan changed')
        revision, live = current(p['issue'])
        need(revision == p['priorRevision'] and digest(live) == p['claimSha256'], 'original claim moved')
        need(verify(copy.deepcopy(p), phase) is True, 'continuation prerequisites unavailable')

    def checkpoint(state, photo=None):
        nonlocal revision
        record.update(state=state, currentPhoto=photo)
        old = revision
        next_revision = journal.save(p['issue'], old, copy.deepcopy(record))
        need(hex_id(next_revision, 40) and next_revision != old, 'continuation CAS not acknowledged')
        revision = next_revision

    guard('before_reservation')
    # First call MUST be create-only. It holds this issue on any subsequent error.
    revision = None
    checkpoint('opened')
    if p['action'] == 'abort_reserved':
        guard('before_abort')
        checkpoint('aborted')
        return copy.deepcopy(record)
    if p['action'] == 'complete_reserved':
        checkpoint('creating')
        guard('before_create')
        case = api.create(copy.deepcopy(report))
        need(attachable_receipt(case), 'continuation create outcome uncertain')
        record['case'] = copy.deepcopy(case)
        checkpoint('created')
    for photo in report['photos']:
        if photo['sha256'] not in p['missing']:
            continue
        checkpoint('attaching', photo['sha256'])
        # The proof gate must requalify the authoritative negative inventory for a
        # previously uncertain photo at the point of effect, not accept a generic retry.
        if photo['sha256'] in p['priorUncertainProvedAbsent']:
            guard('before_attachment_proved_absent')
        else:
            guard('before_attachment')
        need(api.attach(copy.deepcopy(case), copy.deepcopy(report), copy.deepcopy(photo)) is True,
             'continuation attachment outcome uncertain')
        record['attached'].append(photo['sha256'])
        checkpoint('attached', photo['sha256'])
    checkpoint('complete')
    return copy.deepcopy(record)
