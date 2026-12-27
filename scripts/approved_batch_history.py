"""Read-only conservative identity check against fixed private Git snapshots.

No seeding, releasing, statuses, source execution, checkout, writes or claims.
All matching aliases remain held, regardless of their recorded completion state.
The worker owns live ref freshness and fencing every other writer.
"""
from enum import Enum
import hashlib
import json
import re

from audit_legacy_history import Snapshot
from live_batch_input import need, no_duplicates
from supervised_api_trial import MAX_RECORD
from shared_original_hold import PREFIX as SHARED_HOLD_PREFIX, check_shared_original_hold, validate_hold_path

HEX = re.compile('[0-9a-f]{64}\\Z')
PHOTOS = ('.jpg', '.jpeg', '.png', '.heic', '.webp')
SCOPES = ('reports/', 'requests/', 'app-reservations/', '.106-state/', 'ledger/')
MAX_TOTAL = 100 * 1024 * 1024


class HistoryReason(Enum):
    HELD = 'HISTORY_HELD'
    INVALID_EVIDENCE = 'HISTORY_INVALID_EVIDENCE'
    MOVED = 'HISTORY_MOVED'
    CAPACITY = 'HISTORY_CAPACITY'


class HistoryRefusal(ValueError):
    """A fail-closed history check with a separate, fixed diagnostic reason."""

    def __init__(self, reason, message):
        super().__init__(message)
        self.reason = reason


def require_history(condition, message, reason=HistoryReason.INVALID_EVIDENCE):
    if not condition:
        raise HistoryRefusal(reason, message)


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
            require_history(HEX.fullmatch(identity), 'private release identity refused')
            require_history(mode in ('100644', '100755') and kind == 'blob', 'historical source is not regular')
            require_history(type(size) is int and 0 <= size <= MAX_RECORD, 'historical object size refused')
            raw = snapshot.read(path, MAX_RECORD)
            try:
                value = json.loads(decrypt_claim(raw, password),
                                   object_pairs_hook=no_duplicates,
                                   parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
            except (ValueError, UnicodeError, RecursionError):
                raise HistoryRefusal(HistoryReason.INVALID_EVIDENCE,
                                     'historical document unavailable or conflicting; reconcile without replay') from None
            require_history(isinstance(value, dict) and set(value) == RELEASE_KEYS and
                 value['schemaVersion'] == 1 and value['kind'] == 'claim-release' and
                 value['claimSha256'] == identity and
                 isinstance(value['runId'], str) and bool(value['runId'].strip()),
                 'private release record refused')
            released.add(identity)
    return released


def reconcile(snapshots, trials, password, photo_oids):
    """Every canonical JSON scalar and tracked photo is an alias, not proof.

    Broad string hashing intentionally over-holds rather than guessing which
    historical field was the true submitted payload. Hash-shaped strings from
    ledger/app reservations hold original AND transformed identities alike.
    Encrypted API claims are authenticated and indexed, never auto-resumed.
    """
    require_history(len(snapshots) == 2 and all(isinstance(s, Snapshot) for s in snapshots),
         'both private archive and ledger snapshots required')
    wanted_photos = {t[k] for t in trials for k in ('originalSha256', 'outgoingSha256')}
    require_history(set(photo_oids) == wanted_photos and
         all(isinstance(v, str) and re.fullmatch('[0-9a-f]{40}', v) for v in photo_oids.values()),
         'validated original and outgoing object identities required')
    wanted_oids = set(photo_oids.values())
    wanted_texts = {hashlib.sha256(t['report']['text'].encode()).hexdigest() for t in trials}
    released = collect_releases(snapshots, password)
    seen, total = set(), 0

    def check(value):
        if isinstance(value, str):
            require_history(value not in wanted_photos and hashlib.sha256(value.encode()).hexdigest() not in wanted_texts,
                 'historical identity held; reconcile without replay', HistoryReason.HELD)
        elif isinstance(value, dict):
            for key, item in value.items():
                check(key); check(item)
        elif isinstance(value, list):
            for item in value: check(item)

    for snapshot in snapshots:
        require_history('ledger.json' in snapshots[1].entries, 'private ledger missing')
        require_history(any(p.startswith('reports/') for p in snapshots[0].entries), 'private report archive missing')
        for path, (mode, kind, oid, size) in snapshot.entries.items():
            if release_identity(path) is not None:
                continue  # Releases were validated and applied above; never indexed.
            shared_hold = path.startswith(SHARED_HOLD_PREFIX)
            if shared_hold:
                validate_hold_path(path)
            scope = path.startswith(SCOPES)
            claim = path.startswith('api-trials/') and path.endswith('.aesgcm')
            photo = scope and path.lower().endswith(PHOTOS)
            document = path.endswith('.json') and (scope or '/' not in path) and path != 'addresses.json'
            if path == 'journal/live-batch.sqlite.aesgcm':
                require_history(False, 'additional live journal requires reconciliation support')
            if not (photo or document or claim): continue
            # Identical bytes always have the same Git blob ID. Only matching
            # candidates need downloading; verify their SHA256 before holding.
            if photo and oid not in wanted_oids: continue
            require_history(mode in ('100644', '100755') and kind == 'blob', 'historical source is not regular')
            if claim:
                identity = path.removeprefix('api-trials/').removesuffix('.aesgcm')
                require_history(HEX.fullmatch(identity), 'private claim identity refused')
                if identity in released:
                    continue  # Owner release lifts this claim's hold and its aliases.
                require_history(identity not in wanted_photos, 'original already held', HistoryReason.HELD)
            require_history(type(size) is int and 0 <= size <= (25 * 1024 * 1024 if photo else MAX_RECORD),
                 'historical object size refused')
            # A hold is bound to its path, even when the same blob already
            # appeared as a generic JSON document elsewhere.
            if oid in seen:
                if not shared_hold:
                    continue
            else:
                seen.add(oid); total += size
                require_history(0 <= total <= MAX_TOTAL, 'history capacity refused', HistoryReason.CAPACITY)
            raw = snapshot.read(path, 25 * 1024 * 1024 if photo else MAX_RECORD)
            if photo:
                require_history(hashlib.sha256(raw).hexdigest() not in wanted_photos, 'historical photo held', HistoryReason.HELD)
            else:
                try:
                    if claim: raw = decrypt_claim(raw, password)
                    value = json.loads(raw, object_pairs_hook=no_duplicates,
                                       parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
                    if shared_hold:
                        check_shared_original_hold(path, value, wanted_photos)
                    check(value)
                except HistoryRefusal as error:
                    # Keep the same private message while preserving the typed hold.
                    raise HistoryRefusal(error.reason,
                                         'historical document unavailable or conflicting; reconcile without replay') from None
                except (ValueError, UnicodeError, RecursionError):
                    if shared_hold:
                        raise
                    raise HistoryRefusal(HistoryReason.INVALID_EVIDENCE,
                                     'historical document unavailable or conflicting; reconcile without replay') from None
    return {'archiveCommit': snapshots[0].commit, 'ledgerCommit': snapshots[1].commit,
            'checkedObjects': len(seen), 'checkedBytes': total}
