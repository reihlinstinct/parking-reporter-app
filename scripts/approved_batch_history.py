"""Read-only conservative identity check against fixed private Git snapshots.

No seeding, releasing, statuses, source execution, checkout, writes or claims.
All matching aliases remain held, regardless of their recorded completion state.
The worker owns live ref freshness and fencing every other writer.
"""
import hashlib
import json
import re

from audit_legacy_history import Snapshot
from live_batch_input import need, no_duplicates
from supervised_api_trial import MAX_RECORD

HEX = re.compile('[0-9a-f]{64}\\Z')
PHOTOS = ('.jpg', '.jpeg', '.png', '.heic', '.webp')
SCOPES = ('reports/', 'requests/', 'app-reservations/', '.106-state/', 'ledger/')
MAX_TOTAL = 100 * 1024 * 1024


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


def reconcile(snapshots, trials, password, photo_oids):
    """Every canonical JSON scalar and tracked photo is an alias, not proof.

    Broad string hashing intentionally over-holds rather than guessing which
    historical field was the true submitted payload. Hash-shaped strings from
    ledger/app reservations hold original AND transformed identities alike.
    Encrypted API claims are authenticated and indexed, never auto-resumed.
    """
    need(len(snapshots) == 2 and all(isinstance(s, Snapshot) for s in snapshots),
         'both private archive and ledger snapshots required')
    wanted_photos = {t[k] for t in trials for k in ('originalSha256', 'outgoingSha256')}
    need(set(photo_oids) == wanted_photos and
         all(isinstance(v, str) and re.fullmatch('[0-9a-f]{40}', v) for v in photo_oids.values()),
         'validated original and outgoing object identities required')
    wanted_oids = set(photo_oids.values())
    wanted_texts = {hashlib.sha256(t['report']['text'].encode()).hexdigest() for t in trials}
    seen, total = set(), 0

    def check(value):
        if isinstance(value, str):
            need(value not in wanted_photos and hashlib.sha256(value.encode()).hexdigest() not in wanted_texts,
                 'historical identity held; reconcile without replay')
        elif isinstance(value, dict):
            for key, item in value.items():
                check(key); check(item)
        elif isinstance(value, list):
            for item in value: check(item)

    for snapshot in snapshots:
        need('ledger.json' in snapshots[1].entries, 'private ledger missing')
        need(any(p.startswith('reports/') for p in snapshots[0].entries), 'private report archive missing')
        for path, (mode, kind, oid, size) in snapshot.entries.items():
            scope = path.startswith(SCOPES)
            claim = path.startswith(('api-trials/', 'infrastructure-followups/')) and path.endswith('.aesgcm')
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
                identity = path.split('/', 1)[1].removesuffix('.aesgcm')
                need(HEX.fullmatch(identity), 'private claim identity refused')
                need(identity not in wanted_photos, 'original already held')
            need(type(size) is int and 0 <= size <= (25 * 1024 * 1024 if photo else MAX_RECORD),
                 'historical object size refused')
            if oid in seen: continue
            seen.add(oid); total += size
            need(0 <= total <= MAX_TOTAL, 'history capacity refused')
            raw = snapshot.read(path, 25 * 1024 * 1024 if photo else MAX_RECORD)
            if photo:
                need(hashlib.sha256(raw).hexdigest() not in wanted_photos, 'historical photo held')
            else:
                try:
                    if claim: raw = decrypt_claim(raw, password)
                    value = json.loads(raw, object_pairs_hook=no_duplicates,
                                       parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
                    check(value)
                except (ValueError, UnicodeError, RecursionError):
                    raise ValueError('historical document unavailable or conflicting; reconcile without replay') from None
    return {'archiveCommit': snapshots[0].commit, 'ledgerCommit': snapshots[1].commit,
            'checkedObjects': len(seen), 'checkedBytes': total}
