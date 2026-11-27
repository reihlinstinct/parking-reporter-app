"""Bounded read-only retrieval of a complete private Git tree.

Only malformed JSON is re-read, once. A well-formed but truncated, oversized,
empty or invalid tree is refused immediately. No municipal action is retried.
"""
import json

from live_batch_input import need


def read_complete_tree(fetch, validate):
    """fetch supplies bytes from the same immutable tree URL on both attempts."""
    for attempt in range(2):
        raw = fetch()
        need(isinstance(raw, bytes), 'history response bytes required')
        # The byte cap applies before parsing and is never a retry condition.
        if len(raw) > 8 * 1024 * 1024:
            return validate(raw)
        try:
            json.loads(raw)
        except (ValueError, UnicodeError, RecursionError):
            if attempt == 0:
                continue
        return validate(raw)
    raise AssertionError('unreachable')
