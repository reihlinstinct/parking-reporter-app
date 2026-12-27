"""Approved report data, independent of municipal category numbers. No implicit authority."""
import copy
import hashlib
import json
import re
import stat
import zipfile
from enum import Enum
from pathlib import Path

from live_batch_input import need, no_duplicates
from supervised_api_trial import attachable_receipt

MAX_PACKAGE = 64 * 1024 * 1024
MAX_JSON = 65536
MAX_ORIGINAL = 25 * 1024 * 1024
MAX_PHOTOS_PER_CASE = 5
MAX_OUTGOING = 1100000
JPEG_MAGIC = b'\xff\xd8'
PNG_MAGIC = b'\x89PNG\r\n\x1a\n'
# Raw originals are hashed and archived byte-for-byte, never decoded or converted, so the claim
# identity stays the user's untouched file. Only these signatures, named by matching extension.
ORIGINAL_FORMATS = {'jpg': JPEG_MAGIC, 'png': PNG_MAGIC}
HASH = re.compile(r'[0-9a-f]{64}')
BASE_FIELDS = {'reportId', 'text', 'subjectCode', 'streetCode', 'streetName',
               'houseNumber', 'locationDescription', 'coordinateX', 'coordinateY', 'photos'}


def original_path_ok(path, index):
    for extension in ORIGINAL_FORMATS:
        if path == f'originals/photo-{index}.{extension}':
            return True
    return False


def original_signature_ok(path, data):
    return data.startswith(ORIGINAL_FORMATS.get(path.rsplit('.', 1)[-1], b'\x00impossible'))


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def validate_report(report):
    need(isinstance(report, dict) and BASE_FIELDS <= report.keys() <= BASE_FIELDS | {'plate', 'plateClass'},
         'approved report fields invalid')
    for key in ('reportId', 'text', 'subjectCode', 'streetCode', 'streetName', 'houseNumber', 'locationDescription'):
        need(isinstance(report[key], str), 'approved report text field invalid')
    need(0 < len(report['reportId']) <= 200 and 0 < len(report['text'].strip()) <= 10000,
         'approved report identity or wording invalid')
    # A known category is data. There is deliberately no category allowlist or catalog-fetch gate.
    need(re.fullmatch(r'[0-9]{1,12}', report['subjectCode']) is not None, 'category number invalid')
    need(report['streetCode'] == '' or re.fullmatch(r'[0-9]{1,12}', report['streetCode']) is not None,
         'street number invalid')
    need(0 < len(report['locationDescription'].strip()) <= 1000, 'approved location description required')
    need((report['streetCode'] == '') == (report['streetName'] == ''), 'street code and name must pair')
    need(report['houseNumber'] == '' or (len(report['houseNumber']) <= 16 and
         re.fullmatch(r'[0-9]+[\w /\-]*', report['houseNumber']) is not None), 'house number invalid')
    for key in ('text', 'locationDescription'):
        need('\ufffd' not in report[key], 'approved text damaged')
    for key, lower, upper in [('coordinateX', 200000, 240000), ('coordinateY', 610000, 650000)]:
        need(type(report[key]) is int and lower <= report[key] <= upper, 'approved coordinates invalid')
    if 'plate' in report:
        need(report['plate'] is None or isinstance(report['plate'], str), 'vehicle identity invalid')
    if 'plateClass' in report:
        need(isinstance(report['plateClass'], str) and report['plateClass'] in {'regular', 'police', 'cd', 'cc'},
             'vehicle identity class invalid')
        need(bool(report.get('plate')), 'vehicle class without identity')
    photos = report['photos']
    # Local cap (user 2026-11-22): at most five photos per report including the
    # primary, to bound city load. OUR admission rule, not a verified municipal
    # maximum; enforced identically on the single and batch routes.
    need(isinstance(photos, list) and 1 <= len(photos) <= MAX_PHOTOS_PER_CASE, 'approved photos missing')
    hashes = set()
    for i, photo in enumerate(photos, 1):
        need(isinstance(photo, dict) and set(photo) == {'path', 'sha256'}, 'approved photo fields invalid')
        need(photo['path'] == f'photos/approved-{i}.jpg', 'approved photo path invalid')
        need(isinstance(photo['sha256'], str) and HASH.fullmatch(photo['sha256']) is not None,
             'approved photo digest invalid')
        need(photo['sha256'] not in hashes, 'duplicate outgoing photo')
        hashes.add(photo['sha256'])
    canonical(report)


def check_archive(archive, limit=MAX_PACKAGE):
    """Structural limits shared by single and batch packages. Returns name -> ZipInfo."""
    entries = archive.infolist()
    need(len({e.filename for e in entries}) == len(entries), 'duplicate archive names')
    need(sum(e.file_size for e in entries) <= limit, 'expanded package too large')
    for entry in entries:
        need(not entry.is_dir() and not entry.flag_bits & 1 and
             stat.S_IFMT(entry.external_attr >> 16) in (0, stat.S_IFREG) and
             entry.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) and entry.file_size > 0,
             'archive entry invalid')
    return {e.filename: e for e in entries}


def validate_case(archive, indexes, pin, prefix='', object_ids=None):
    """Validate one case whose members all live under `prefix`. Returns (manifest, outgoing)."""
    own = {name[len(prefix):]: info for name, info in indexes.items() if name.startswith(prefix)}
    need('trial.json' in own and own['trial.json'].file_size <= MAX_JSON, 'approved JSON missing or too large')
    raw = archive.read(prefix + 'trial.json')
    need(hashlib.sha256(raw).hexdigest() == pin['trialSha256'], 'approved JSON digest mismatch')
    manifest = json.loads(raw, object_pairs_hook=no_duplicates,
        parse_constant=lambda _: (_ for _ in ()).throw(ValueError('nonfinite approved JSON')))
    need(isinstance(manifest, dict) and set(manifest) == {'schemaVersion', 'report', 'originals'} and
         type(manifest['schemaVersion']) is int and manifest['schemaVersion'] == 1, 'approved schema invalid')
    report, originals = manifest['report'], manifest['originals']
    validate_report(report)
    need(isinstance(originals, list) and len(originals) == len(report['photos']), 'original/photo pairing invalid')
    expected = {'trial.json'}
    original_hashes = set()
    outgoing = {}
    for i, (original, photo) in enumerate(zip(originals, report['photos']), 1):
        need(isinstance(original, dict) and set(original) == {'path', 'sha256'} and
             original_path_ok(original['path'], i) and
             isinstance(original['sha256'], str) and HASH.fullmatch(original['sha256']) is not None,
             'original identity invalid')
        need(original['sha256'] not in original_hashes, 'duplicate original photo')
        original_hashes.add(original['sha256'])
        for identity, limit in [(original, MAX_ORIGINAL), (photo, MAX_OUTGOING)]:
            name = identity['path']; expected.add(name)
            need(name in own and own[name].file_size <= limit, 'approved image missing or too large')
            data = archive.read(prefix + name)
            signature = (original_signature_ok(name, data) if identity is original
                         else data.startswith(JPEG_MAGIC))
            need(signature and hashlib.sha256(data).hexdigest() == identity['sha256'],
                 'approved image bytes mismatch')
            if object_ids is not None:  # Git blob identities, for the read-only history check.
                object_ids[identity['sha256']] = hashlib.sha1(
                    b'blob ' + str(len(data)).encode() + b'\x00' + data).hexdigest()
            if identity is photo:
                outgoing[name] = data
    need(set(own) == expected, 'unexpected private package content')
    # Existing dispatch pins identify the leading photo; the JSON digest binds EVERY pair.
    need(originals[0]['sha256'] == pin['originalSha256'] and
         report['photos'][0]['sha256'] == pin['outgoingSha256'], 'leading photo dispatch binding mismatch')
    return manifest, outgoing


def validate_package(path, pin):
    path = Path(path)
    need(0 < path.stat().st_size <= MAX_PACKAGE, 'approved package size invalid')
    with zipfile.ZipFile(path) as archive:
        indexes = check_archive(archive)
        return validate_case(archive, indexes, pin)


def normalize(manifest):
    """Validate one approved manifest and return (frozen copy, canonical bytes text)."""
    manifest = copy.deepcopy(manifest)
    need(isinstance(manifest, dict) and set(manifest) == {'schemaVersion', 'report', 'originals'} and
         type(manifest['schemaVersion']) is int and manifest['schemaVersion'] == 1, 'approved schema invalid')
    report = manifest['report']
    validate_report(report)
    originals = manifest['originals']
    need(isinstance(originals, list) and len(originals) == len(report['photos']), 'original/photo pairing invalid')
    for index, original in enumerate(originals, 1):
        need(isinstance(original, dict) and set(original) == {'path', 'sha256'} and
             original_path_ok(original['path'], index) and isinstance(original['sha256'], str) and
             HASH.fullmatch(original['sha256']) is not None, 'original identity invalid')
    need(len({o['sha256'] for o in originals}) == len(originals), 'duplicate original photo')
    frozen = canonical(manifest)
    need(len(frozen.encode()) <= MAX_JSON, 'approved manifest too large')
    return manifest, frozen


def reserve(manifest, frozen, claim_factory, run_id, *, observer=None):
    """Create-only reservation of every original of ONE case. No municipal contact."""
    report = manifest['report']
    originals = manifest['originals']
    claims = [claim_factory(o['sha256']) for o in manifest['originals']]
    need(len(claims) == len(report['photos']) and bool(claims), 'original claims missing')
    record = dict(schemaVersion=1, manifest=manifest, runId=run_id, state='reserved',
                  noReplay=True, photos=[dict(sha256=p['sha256'], state='pending') for p in report['photos']])

    primary = claims[0]

    def save():
        # Progress lives in ONE primary claim (the leading original): linear writes, not N per step.
        need(canonical(manifest) == frozen, 'approved input changed')
        primary.save(copy.deepcopy(record))

    # Create-only reservation of EVERY original must acknowledge before any municipal write.
    # The primary goes first, so a refused primary leaves no orphan. Secondaries are pointers only.
    try:
        save()
        pointer = dict(schemaVersion=1, state='reserved', runId=run_id, noReplay=True,
                       primaryOriginalSha256=originals[0]['sha256'],
                       note='progress and receipt are recorded in the primary claim')
        for claim in claims[1:]:
            claim.save(copy.deepcopy(pointer))
    except Exception:
        observe_issue_effect(observer, IssueEffectEvent.CLAIM_UNVERIFIED)
        raise
    return dict(manifest=manifest, frozen=frozen, report=report, originals=originals, claims=claims,
                record=record, save=save)


class IssueEffectEvent(Enum):
    CLAIM_UNVERIFIED = 'CLAIM_UNVERIFIED'
    PRE_SEND_GUARD_REFUSED = 'PRE_SEND_GUARD_REFUSED'
    CREATE_BRIDGE_INVOKED = 'CREATE_BRIDGE_INVOKED'
    CREATE_ACK_UNVERIFIED = 'CREATE_ACK_UNVERIFIED'
    CREATE_ACK_VERIFIED = 'CREATE_ACK_VERIFIED'
    CREATE_ACK_PERSIST_UNVERIFIED = 'CREATE_ACK_PERSIST_UNVERIFIED'


def observe_issue_effect(observer, event):
    # Diagnostics are best effort; a broken log sink must not change effect semantics.
    if observer is not None:
        try:
            observer(event)
        except Exception:
            pass


def perform(state, api, guard, *, observer=None, on_receipt=None):
    """Effect phase for a case whose originals are ALL reserved. Unknown effects never auto-resume."""
    manifest, report, originals = state['manifest'], state['report'], state['originals']
    claims, record, save = state['claims'], state['record'], state['save']
    record['state'] = 'creating'
    try:
        save()
    except Exception:
        observe_issue_effect(observer, IssueEffectEvent.CLAIM_UNVERIFIED)
        raise
    try:
        guard()
    except Exception:
        observe_issue_effect(observer, IssueEffectEvent.PRE_SEND_GUARD_REFUSED)
        raise
    payload = copy.deepcopy(report)
    # This is local bridge invocation, not evidence that an HTTP request was sent.
    observe_issue_effect(observer, IssueEffectEvent.CREATE_BRIDGE_INVOKED)
    try:
        case = api.create(payload)
        need(attachable_receipt(case), 'municipal create receipt uncertain')
    except Exception:
        observe_issue_effect(observer, IssueEffectEvent.CREATE_ACK_UNVERIFIED)
        raise
    observe_issue_effect(observer, IssueEffectEvent.CREATE_ACK_VERIFIED)
    record.update(case=copy.deepcopy(case), municipalCreateAccepted=True, state='created', photosAttached=False)
    try:
        save()
    except Exception:
        observe_issue_effect(observer, IssueEffectEvent.CREATE_ACK_PERSIST_UNVERIFIED)
        raise
    if on_receipt is not None:
        on_receipt(copy.deepcopy(record))
    for index, photo in enumerate(report['photos']):
        record['state'] = 'attaching'; record['photos'][index]['state'] = 'attaching'
        save(); guard()
        need(api.attach(copy.deepcopy(case), copy.deepcopy(report), copy.deepcopy(photo)) is True,
             'municipal attachment uncertain')
        record['photos'][index]['state'] = 'attached'; save()
    record.update(state='complete', photosAttached=True)
    save()
    if on_receipt is not None:
        on_receipt(copy.deepcopy(record))
    # Finalize the secondaries once. The case is already complete and the primary holds the truth,
    # so a failure here is reported in the result and never retried or hidden.
    failed = []
    for index, claim in enumerate(claims[1:], 1):
        try:
            claim.save(copy.deepcopy(record))
        except BaseException:
            failed.append(index)
    if failed:
        record['secondaryFinalizationFailed'] = failed
    return copy.deepcopy(record)


def execute(manifest, claim_factory, api, guard, run_id):
    """Reserve every original before contact/create. Unknown effects never auto-resume."""
    manifest, frozen = normalize(manifest)
    report = manifest['report']
    guard()
    api.preflight([copy.deepcopy(report)])
    need(canonical(manifest) == frozen, 'approved input changed during preflight')
    state = reserve(manifest, frozen, claim_factory, run_id)
    return perform(state, api, guard)
