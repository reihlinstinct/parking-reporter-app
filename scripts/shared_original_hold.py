"""Portable no-replay marker for an approved writer outside the normal controller.

This module has no network or effect permissions. A caller cannot substitute a
local marker for persistence in the shared, fenced private history.
"""
import re

from live_batch_input import need

PREFIX = 'ledger/shared-original-holds/'
HEX = re.compile(r'[0-9a-f]{64}\Z')
PATH = re.compile(re.escape(PREFIX) + r'([0-9a-f]{64})\.json\Z')


def original_hold(original_sha256):
    """Return a private path and minimal permanent hold, not a receipt or grant."""
    need(isinstance(original_sha256, str) and HEX.fullmatch(original_sha256),
         'shared original identity refused')
    return PREFIX + original_sha256 + '.json', {
        'schemaVersion': 1, 'kind': 'shared-original-hold',
        'originalSha256': original_sha256, 'noReplay': True,
    }


def validate_hold_path(path):
    match = PATH.fullmatch(path)
    need(match is not None, 'shared original hold path refused')
    return match[1]


def check_shared_original_hold(path, record, current_shas):
    """Validate parked holds even when they do not match a current original."""
    identity = validate_hold_path(path)
    _, expected = original_hold(identity)
    need(isinstance(record, dict) and type(record.get('schemaVersion')) is int and
         record.get('noReplay') is True and record == expected,
         'shared original hold record refused')
    need(identity not in current_shas, 'shared original already held; reconcile without replay')
