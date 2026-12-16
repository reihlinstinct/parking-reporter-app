"""One bounded read of this reporter's explicitly selected current-day cases. No municipal write API."""
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo
import http.client
import json
import os
from pathlib import Path
import re
import ssl
import urllib.parse
import urllib.request
import urllib.error

BASE = 'https://api.jerusalem.muni.il/CRMCityConnect/api/jerusalem/'
MAX_BYTES = 16 * 1024 * 1024

ERROR_CODES = frozenset({
    'IDENTITY', 'LOGIN_SIZE', 'LOGIN_SHAPE', 'LOGIN_RESULT_MISSING', 'LOGIN_RESULT', 'LOGIN_TOKEN',
    'CASES_SIZE', 'CASES_SHAPE', 'CASES_RESULT_MISSING', 'CASES_RESULT', 'CASES_LIST',
    'CASES_ITEM', 'DAY_SCOPE', 'CONFIG_MISSING', 'INVALID_JSON',
    'INVALID_ENCODING', 'TIMEOUT', 'TRANSPORT', 'LOCAL_IO', 'INTERNAL',
})
PHASES = frozenset({'PREFLIGHT', 'LOGIN_REQUEST', 'LOGIN_RESPONSE',
                    'CASES_REQUEST', 'CASES_RESPONSE', 'STAGING_WRITE'})

class ReadFailure(ValueError):
    def __init__(self, code, message):
        self.code = code if code in ERROR_CODES else 'INTERNAL'
        super().__init__(message)

def safe_failure_code(error, phase=None):
    """Never return exception text, URLs, payloads or arbitrary field names."""
    if isinstance(error, ReadFailure):
        return error.code if error.code in ERROR_CODES else 'INTERNAL'
    if isinstance(error, urllib.error.HTTPError):
        return 'HTTP_' + str(error.code) if type(error.code) is int and 300 <= error.code <= 599 else 'INTERNAL'
    if isinstance(error, json.JSONDecodeError): return 'INVALID_JSON'
    if isinstance(error, UnicodeError): return 'INVALID_ENCODING'
    if phase == 'STAGING_WRITE' and isinstance(error, OSError): return 'LOCAL_IO'
    if isinstance(error, TimeoutError): return 'TIMEOUT'
    if isinstance(error, urllib.error.URLError): return 'TRANSPORT'
    # Outside staging, recognized response-body I/O faults have fixed transport codes.
    if isinstance(error, (http.client.IncompleteRead, http.client.RemoteDisconnected,
                          ConnectionResetError, ConnectionAbortedError, BrokenPipeError,
                          ssl.SSLError)):
        return 'TRANSPORT'
    if isinstance(error, KeyError): return 'CONFIG_MISSING'
    if isinstance(error, OSError): return 'LOCAL_IO'
    return 'INTERNAL'

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None

def assert_read_day(now=None, env=None):
    """One current-day read, bounded by explicit invocation day and expiry.

    This validates invocation scope; it is not a grant of permission. The caller
    still needs owner authority and the exact-source independent review guard.
    """
    env = os.environ if env is None else env
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ReadFailure('DAY_SCOPE', 'aware time required')
    try:
        raw_day, raw_expiry = env['READ_DAY'], env['READ_EXPIRES_AT']
        if not isinstance(raw_day, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', raw_day):
            raise ValueError()
        day = date.fromisoformat(raw_day)
        expiry = datetime.fromisoformat(raw_expiry.replace('Z', '+00:00'))
        if expiry.tzinfo is None or expiry.utcoffset() is None:
            raise ValueError()
        if not 0 < (expiry - now).total_seconds() <= 21600:
            raise ValueError()
        local = now.astimezone(ZoneInfo('Asia/Jerusalem'))
        if local.date() != day or expiry.astimezone(ZoneInfo('Asia/Jerusalem')).date() != day:
            raise ValueError()
        return day
    except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
        raise ReadFailure('DAY_SCOPE', 'current-day invocation scope refused') from None

MAX_HISTORY_DAYS = 90
# Upper bound: the GetContactCases API documents only the `from` lower bound, and
# no upper-bound contract is verified, so none is sent. A response may therefore
# hold records newer than the window (for example future-dated ones). They are
# fetched in memory only; on_authorized_day drops everything after `day` locally
# before anything is staged, written or encrypted.

def history_start(day, env=None):
    """Optional READ_FROM: first Jerusalem day of a bounded history window ending on `day` (today)."""
    env = os.environ if env is None else env
    raw = env.get('READ_FROM')
    if raw is None:
        return day
    try:
        if not isinstance(raw, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', raw):
            raise ValueError()
        start = date.fromisoformat(raw)
        if start > day or (day - start).days > MAX_HISTORY_DAYS:
            raise ValueError()
        return start
    except (ValueError, TypeError, OverflowError):
        raise ReadFailure('DAY_SCOPE', 'history window refused') from None

def exclusion_reason(record, day, start=None):
    # Same fail-closed filter as before, now with the exclusion class reported.
    # Returns None when the record is kept. Counts only; no record content.
    value = record.get('createdon')
    if not isinstance(value, str) or not re.fullmatch(
            r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,7})?(?:Z|[+-]\d{2}:\d{2})?', value):
        return 'malformed_timestamp'
    try:
        stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if stamp.tzinfo is None:
            utc_day = stamp.replace(tzinfo=timezone.utc).astimezone(ZoneInfo('Asia/Jerusalem')).date()
            utc_in = (start or day) <= utc_day <= day
            local = stamp.replace(tzinfo=ZoneInfo('Asia/Jerusalem')).date()
            local_in = (start or day) <= local <= day
            if utc_in and local_in:
                return None
            return 'ambiguous_timezone' if utc_in != local_in else 'outside_authorized_day'
        local = stamp.astimezone(ZoneInfo('Asia/Jerusalem')).date()
        return None if (start or day) <= local <= day else 'outside_authorized_day'
    except (ValueError, OverflowError):
        return 'malformed_timestamp'

def on_authorized_day(record, day, start=None):
    # The established app history contract uses createdon. Unzoned provider
    # timestamps have no proven zone. Keep only dates that agree under both
    # UTC and Jerusalem interpretations; explicit offsets are converted.
    return exclusion_reason(record, day, start) is None

def run(env, opener, clock=None, phase=lambda value: None):
    clock = clock or (lambda: datetime.now(timezone.utc))
    day = assert_read_day(clock(), env)
    start = history_start(day, env)
    identity = env['REPORTER_ID_NUMBER']
    if not re.fullmatch(r'[0-9]{9}', identity):
        raise ReadFailure('IDENTITY', 'identity refused')
    headers = {'Content-Type':'text/plain','User-Agent':'App 106',
               'Ocp-Apim-Subscription-Key':env['J106_SUBSCRIPTION_KEY']}
    request = urllib.request.Request(BASE+'Login', method='POST', headers=headers,
        data=json.dumps({'UserName':env['J106_APP_USERNAME'],
                         'Password':env['J106_APP_PASSWORD']}).encode())
    phase('LOGIN_REQUEST')
    with opener.open(request, timeout=45) as response:
        raw = response.read(65537)
    phase('LOGIN_RESPONSE')
    if len(raw) > 65536:
        raise ReadFailure('LOGIN_SIZE', 'login size refused')
    login = json.loads(raw)
    if not isinstance(login, dict):
        raise ReadFailure('LOGIN_SHAPE', 'login shape refused')
    token = login.get('Token')
    if 'Success' not in login:
        raise ReadFailure('LOGIN_RESULT_MISSING', 'login refused')
    if login.get('Success') is not True:
        raise ReadFailure('LOGIN_RESULT', 'login refused')
    if not isinstance(token,str) or not token or len(token)>4096:
        raise ReadFailure('LOGIN_TOKEN', 'login refused')
    endpoint = BASE+'GetContactCases/'+urllib.parse.quote(token,safe='')+'/100000000/'+identity+'?from='+start.isoformat()+'&caseType=2'
    request = urllib.request.Request(endpoint, method='GET', headers=headers)
    # Recheck after Login as well: even that request may cross midnight.
    assert_read_day(clock(), env)
    phase('CASES_REQUEST')
    with opener.open(request, timeout=45) as response:
        raw = response.read(MAX_BYTES+1)
    phase('CASES_RESPONSE')
    # The API has only a documented lower bound. Never retain a response that
    # crossed the authorized day; do not invent an undocumented upper parameter.
    assert_read_day(clock(), env)
    if len(raw)>MAX_BYTES:
        raise ReadFailure('CASES_SIZE', 'cases size refused')
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ReadFailure('CASES_SHAPE', 'case shape refused')
    incidents = data.get('incidents')
    if 'is_success' not in data:
        raise ReadFailure('CASES_RESULT_MISSING', 'case shape refused')
    if data.get('is_success') is not True:
        raise ReadFailure('CASES_RESULT', 'case shape refused')
    if not isinstance(incidents,list):
        raise ReadFailure('CASES_LIST', 'case shape refused')
    if any(not isinstance(c,dict) for c in incidents):
        raise ReadFailure('CASES_ITEM', 'case shape refused')
    # Keep the bounded own-reporter day slice encrypted. Match plates only after
    # private decryption; no report identifiers belong in public source code.
    kept = []
    excluded = {'malformed_timestamp': 0, 'ambiguous_timezone': 0, 'outside_authorized_day': 0}
    for record in incidents:
        reason = exclusion_reason(record, day, start)
        if reason is None:
            kept.append(record)
        else:
            excluded[reason] += 1
    return {'date':day.isoformat(), 'from':start.isoformat(), 'day_records':kept,
            'total_records':len(incidents), 'excluded_records':len(incidents)-len(kept),
            'excluded_malformed_timestamps':excluded['malformed_timestamp'],
            'excluded_ambiguous_timezone':excluded['ambiguous_timezone'],
            'excluded_outside_authorized_day':excluded['outside_authorized_day']}

def main(env=None, opener=None, clock=None, emit=print, staging=Path('/tmp/city-readonly')):
    # The only public diagnostic is a pair of fixed enum values. In particular,
    # str(error), repr(error), response bodies and request URLs never reach emit.
    current_phase = 'PREFLIGHT'
    def progress(value):
        nonlocal current_phase
        current_phase = value if value in PHASES else 'PREFLIGHT'
    try:
        result=run(os.environ if env is None else env,
                   opener or urllib.request.build_opener(NoRedirect()), clock=clock, phase=progress)
        progress('STAGING_WRITE')
        target=staging/'day-records.json';target.parent.mkdir(mode=0o700,exist_ok=True)
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
        emit('READ_ONLY_COMPLETE_PRIVATE_ARTIFACT')
        return 0
    except Exception as error:
        emit('READ_ONLY_FAILED_' + current_phase + '_' + safe_failure_code(error, current_phase) + '_NO_CASE_WRITES')
        return 1

if __name__=='__main__':
    raise SystemExit(main())
