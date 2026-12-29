"""Successor reservation for a separately approved repeat, without legacy replay.

This storage controller cannot dispatch a submission. The caller must supply an
attested owner decision, a verified operator fence, trusted complete two-ref reads,
and an injected archive compare-and-swap port. No live port is included. Evidence that the owner declared non-submission never
means the municipality verified non-intake. Keep the old canonical hold throughout
reserve/start: removing it would make the issue look unclaimed to legacy writers.
"""

from base64 import b64encode
from dataclasses import asdict, dataclass
from hashlib import sha1, sha256
import json
import re

OWNER_BASIS = 'owner_declared_not_submitted'
REPO = 'reihlinstinct/parking-reports'
ARCHIVE_REF = 'refs/heads/main'
LEDGER_REF = 'refs/heads/106-ledger'
RECORD_PREFIX = b'api-trial-v1\x00'
COMMIT_ON_BRANCH = '''mutation($input: CreateCommitOnBranchInput!) {
  createCommitOnBranch(input: $input) { commit { oid } }
}'''


class Held(ValueError):
    """Fail closed; a mutating call with an unknown result is never retried."""


def require(ok, message):
    if not ok:
        raise Held(message)


def is_hex(value, length):
    return isinstance(value, str) and bool(re.fullmatch(r'[a-f0-9]{%d}' % length, value))


def blob_oid(value):
    return sha1(b'blob ' + str(len(value)).encode() + b'\x00' + value).hexdigest()


def opaque_path(kind, identity):
    require(is_hex(identity, 64), 'invalid logical issue')
    return f'{kind}/{identity}.aesgcm'


@dataclass(frozen=True)
class ExactIntent:
    issue: str
    predecessor_blob: str
    manifest_sha256: str
    private_package_sha256: str
    original_sha256: str
    outgoing_sha256: str
    protected_head: str
    owner_assertion_sha256: str
    repeat_approval_sha256: str
    run_id: str
    expires_at: int

    def digest(self):
        for key in ('issue', 'manifest_sha256', 'private_package_sha256', 'original_sha256',
                    'outgoing_sha256', 'owner_assertion_sha256', 'repeat_approval_sha256'):
            require(is_hex(getattr(self, key), 64), 'intent pin unavailable')
        for key in ('predecessor_blob', 'protected_head'):
            require(is_hex(getattr(self, key), 40), 'intent object pin unavailable')
        require(isinstance(self.run_id, str) and re.fullmatch(r'[0-9]{1,30}', self.run_id),
                'one exact run required')
        require(type(self.expires_at) is int, 'intent expiry unavailable')
        require(self.owner_assertion_sha256 != self.repeat_approval_sha256,
                'declaration and repeat approval require separate evidence')
        return sha256(json.dumps(asdict(self), sort_keys=True, separators=(',', ':')).encode()).hexdigest()


@dataclass(frozen=True)
class Snapshot:
    archive_oid: str
    ledger_oid: str
    archive_entries: tuple
    ledger_entries: tuple

    def archive(self):
        require(is_hex(self.archive_oid, 40) and is_hex(self.ledger_oid, 40), 'missing ref pin')
        def validate(rows):
            require(type(rows) is tuple and bool(rows), 'complete immutable tree required')
            entries = dict(rows)
            require(len(entries) == len(rows) and
                    all(isinstance(p, str) and is_hex(oid, 40) for p, oid in entries.items()),
                    'private snapshot invalid')
            return entries
        require('ledger.json' in validate(self.ledger_entries), 'complete legacy ledger unavailable')
        return validate(self.archive_entries)


def archive_cas_payload(expected_head, successor, ciphertext):
    require(is_hex(expected_head, 40), 'archive CAS ref unavailable')
    require(isinstance(successor, str) and re.fullmatch(r'api-issue-successors/[a-f0-9]{64}\.aesgcm', successor),
            'successor write outside private journal refused')
    require(isinstance(ciphertext, bytes) and ciphertext.startswith(RECORD_PREFIX) and
            len(RECORD_PREFIX) + 43 < len(ciphertext) <= 1024 * 1024, 'encrypted record required')
    return {'query': COMMIT_ON_BRANCH, 'variables': {'input': {
        'branch': {'repositoryNameWithOwner': REPO, 'branchName': ARCHIVE_REF.removeprefix('refs/heads/')},
        'expectedHeadOid': expected_head,
        'message': {'headline': 'Persist encrypted issue successor [skip ci]'},
        'fileChanges': {'additions': [{'path': successor, 'contents': b64encode(ciphertext).decode('ascii')}]},
    }}}


class Successor:
    """One local worker. No automatic resume, repeat, transport or old claim edit.

    attest(intent, basis, snapshot) must authenticate the two distinct owner messages,
    exact reviewed protected CI head and actual privacy result, and verify a currently
    valid governance-qualified operator fence, queue and both expected refs. It returns
    the digest of the unchanged fence evidence; this controller never supplies it.
    read_snapshot() must read both full ref identities and a complete immutable archive
    tree with missing/truncated data refused. mutate(payload) is a no-retry transport.
    """

    def __init__(self, intent, *, now, attest, read_snapshot, encrypt, mutate):
        require(type(intent) is ExactIntent, 'exact owner intent required')
        self._intent = intent
        self._intent_digest = intent.digest()
        self._now, self._attest, self._read = now, attest, read_snapshot
        self._encrypt, self._mutate = encrypt, mutate
        self._prior = opaque_path('api-issues', intent.issue)
        self._successor = opaque_path('api-issue-successors', intent.issue)
        self._state = 'new'
        self._proof = None
        self._snapshot = None
        self._record_oid = None

    def _check(self, snapshot):
        require(type(snapshot) is Snapshot, 'complete current refs unavailable')
        require(self._now() < self._intent.expires_at, 'exact repeat intent expired')
        entries = snapshot.archive()
        require(entries.get(self._prior) == self._intent.predecessor_blob, 'predecessor hold moved')
        proof = self._attest(self._intent, OWNER_BASIS, snapshot)
        require(is_hex(proof, 64), 'live operator fence, owner authority, or protected review missing')
        require(self._proof is None or proof == self._proof, 'operator fence changed')
        return entries, proof

    def _persist(self, before, next_state):
        entries, proof = self._check(before)
        require(self._read() == before, 'live refs changed before CAS')
        require(entries.get(self._successor) == self._record_oid, 'successor already held or moved')
        ciphertext = self._encrypt({'schemaVersion': 1, 'basis': OWNER_BASIS, 'noReplay': True,
                                    'state': next_state, 'intent': asdict(self._intent),
                                    'intentSha256': self._intent_digest, 'operatorFenceSha256': proof,
                                    'priorArchiveOid': before.archive_oid, 'ledgerOid': before.ledger_oid})
        payload = archive_cas_payload(before.archive_oid, self._successor, ciphertext)
        expected = dict(entries)
        expected[self._successor] = blob_oid(ciphertext)
        # Poison before the call: exception, lost acknowledgement, or an unexpected
        # readback leaves the lane held, even if the write did commit.
        self._state = 'held'
        try:
            response = self._mutate(payload)
            require(isinstance(response, dict) and not response.get('errors'), 'archive CAS not acknowledged')
            new_oid = response['data']['createCommitOnBranch']['commit']['oid']
            require(is_hex(new_oid, 40) and new_oid != before.archive_oid, 'invalid archive CAS result')
            after = self._read()
            require(type(after) is Snapshot and after.archive_oid == new_oid and
                    after.ledger_oid == before.ledger_oid and after.ledger_entries == before.ledger_entries
                    and after.archive() == expected,
                    'unexpected private refs or blobs after CAS')
            self._proof = proof
            self._check(after)
            require(self._read() == after, 'live refs changed after CAS')
        except Exception:
            raise Held('archive CAS outcome held for reconciliation; do not retry') from None
        self._snapshot, self._record_oid, self._state = after, expected[self._successor], next_state
        return self._record_oid

    def reserve(self):
        require(self._state == 'new', 'successor reserve cannot be repeated')
        return self._persist(self._read(), 'reserved')

    def start(self):
        require(self._state == 'reserved', 'only this worker may consume its fresh reservation')
        try:
            require(self._read() == self._snapshot, 'private refs moved before consumption')
            return self._persist(self._snapshot, 'started')
        except Exception:
            self._state = 'held'
            raise


def read_fenced_snapshot(env, *, heads, trees):
    """Adapt the existing complete two-tree reader, checking ref drift around it.

    The injected `heads` callback returns the two (ref, oid) pairs it read, and the pair is
    asserted against ARCHIVE_REF and LEDGER_REF here: an adapter wired to the wrong refs is
    refused instead of reading a fenced snapshot that archive_cas_payload does not write.
    This is an observation guard, not a cross-ref transaction or an ABA fence.
    """
    def read_heads():
        rows = heads(env)
        require(isinstance(rows, (list, tuple)) and len(rows) == 2, 'private ref read refused')
        pairs = []
        for row in rows:
            require(isinstance(row, (list, tuple)) and len(row) == 2, 'private ref read refused')
            ref, oid = row
            require(is_hex(oid, 40), 'private ref read refused')
            pairs.append((ref, oid))
        require(tuple(ref for ref, _ in pairs) == (ARCHIVE_REF, LEDGER_REF), 'private ref pair refused')
        return tuple(oid for _, oid in pairs)

    before = read_heads()
    result = trees(env)
    require(isinstance(result, list) and len(result) == 2 and all(type(x) is dict for x in result),
            'complete private trees unavailable')
    require(read_heads() == before, 'private refs moved during tree read')
    snapshot = Snapshot(*before, *(tuple(sorted(rows.items())) for rows in result))
    snapshot.archive()
    return snapshot
