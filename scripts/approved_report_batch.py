"""One-run batch of general approved reports: any known numeric category, one or more photos each.

Every case stays a separate municipal case with its own approved wording, photos, original
claims and receipt. Nothing here merges cases, infers a category or retries. All preflight and
ALL original reservations of ALL cases precede the first municipal write. Any uncertainty stops
the whole batch and keeps every hold; completed receipts are preserved by the caller.

An explicit shared-original declaration is the ONLY way two cases may carry the same untouched
original photo (distinct vehicles in one frame): it must be the leading original of every
declared case, appears nowhere else, and gets ONE aggregate reservation at the same claim
identity the single route would use, holding each member case independently (see
shared_original_claim.py). No cropping, re-encoding or per-vehicle identity keys, and a
declaration never reopens an original an earlier batch already claimed.
No CLI, credentials, network or live activation lives in this module.
"""
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import zipfile

from approved_report import (MAX_JSON, canonical, check_archive, normalize, perform, reserve,
                             validate_case)
from live_batch_input import need, no_duplicates
from shared_original_claim import SharedOriginalClaim

LIMIT = 20
SHARED_GROUP_LIMIT = 5
MAX_BATCH = 200 * 1024 * 1024
SAFE_ID = re.compile(r'[A-Za-z0-9_-]{1,80}\Z')
HEX = re.compile(r'[0-9a-f]{64}\Z')
CASE_NAME = re.compile(r'cases/([0-9]{3})/')


def validate_groups(manifests, groups):
    """Explicit shared-original declarations -> {case index: group declaration}.

    Each declaration names ONE untouched original legitimately shared by two or more approved
    cases. The shared original must be the LEADING original of every named case, so the group's
    aggregate claim lives at the same identity the single route would use and every non-leading
    original stays a plain unique pointer claim. One group per original and at most one group
    per case. Sharing is only ever between DISTINCT vehicles: every member names a non-empty
    plate and the digit-normalized plates differ. The optional outgoingSha256 declares that the
    approved sanitized JPEG derived from the shared frame is itself shared by every member (it
    must then be the leading outgoing photo of each); without it, outgoing photos stay unique
    across the whole batch. None (no declarations) maps every case to the unchanged path.
    """
    if groups is None:
        return {}
    need(isinstance(groups, list) and len(groups) <= LIMIT, 'shared original group refused')
    members_of, declared, declared_outgoing = {}, set(), set()
    for group in groups:
        need(isinstance(group, dict) and set(group) in (
            {'originalSha256', 'cases'}, {'originalSha256', 'cases', 'outgoingSha256'}),
            'shared original group refused')
        need(isinstance(group['originalSha256'], str) and
             HEX.fullmatch(group['originalSha256']) is not None, 'shared original group refused')
        sha = group['originalSha256']
        need(sha not in declared, 'shared original group refused')
        declared.add(sha)
        outgoing = group.get('outgoingSha256')
        need(outgoing is None or (isinstance(outgoing, str) and
             HEX.fullmatch(outgoing) is not None and outgoing not in declared_outgoing),
             'shared original group refused')
        if outgoing is not None:
            declared_outgoing.add(outgoing)
        cases = group['cases']
        need(isinstance(cases, list) and 2 <= len(cases) <= SHARED_GROUP_LIMIT and
             all(type(index) is int for index in cases) and len(set(cases)) == len(cases) and
             cases == sorted(cases), 'shared original group refused')
        plates = set()
        for index in cases:
            need(0 <= index < len(manifests) and index not in members_of and
                 manifests[index]['originals'][0]['sha256'] == sha, 'shared original group refused')
            members_of[index] = group
            report = manifests[index]['report']
            plate = report.get('plate')
            normalized = re.sub(r'[^0-9]', '', plate) if isinstance(plate, str) else ''
            need(bool(normalized) and normalized not in plates,
                 'shared original vehicles indistinct')
            plates.add(normalized)
            need(outgoing is None or report['photos'][0]['sha256'] == outgoing,
                 'shared original group refused')
    return members_of


def check_batch(manifests, groups=None):
    """Whole-batch identity rules over already validated single-case manifests.

    Without declarations the historical rule stands unchanged: ONE set covers originals AND
    outgoing photos, so a case whose own original bytes equal its outgoing JPEG is refused too,
    not only cross-case repeats. A declared group is the only exception, and only exactly as
    declared: the shared original may be the leading original of exactly the declared cases,
    and a declared shared outgoing may be the leading outgoing photo of exactly those cases.
    Neither appears anywhere else - never as the other kind, never non-leading, never in an
    undeclared case. Fails closed; single-route admission is unchanged.
    """
    need(isinstance(manifests, list) and 1 <= len(manifests) <= LIMIT, 'batch size refused')
    members_of = validate_groups(manifests, groups)
    shared_originals = {group['originalSha256'] for group in members_of.values()}
    shared_outgoings = {group['outgoingSha256'] for group in members_of.values()
                        if 'outgoingSha256' in group}
    ids, outgoing_uses, original_uses = set(), {}, {}
    for index, manifest in enumerate(manifests):
        report = manifest['report']
        need(isinstance(report['reportId'], str) and SAFE_ID.fullmatch(report['reportId']) and
             report['reportId'] not in ids, 'batch report identity refused')
        ids.add(report['reportId'])
        for position, photo in enumerate(report['photos']):
            outgoing_uses.setdefault(photo['sha256'], []).append((index, position))
        for position, original in enumerate(manifest['originals']):
            original_uses.setdefault(original['sha256'], []).append((index, position))
    need(set(outgoing_uses).isdisjoint(original_uses), 'repeated batch photo refused')
    for sha, uses in original_uses.items():
        if sha in shared_originals:
            expected = sorted((index, 0) for index, group in members_of.items()
                              if group['originalSha256'] == sha)
            need(sorted(uses) == expected, 'shared original use refused')
        else:
            need(len(uses) == 1, 'repeated batch photo refused')
    for sha, uses in outgoing_uses.items():
        if sha in shared_outgoings:
            expected = sorted((index, 0) for index, group in members_of.items()
                              if group.get('outgoingSha256') == sha)
            need(sorted(uses) == expected and expected != [], 'shared outgoing use refused')
        else:
            need(len(uses) == 1, 'repeated batch photo refused')


def validate_batch_package(path):
    """Return (manifests, outgoing_by_case, pseudo_trials, object_ids). Never extracts ZIP paths."""
    path = Path(path)
    need(0 < path.stat().st_size <= MAX_BATCH, 'batch package size invalid')
    with zipfile.ZipFile(path) as archive:
        indexes = check_archive(archive, MAX_BATCH)
        need('manifest.json' in indexes and indexes['manifest.json'].file_size <= MAX_JSON,
             'batch manifest missing or too large')
        try:
            head = json.loads(archive.read('manifest.json'), object_pairs_hook=no_duplicates,
                              parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
        except (ValueError, UnicodeError, RecursionError):
            need(False, 'batch manifest JSON refused')
        # Compatibility contract: version 1 is exactly the historical unshared shape (readers
        # that predate groups accept it unchanged); version 2 adds the optional sharedOriginals
        # extension and REQUIRES a group-aware reader. A version-1 package never carries groups.
        need(isinstance(head, dict) and type(head.get('schemaVersion')) is int and
             ((head['schemaVersion'] == 1 and set(head) == {'schemaVersion', 'cases'}) or
              (head['schemaVersion'] == 2 and set(head) in ({'schemaVersion', 'cases'},
             {'schemaVersion', 'cases', 'sharedOriginals'}))) and
             isinstance(head['cases'], list) and 1 <= len(head['cases']) <= LIMIT,
             'batch manifest schema refused')
        count = len(head['cases'])
        for name in indexes:
            need(name == 'manifest.json' or (CASE_NAME.match(name) and int(CASE_NAME.match(name).group(1)) < count),
                 'unexpected batch package content')
        manifests, outgoing, object_ids = [], [], {}
        for i, pin in enumerate(head['cases']):
            need(isinstance(pin, dict) and set(pin) == {'trialSha256', 'originalSha256', 'outgoingSha256'} and
                 all(isinstance(v, str) and HEX.fullmatch(v) for v in pin.values()), 'batch case pin refused')
            manifest, photos = validate_case(archive, indexes, pin, f'cases/{i:03d}/', object_ids)
            manifests.append(manifest); outgoing.append(photos)
    # Optional explicit shared-original declarations; validated against the ACTUAL case
    # manifests, so a pin-level lie fails here. None for an ordinary unshared batch.
    groups = head.get('sharedOriginals')
    check_batch(manifests, groups)
    return manifests, outgoing, history_trials(manifests), object_ids, groups


def history_trials(manifests):
    """Per-photo identity pairs in the shape the read-only history check already understands."""
    return [dict(originalSha256=o['sha256'], outgoingSha256=p['sha256'],
                 report=dict(text=m['report']['text'], plate=m['report'].get('plate', '')))
            for m in manifests for o, p in zip(m['originals'], m['report']['photos'])]


def stage_photos(root, manifests, outgoing, groups=None):
    """Only validated IDs and fixed names become local paths: root/reports/<id>/photos/approved-N.jpg."""
    root = Path(root)
    need(len(manifests) == len(outgoing) and 1 <= len(manifests) <= LIMIT, 'batch photo inventory refused')
    need(root.is_dir() and not root.is_symlink() and root.resolve() == root.absolute() and
         not root.stat().st_mode & 0o077, 'private batch staging required')
    check_batch(manifests, groups)
    for manifest, photos in zip(manifests, outgoing):
        need(set(photos) == {p['path'] for p in manifest['report']['photos']}, 'staged photo inventory refused')
        for photo in manifest['report']['photos']:
            need(hashlib.sha256(photos[photo['path']]).hexdigest() == photo['sha256'], 'staged photo changed')
    for manifest, photos in zip(manifests, outgoing):
        base = root / 'reports' / manifest['report']['reportId']
        need(all(not q.is_symlink() for q in (base, *base.parents)), 'batch staging link refused')
        (base / 'photos').mkdir(mode=0o700, parents=True, exist_ok=False)
        for name, data in photos.items():
            fd = os.open(base / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, 'wb') as stream:
                stream.write(data); stream.flush(); os.fsync(stream.fileno())


def reserved_record(manifest, run_id):
    """Initial per-case record, exactly the shape approved_report.reserve persists first."""
    return dict(schemaVersion=1, manifest=manifest, runId=run_id, state='reserved',
                noReplay=True, photos=[dict(sha256=p['sha256'], state='pending')
                                       for p in manifest['report']['photos']])


def reserve_shared(manifest, frozen, claim_factory, run_id, aggregate):
    """Reservation state for a case whose LEADING original lives in a group aggregate.

    The aggregate's create-only first save already acknowledged every member's manifest before
    any municipal write, so this case's leading original needs no second claim. Non-leading
    originals are unique across the batch and keep plain pointer claims, exactly like the
    single route's secondaries; perform() finalizes them the same way.
    """
    report = manifest['report']
    originals = manifest['originals']
    record = aggregate.slot(report['reportId'])
    need(canonical(record['manifest']) == frozen, 'shared original manifest binding refused')
    secondaries = [claim_factory(o['sha256']) for o in originals[1:]]
    view = aggregate.view(report['reportId'])

    def save():
        # Progress lives in the case's own slot of the ONE aggregate claim: linear writes,
        # one compare-and-swap per step, never a second claim at the same identity.
        need(canonical(manifest) == frozen, 'approved input changed')
        view.save(copy.deepcopy(record))

    pointer = dict(schemaVersion=1, state='reserved', runId=run_id, noReplay=True,
                   primaryOriginalSha256=originals[0]['sha256'],
                   note='progress and receipt are recorded in the primary claim')
    for claim in secondaries:
        claim.save(copy.deepcopy(pointer))
    return dict(manifest=manifest, frozen=frozen, report=report, originals=originals,
                claims=[view, *secondaries], record=record, save=save)


def run_batch(manifests, *, api, claim_factory, reconcile, guard, run_id, results, groups=None):
    """Sequential effects after whole-batch preflight and reservation.

    `results` is filled in place with each COMPLETED case record so the caller can persist partial
    outcomes even when this raises. Any failure or uncertainty stops everything: no resume, release,
    retry, replacement case or later case. The primary claim of each case holds its exact receipt.
    `groups` must be exactly the shared-original declarations validate_batch_package returned for
    these manifests; each declared group gets ONE aggregate claim holding every member case
    independently, created before any municipal write.
    """
    need(isinstance(run_id, str) and 0 < len(run_id) <= 100 and results == [], 'batch run identity refused')
    states_in, frozen_each = [], []
    for manifest in manifests:
        normalized, frozen = normalize(manifest)
        states_in.append(normalized); frozen_each.append(frozen)
    members_of = validate_groups(states_in, groups)
    check_batch(states_in, groups)
    expected = canonical(states_in)
    expected_groups = canonical(groups)  # declarations are frozen exactly like the manifests

    def check():
        need(canonical(states_in) == expected, 'batch mutated after validation')
        need(canonical(groups) == expected_groups, 'batch groups mutated after validation')
        guard()
        need(canonical(states_in) == expected, 'batch mutated during guard')
        need(canonical(groups) == expected_groups, 'batch groups mutated during guard')

    check()
    reconcile(copy.deepcopy(history_trials(states_in)))  # Read-only history and claim check.
    check()
    api.preflight([copy.deepcopy(m['report']) for m in states_in])  # All prepare, one login.
    check()
    states, aggregates = [], {}
    for index, (manifest, frozen) in enumerate(zip(states_in, frozen_each)):
        group = members_of.get(index)
        if group is None:
            states.append(reserve(manifest, frozen, claim_factory, run_id))
        else:
            sha = group['originalSha256']
            if sha not in aggregates:
                # First member reached: one aggregate create-only reservation acknowledges EVERY
                # member's approved manifest before any municipal write. A refusal leaves no orphan.
                slots = {states_in[member]['report']['reportId']:
                         reserved_record(states_in[member], run_id)
                         for member, member_group in members_of.items()
                         if member_group['originalSha256'] == sha}
                aggregate = SharedOriginalClaim(claim_factory(sha), sha, run_id, slots)
                aggregate.create()
                aggregates[sha] = aggregate
            states.append(reserve_shared(manifest, frozen, claim_factory, run_id, aggregates[sha]))
        check()
    for state in states:
        results.append(perform(state, api, check))
    return results
