"""Refuse unsafe evidence before encryption/upload. Fixed errors only.

Mirror the production GNU tar root exclusions, not recursive basename exclusions.
Nested history.git/input.zip* paths are archived and therefore scanned. Symlinks
are refused even in excluded trees. Traversal and read failures fail closed.
Recognition covers supported token formats and >=8-byte exact values from the
existing allowlisted environment only, not arbitrary/encoded/split credentials.
This preflight is not a race-proof snapshot against concurrent file mutation.
"""
import os
from pathlib import Path
import re
import sys

FORBIDDEN_NAMES = {'ipsec.conf', 'ipsec.secrets', 'xl2tpd.conf', 'strongswan.conf',
                   'ppp-options', 'cleanup-key', 'generated-config.json', 'charon-private.log'}
CREDENTIAL_NAMES = ('VPN_L2TP_PSK', 'VPN_L2TP_PASSWORD', 'TRIAL_DATA_KEY',
                    'PRIVATE_LOOKUP_READ_TOKEN', 'PRIVATE_LOOKUP_WRITE_TOKEN', 'GITHUB_TOKEN')
TOKEN = re.compile(rb'(?:github_pat_[A-Za-z0-9_]{40,}|gh[pousr]_[A-Za-z0-9]{30,})')


def evidence_paths(root):
    # Unlike Path.rglob, os.walk with onerror cannot silently skip unreadable trees.
    def refused(_error):
        raise ValueError('Evidence traversal refused') from None
    for directory, directories, files in os.walk(root, onerror=refused, followlinks=False):
        for name in directories + files:
            yield Path(directory) / name


def validate(root, env=os.environ):
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('Evidence boundary refused')
    secrets = [env[name].encode() for name in CREDENTIAL_NAMES if len(env.get(name, '')) >= 8]
    for path in evidence_paths(root):
        # These inputs are never archived, but links are refused everywhere.
        if path.is_symlink():
            raise ValueError('Evidence boundary refused')
        # GNU tar's ./-prefixed exclusions apply only at the archive root.
        # Nested names remain included, so they must be inspected here.
        first = path.relative_to(root).parts[0]
        if first == 'history.git' or first.startswith('input.zip'):
            continue
        if path.name in FORBIDDEN_NAMES:
            raise ValueError('Evidence credential file refused')
        if not path.is_file():
            if path.is_dir():
                continue
            raise ValueError('Evidence special file refused')
        # Stream large photos and ciphertext with overlap for boundary-spanning matches.
        overlap = max([256] + [len(value) for value in secrets])
        tail = b''
        with path.open('rb') as stream:
            while block := stream.read(65536):
                value = tail + block
                if TOKEN.search(value) or any(secret in value for secret in secrets):
                    raise ValueError('Evidence credential content refused')
                tail = value[-overlap:]


if __name__ == '__main__':
    try:
        if len(sys.argv) != 2:
            raise ValueError('Evidence boundary refused')
        validate(sys.argv[1])
    except Exception:
        raise SystemExit('Evidence safety check failed; artifact not created') from None
