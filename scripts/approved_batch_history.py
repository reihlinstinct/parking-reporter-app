"""Read-only conservative identity check against fixed private Git snapshots.

No seeding, releasing, statuses, source execution, checkout, writes or claims.
Unresolved matching aliases remain held, regardless of completion state.
The worker owns live ref freshness and fencing every other writer.
"""
import hashlib
import hmac
import json
import re

from audit_legacy_history import Snapshot
from live_batch_input import need, no_duplicates
from supervised_api_trial import MAX_RECORD

HEX = re.compile('[0-9a-f]{64}\\Z')
PHOTOS = ('.jpg', '.jpeg', '.png', '.heic', '.webp')
SCOPES = ('reports/', 'requests/', 'app-reservations/', '.106-state/', 'ledger/')
MAX_TOTAL = 100 * 1024 * 1024

GUARD_DOMAIN = 'parking-report/photo-vehicle/v1'
GUARD_VERIFIER_DOMAIN = 'parking-report/photo-vehicle-key-verifier/v1'
GUARD_KEY_ID = 'parking-guard'
GUARD_PLATE_FORMS = tuple(re.compile(p) for p in
                          ('[0-9]{7,8}\\Z', '[0-9]{2}-[0-9]{3}-[0-9]{2}\\Z',
                           '[0-9]{3}-[0-9]{2}-[0-9]{3}\\Z'))
GUARD_INDEX_KEYS = {'key', 'guards', 'extensions'}


def guard_sign(seed, fields):
    """The #293 guard identity: HMAC-SHA256 over canonical JSON, never logged."""
    encoded = json.dumps(fields, sort_keys=True, separators=(',', ':')).encode()
    return hmac.new(seed, encoded, hashlib.sha256).hexdigest()


def guard_plate(value):
    """Strictly normalized standard plate with leading zeros preserved, or None.

    The format is validated BEFORE any normalization, exactly as in the
    helper's plate_digits: only pure 7/8-digit plates or the two standard
    dashed forms qualify. An arbitrary string never normalizes into a
    valid-looking plate, so it can never qualify for the shared-photo
    exception.
    """
    if not isinstance(value, str):
        return None
    text = value.strip()
    for pattern in GUARD_PLATE_FORMS:
        if pattern.fullmatch(text):
            return text.replace('-', '')
    return None


def load_guard(ledger_snapshot, seed):
    """The provisioned private photo_vehicle index, verified in constant time.

    Absent index means legacy photo-only protection with no pair exceptions.
    A present index requires the runtime seed: unknown key id, mismatched
    verifier, malformed structure or a missing seed all fail closed; the
    index is never initialized, re-keyed or repaired here.
    """
    need('ledger.json' in ledger_snapshot.entries, 'private ledger missing')
    raw = ledger_snapshot.read('ledger.json', MAX_RECORD)
    try:
        value = json.loads(raw, object_pairs_hook=no_duplicates,
                           parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
    except (ValueError, UnicodeError, RecursionError):
        raise ValueError('historical document unavailable or conflicting; reconcile without replay') from None
    need(isinstance(value, dict), 'private ledger refused')
    index = value.get('photo_vehicle')
    if index is None:
        return None
    need(type(seed) is bytes and len(seed) >= 16, 'private guard seed required')
    need(isinstance(index, dict) and set(index) == GUARD_INDEX_KEYS, 'private guard index refused')
    key = index['key']
    need(isinstance(key, dict) and set(key) == {'key_id', 'verifier'} and
         key['key_id'] == GUARD_KEY_ID and isinstance(key['verifier'], str) and
         HEX.fullmatch(key['verifier']), 'private guard key refused')
    expected = guard_sign(seed, dict(domain=GUARD_VERIFIER_DOMAIN, key_id=GUARD_KEY_ID,
                                     check='verify-key'))
    need(hmac.compare_digest(key['verifier'], expected), 'private guard key verification failed')
    guards, extensions = index['guards'], index['extensions']
    for mapping in (guards, extensions):
        need(isinstance(mapping, dict) and
             all(HEX.fullmatch(k) and HEX.fullmatch(v) for k, v in mapping.items()),
             'private guard index refused')
    return guards, extensions


def decrypt_claim(blob, password):
    magic = b'api-trial-v1\x00'
    need(blob.startswith(magic) and len(magic)+44 < len(blob) <= MAX_RECORD+len(magic)+44,
         'private claim envelope refused')
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    from cryptography.hazmat.primitives import hashes
    data=blob[len(magic):]
    key=PBKDF2HMAC(algorithm=hashes.SHA256(),length=32,salt=data[:16],iterations=200000).derive(password)
    return AESGCM(key).decrypt(data[16:28],data[28:],b'api-trial-record-v1')


RELEASE_SUFFIX = '.release.aesgcm'
RELEASE_KEYS = {'schemaVersion', 'kind', 'claimSha256', 'runId'}


def release_identity(path):
    """The claim identity a release path names, or None for non-release paths."""
    if path.startswith('api-trials/') and path.endswith(RELEASE_SUFFIX):
        return path[len('api-trials/'):-len(RELEASE_SUFFIX)]
    return None


def collect_releases(snapshots, password):
    """Valid owner release records lift exactly their own claim's hold.

    A release is an authenticated encrypted marker at api-trials/<sha>.release.aesgcm
    naming that same claim identity. Malformed or mismatched releases fail closed.
    Release contents are never alias-indexed: the record names the released claim,
    so indexing it would re-hold the identity it lifts.
    """
    released = set()
    for snapshot in snapshots:
        for path, (mode, kind, oid, size) in snapshot.entries.items():
            identity = release_identity(path)
            if identity is None:
                continue
            need(HEX.fullmatch(identity), 'private release identity refused')
            need(mode in ('100644', '100755') and kind == 'blob', 'historical source is not regular')
            need(type(size) is int and 0 <= size <= MAX_RECORD, 'historical object size refused')
            raw = snapshot.read(path, MAX_RECORD)
            try:
                value = json.loads(decrypt_claim(raw, password),
                                   object_pairs_hook=no_duplicates,
                                   parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
            except (ValueError, UnicodeError, RecursionError):
                raise ValueError('historical document unavailable or conflicting; reconcile without replay') from None
            need(isinstance(value, dict) and set(value) == RELEASE_KEYS and
                 value['schemaVersion'] == 1 and value['kind'] == 'claim-release' and
                 value['claimSha256'] == identity and
                 isinstance(value['runId'], str) and bool(value['runId'].strip()),
                 'private release record refused')
            released.add(identity)
    return released


def reconcile(snapshots, trials, password, photo_oids, guard_seed=None):
    """Every canonical JSON scalar and tracked photo is an alias, not proof.

    Broad string hashing intentionally over-holds rather than guessing which
    historical field was the true submitted payload. Hash-shaped strings from
    ledger/app reservations hold original AND transformed identities alike.
    Encrypted API claims are authenticated and indexed, never auto-resumed.

    With the provisioned #293 guard index and its runtime seed, a photo whose
    wanted plates are all verifiably new may cross these holds: same photo with
    a different normalized plate is the authorized shared-frame case, while the
    same photo+plate pair, a spent extension and every wanted photo without a
    strict plate keep the absolute hold. Exemption never comes from the index
    alone: every historical intake or claim that names the photo is attributed,
    and any overlapping historical plate restores the hold after the scan.
    """
    need(len(snapshots) == 2 and all(isinstance(s, Snapshot) for s in snapshots),
         'both private archive and ledger snapshots required')
    wanted_photos = {t[k] for t in trials for k in ('originalSha256', 'outgoingSha256')}
    need(set(photo_oids) == wanted_photos and
         all(isinstance(v, str) and re.fullmatch('[0-9a-f]{40}', v) for v in photo_oids.values()),
         'validated original and outgoing object identities required')
    wanted_oids = set(photo_oids.values())
    oid_to_sha = {}
    for sha, oid in photo_oids.items():
        oid_to_sha.setdefault(oid, set()).add(sha)
    wanted_texts = {hashlib.sha256(t['report']['text'].encode()).hexdigest() for t in trials}
    wanted_plates, unqualified, repeated_pairs = {}, set(), set()
    for t in trials:
        plate = guard_plate(t['report'].get('plate'))
        for k in ('originalSha256', 'outgoingSha256'):
            sha = t[k]
            if plate is None:
                unqualified.add(sha)
                continue
            plates = wanted_plates.setdefault(sha, set())
            if plate in plates:
                repeated_pairs.add(sha)
            plates.add(plate)
    guard = load_guard(snapshots[1], guard_seed)
    released = collect_releases(snapshots, password)
    seen, total = set(), 0
    exempt, attribute, blob_intakes, intake_plates = set(), {}, {}, {}
    parsed, unknown_intakes = {}, set()
    if guard is not None:
        guards, extensions = guard
        for photo, plates in wanted_plates.items():
            if photo in extensions or photo in unqualified or photo in repeated_pairs:
                continue  # The one allowed extension of this frame is spent.
            guarded = {guard_sign(guard_seed, dict(domain=GUARD_DOMAIN, key_id=GUARD_KEY_ID,
                                                   photo_sha256=photo, plate=plate))
                       for plate in plates}
            if guarded & set(guards):
                continue  # Same photo+plate pair already filed; raw holds stand.
            exempt.add(photo)

    def check(value, found):
        if isinstance(value, str):
            need(value not in wanted_photos or value in exempt,
                 'historical identity held; reconcile without replay')
            need(hashlib.sha256(value.encode()).hexdigest() not in wanted_texts,
                 'historical identity held; reconcile without replay')
            if value in exempt:
                found['shas'].add(value)
        elif isinstance(value, dict):
            for key, item in value.items():
                if isinstance(key, str) and key in ('plate', 'parent_plate'):
                    plate = guard_plate(item)
                    if plate is not None:
                        found['plates'].add(plate)
                    else:
                        found['unknown'] = True
                check(key, found)
                check(item, found)
        elif isinstance(value, list):
            for item in value:
                check(item, found)

    for snapshot_index, snapshot in enumerate(snapshots):
        need('ledger.json' in snapshots[1].entries, 'private ledger missing')
        need(any(p.startswith('reports/') for p in snapshots[0].entries), 'private report archive missing')
        for path, (mode, kind, oid, size) in snapshot.entries.items():
            if release_identity(path) is not None:
                continue  # Releases were validated and applied above; never indexed.
            scope = path.startswith(SCOPES)
            claim = path.startswith('api-trials/') and path.endswith('.aesgcm')
            photo = scope and path.lower().endswith(PHOTOS)
            document = path.endswith('.json') and (scope or '/' not in path) and path != 'addresses.json'
            if path == 'journal/live-batch.sqlite.aesgcm':
                need(False, 'additional live journal requires reconciliation support')
            if not (photo or document or claim): continue
            # Identical bytes always have the same Git blob ID. Only matching
            # candidates need downloading; verify their SHA256 before holding.
            if photo and oid not in wanted_oids: continue
            need(mode in ('100644', '100755') and kind == 'blob', 'historical source is not regular')
            if claim:
                identity = path.removeprefix('api-trials/').removesuffix('.aesgcm')
                need(HEX.fullmatch(identity), 'private claim identity refused')
                if identity in released:
                    continue  # A release lifts only its own claim path.
                need(identity not in wanted_photos or identity in exempt, 'original already held')
            need(type(size) is int and 0 <= size <= (25 * 1024 * 1024 if photo else MAX_RECORD),
                 'historical object size refused')
            if oid not in seen:
                seen.add(oid); total += size
                need(0 <= total <= MAX_TOTAL, 'history capacity refused')
            # Verify/parse once per object and interpretation, but attribute every
            # path. The same ciphertext can be present under distinct claim names.
            cache_key = (oid, 'photo' if photo else 'claim' if claim else 'document')
            if cache_key not in parsed:
                raw = snapshot.read(path, 25 * 1024 * 1024 if photo else MAX_RECORD)
                if photo:
                    digest = hashlib.sha256(raw).hexdigest()
                    need(digest in oid_to_sha[oid], 'historical photo object mismatch')
                    need(digest not in wanted_photos or digest in exempt, 'historical photo held')
                    parsed[cache_key] = digest
                else:
                    try:
                        if claim: raw = decrypt_claim(raw, password)
                        value = json.loads(raw, object_pairs_hook=no_duplicates,
                                           parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
                        found = {'shas': set(), 'plates': set(), 'unknown': False}
                        check(value, found)
                    except (ValueError, UnicodeError, RecursionError):
                        raise ValueError('historical document unavailable or conflicting; reconcile without replay') from None
                    parsed[cache_key] = found
            result = parsed[cache_key]
            intake = (snapshot_index, '/'.join(path.split('/')[:2]))
            if photo:
                if result in exempt:
                    blob_intakes.setdefault(result, set()).add(intake)
                continue
            aliases = set(result['shas'])
            if claim and identity in exempt:
                aliases.add(identity)
            if claim and aliases:
                need(result['plates'] and not result['unknown'], 'historical plate attribution unavailable')
            if document and scope:
                intake_plates.setdefault(intake, set()).update(result['plates'])
                if result['unknown']:
                    unknown_intakes.add(intake)
                for sha in aliases:
                    blob_intakes.setdefault(sha, set()).add(intake)
            elif not claim and aliases and path != 'ledger.json':
                need(result['plates'] and not result['unknown'], 'historical plate attribution unavailable')
            elif path == 'ledger.json':
                # Ledger pointers alone never authorize an exception. They must
                # independently resolve through archive/claim evidence below.
                for sha in aliases:
                    attribute.setdefault(sha, set())
                continue
            for sha in aliases:
                attribute.setdefault(sha, set()).update(result['plates'])
    for sha, intakes in blob_intakes.items():
        for intake in intakes:
            plates = intake_plates.get(intake)
            need(plates and intake not in unknown_intakes, 'historical plate attribution unavailable')
            attribute.setdefault(sha, set()).update(plates)
    for sha, plates in attribute.items():
        need(plates, 'historical plate attribution unavailable')
        need(not (wanted_plates.get(sha, set()) & plates), 'photo and plate already held')
    return {'archiveCommit': snapshots[0].commit, 'ledgerCommit': snapshots[1].commit,
            'checkedObjects': len(seen), 'checkedBytes': total}
