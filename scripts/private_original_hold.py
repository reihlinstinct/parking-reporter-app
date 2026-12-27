"""Create-only, permanent original holds on the fixed private ledger branch.

Only the guarded one-case workflow consumes this transport. There is no local
CLI, default-branch fallback, delete, retry, or automatic recovery.
"""
import base64
import hashlib
import json
import re
import urllib.request

from live_batch_input import need, no_duplicates
from shared_original_hold import original_hold
from submission_branch import NoRedirect


REPO = 'reihlinstinct/parking-reports'
BRANCH = '106-ledger'
OID = re.compile(r'[0-9a-f]{40}\Z')
MAX_REPLY = 8192
MUTATION = '''mutation HoldOriginal($input: CreateCommitOnBranchInput!) {
  createCommitOnBranch(input: $input) { commit { oid } }
}'''


def valid_oid(oid):
    return isinstance(oid, str) and OID.fullmatch(oid) is not None


class PrivateOriginalHold:
    def __init__(self, token, opener=None):
        need(isinstance(token, str) and bool(token.strip()), 'private ledger credential unavailable')
        self._token = token
        self._opener = opener or urllib.request.build_opener(NoRedirect())

    def _request(self, url, payload=None):
        try:
            req = urllib.request.Request(url, data=None if payload is None else json.dumps(payload).encode(),
                method='GET' if payload is None else 'POST',
                headers={'Authorization': 'Bearer ' + self._token, 'Accept': 'application/vnd.github+json',
                         'X-GitHub-Api-Version': '2022-11-28', 'Content-Type': 'application/json'})
            with self._opener.open(req, timeout=45) as response:
                need(response.status == 200, 'private hold response unacknowledged')
                buf = response.read(MAX_REPLY + 1)
                need(len(buf) <= MAX_REPLY, 'private hold response too large')
            value = json.loads(buf, object_pairs_hook=no_duplicates)
            need(isinstance(value, dict), 'private hold response refused')
            return value
        except Exception:
            raise ValueError('private hold request unverified; reconcile without replay') from None

    def claim(self, original, ledger):
        """Use the same immutable commit for absence and the server-side CAS."""
        path, marker = original_hold(original)
        expected = ledger.commit
        need(valid_oid(expected) and 'ledger.json' in ledger.entries, 'immutable ledger snapshot required')
        ancestors = ('ledger', 'ledger/shared-original-holds')
        need(not any(p in ancestors or p == path or p.startswith(path + '/') for p in ledger.entries),
             'original already held or hold path blocked; reconcile without replay')
        raw = (json.dumps(marker, sort_keys=True, separators=(',', ':')) + '\n').encode()
        encoded = base64.b64encode(raw).decode('ascii')
        reply = self._request('https://api.github.com/graphql', {'query': MUTATION, 'variables': {'input': {
            'branch': {'repositoryNameWithOwner': REPO, 'branchName': BRANCH},
            'expectedHeadOid': expected, 'message': {'headline': 'Reserve private original; no replay'},
            'fileChanges': {'additions': [{'path': path, 'contents': encoded}]},
        }}})
        try:
            need(not reply.get('errors'), 'private hold not acknowledged')
            revision = reply['data']['createCommitOnBranch']['commit']['oid']
            need(valid_oid(revision) and revision != expected, 'private hold commit unverified')
        except (KeyError, TypeError, ValueError):
            raise ValueError('private hold commit unverified; reconcile without replay') from None
        stored = self._request(f'https://api.github.com/repos/{REPO}/contents/{path}?ref={revision}')
        oid = hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\x00' + raw, usedforsecurity=False).hexdigest()
        try:
            need(stored.get('path') == path and stored.get('type') == 'file' and
                 stored.get('encoding') == 'base64' and stored.get('sha') == oid and
                 type(stored.get('size')) is int and stored['size'] == len(raw) and
                 base64.b64decode(''.join(stored['content'].split()), validate=True) == raw,
                 'private hold bytes unverified')
        except (KeyError, TypeError, ValueError, AttributeError):
            raise ValueError('private hold readback unverified; reconcile without replay') from None
        return revision
