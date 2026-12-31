"""Public, non-secret reasons for a refused source guard, plus a bounded wait for pending checks.

Nothing here relaxes admission. Success still needs every non-own check on the exact source to be
completed with success or skipped. A failure, a missing check, a moved branch or an expired
approval refuses immediately. Only the single state "no check failed, some are still queued or
running" may be re-read within a short bound, and every read re-runs the WHOLE guard (refs, pins,
expiry, evidence), never just the check list. Output is a fixed token plus counts and
sanitized public check names. No private input, response body, credential or path is printed.
"""
import http.client
import re
import time
import urllib.error

from live_batch_input import InvalidBatch

GOOD = {'success', 'skipped'}
# A check that did not run says nothing about the source. For a name the lane requires it is a
# refusal, not green; only checks that are skipped on purpose on this path may stay green.
SKIPPED = {'skipped'}
# Below the 5-minute timeout-minutes of the submission-source/batch-source jobs, so a bounded
# wait still leaves room for the reads and the clean CHECKS_PENDING line before Actions kills the job.
MAX_WAIT_SECONDS = 180
NAME = re.compile(r'[A-Za-z0-9 ()_.:/#-]{1,60}\Z')
TOKEN = re.compile(r'[A-Za-z][A-Za-z0-9 ,.\'-]{0,79}\Z')
# A transport refusal is named the way the read line already names it: the class, from a fixed
# vocabulary, and only when the error really is one of these types. Everything else keeps the
# UNEXPECTED_ token, so a caller cannot choose its own token by naming a class (issue #1180).
TRANSPORT_TYPES = (urllib.error.URLError, TimeoutError, http.client.HTTPException, OSError)
TRANSPORT_CLASSES = frozenset({'URLError', 'TimeoutError', 'HTTPException', 'RemoteDisconnected',
                               'IncompleteRead', 'ConnectionResetError', 'ConnectionAbortedError',
                               'BrokenPipeError', 'SSLError', 'SSLCertVerificationError', 'OSError'})


class SourcePending(InvalidBatch):
    """Only unfinished checks stand between the exact source and admission."""


class SourceRefusal(InvalidBatch):
    def __init__(self, message, token, detail=''):
        super().__init__(message)
        self.token, self.detail = token, detail


def _names(rows):
    clean = []
    for row in rows[:10]:
        name = row.get('name')
        clean.append(name if isinstance(name, str) and NAME.fullmatch(name) else 'other')
    return ','.join(clean)


def check_green(rows, message, required=frozenset()):
    """Raise unless every row is completed with a good conclusion. Never admits anything else.

    `required` names the checks this lane cannot do without. A required check that was skipped
    or neutral did not run, so it is refused exactly like a failure; a scheduled or conditional
    check outside `required` may still be skipped on purpose.
    """
    unfinished = [r for r in rows if r.get('status') != 'completed']
    failed = [r for r in rows if r.get('status') == 'completed'
              and (r.get('conclusion') not in GOOD
                   or (r.get('conclusion') in SKIPPED and r.get('name') in required))]
    if failed:
        raise SourceRefusal(message, 'CHECKS_FAILED', f'failed={len(failed)} pending={len(unfinished)} names={_names(failed)}')
    if unfinished:
        raise _pending(message, unfinished)


def _pending(message, unfinished):
    error = SourcePending(message)
    error.token, error.detail = 'CHECKS_PENDING', f'pending={len(unfinished)} names={_names(unfinished)}'
    return error


def reason(error):
    """One fixed log line fragment for a refusal. Class name only for anything unexpected."""
    # Only our two concrete refusal classes can carry structured diagnostic attributes.
    # Even those attributes are validated at the output boundary, not trusted merely
    # because an exception happened to expose a truthy token/detail property.
    if type(error) in (SourcePending, SourceRefusal):
        token = getattr(error, 'token', None)
        detail = getattr(error, 'detail', '')
        valid = type(token) is str and token in {'CHECKS_PENDING', 'CHECKS_FAILED'}
        shape = r'pending=[0-9]{1,3} names=(.*)' if token == 'CHECKS_PENDING' else r'failed=[0-9]{1,3} pending=[0-9]{1,3} names=(.*)'
        match = re.fullmatch(shape, detail) if type(detail) is str and len(detail) <= 700 else None
        names = match.group(1).split(',') if match else []
        if valid and 1 <= len(names) <= 10 and all(NAME.fullmatch(name) for name in names):
            return f'reason={token} {detail}'
        return 'reason=INVALID_DIAGNOSTIC'
    message = str(error)
    if isinstance(error, InvalidBatch) and TOKEN.fullmatch(message):
        return 'reason=' + re.sub(r'[^A-Z0-9]+', '_', message.upper()).strip('_')
    name = re.sub(r'[^A-Za-z0-9]', '', type(error).__name__)[:40]
    if name in TRANSPORT_CLASSES and isinstance(error, TRANSPORT_TYPES):
        return 'reason=TRANSPORT_' + name
    return 'reason=UNEXPECTED_' + name


def guard_with_wait(guard_once, wait_seconds, sleep=time.sleep, clock=time.monotonic, interval=10):
    """Run the whole guard; re-run it only after SourcePending, for at most wait_seconds."""
    wait_seconds = max(0, min(int(wait_seconds), MAX_WAIT_SECONDS))
    deadline = clock() + wait_seconds
    while True:
        try:
            return guard_once()
        except SourcePending:
            remaining = deadline - clock()
            if remaining <= 0:
                raise
            sleep(min(interval, remaining))


def wait_from_env(env, default=0):
    value = env.get('SOURCE_PENDING_WAIT_SECONDS', '')
    # A malformed explicit value never silently falls back to the default wait: it disables the
    # wait (fail closed, immediate refusal) so a typo cannot add delay the operator did not ask for.
    if value == '':
        return default
    return int(value) if re.fullmatch('[0-9]{1,3}', value) else 0
