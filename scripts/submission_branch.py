"""One approved submission from an ephemeral exact-green-source branch, never a batch."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import ssl
import subprocess
import time
import urllib.request
from datetime import datetime, timezone

from live_batch_input import need
import source_diagnostics as diagnostics
from supervised_api_trial import PrivateTrialClaim, encrypt_record
from two_car_ci import execute, validate_package

REPOSITORY = 'reihlinstinct/parking-reporter-app'
REPOSITORY_ID = '1411863751'
OWNER_ID = '337939899'
# Execution mirrors do not supply development-source review or CI evidence.
EXECUTION_REPOSITORIES = {REPOSITORY: REPOSITORY_ID,
                          'civic-form-tools/parking-reporter-app': '1475764912'}
KNOWN_GOOD_TAG = 'route-known-good-executable-20261121'
GOOD = {'success', 'skipped'}
REQUIRED_CHECKS = {'build', 'emulator', 'emulator (29)', 'emulator (30)', 'emulator (36)',
                   'standalone', 'Scaffolding and policy checks', 'Python tooling smoke test',
                   'Live staging regression (first-install files dir)', 'layout',
                   'Scorecard regression guard'}
# Check rows this lane and its sibling lane write themselves. Packaging is dispatched on
# main, so its `package` row lands on the head this lane would file from; it describes that
# packaging attempt, not the source's technical CI, and one failed packaging dispatch must
# not close the filing route (docs/SUBMISSION_BRANCH.md, "Keeping the route open").
LANE_CHECK_NAMES = frozenset({'submission-source', 'submit-one', 'package'})


class RedirectRefused(ValueError):
    """A redirect refused before any body was read: an answer, not a transport failure."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise RedirectRefused('redirect refused')


def execution_identity(env):
    return EXECUTION_REPOSITORIES.get(env.get('GITHUB_REPOSITORY')) == env.get('GITHUB_REPOSITORY_ID') and bool(env.get('GITHUB_REPOSITORY_ID'))


def github_execution_read(path, env):
    need(execution_identity(env), 'execution repository refused')
    return _github_read(env['GITHUB_REPOSITORY'], path, env)


def github_read(path, env):
    return _github_read(REPOSITORY, path, env)


# A bounded retry for a read that failed for a reason a second read can fix: a 5xx from the API
# or a gateway, a transport failure (including one raised mid-body, after the headers arrived),
# and a body that is not JSON at all. The retry repeats this single read only; it never re-runs
# admission, and the last attempt still refuses the guard.
READ_ATTEMPTS = 3
READ_BACKOFF_SECONDS = 2.0
# A 5xx is the API or a gateway failing transiently. A 4xx is an answer: never retried.
RETRYABLE_HTTP = frozenset({500, 502, 503, 504})
# Transport failures worth a second read: the connection never opened, or it dropped while the
# body was being read. A mid-body drop raises http.client.HTTPException (RemoteDisconnected,
# IncompleteRead) or an OSError (ConnectionResetError and friends), not URLError.
RETRYABLE_TRANSPORT = (urllib.error.URLError, TimeoutError, http.client.HTTPException, OSError)
# The class is printed only when it is one of these: a fixed vocabulary, like the rest of the line.
TRANSPORT_CLASSES = frozenset({'URLError', 'TimeoutError', 'HTTPException', 'RemoteDisconnected',
                               'IncompleteRead', 'ConnectionResetError', 'ConnectionAbortedError',
                               'BrokenPipeError', 'SSLError', 'SSLCertVerificationError', 'OSError'})
SAFE_ENDPOINT = re.compile(r'/[A-Za-z0-9._~/?=&%-]{1,400}\Z')
SAFE_MEDIA_TYPE = re.compile(r'[a-z0-9][a-z0-9.+-]{0,80}/[a-z0-9][a-z0-9.+-]{0,80}\Z')


def certificate_failure(error):
    """True when the read failed because a certificate did not verify.

    urllib wraps every OSError from the handshake in URLError, so the certificate error is the
    URLError's .reason rather than the exception that reaches the retry loop. A bare
    SSLCertVerificationError raised by an opener is recognised too.
    """
    reason = getattr(error, 'reason', error)
    return isinstance(reason, ssl.SSLCertVerificationError)


def transport_reason(error):
    """`TRANSPORT`, plus the exception class when it is part of the fixed vocabulary."""
    name = type(error).__name__
    return 'TRANSPORT' + (' class=' + name if name in TRANSPORT_CLASSES else '')


def status_token(status):
    """Fixed status vocabulary, shared so every diagnostic line names a status the same way."""
    return str(status) if type(status) is int and 100 <= status <= 599 else 'unknown'


def read_diagnostic(repository, path, status, content_type, size):
    """Fixed public vocabulary: endpoint shape, status, media type and body length only."""
    endpoint = '/repos/' + repository + path
    media = content_type.split(';')[0].strip().lower() if isinstance(content_type, str) else ''
    return ('endpoint=' + (endpoint if SAFE_ENDPOINT.fullmatch(endpoint) else 'other') +
            ' status=' + status_token(status) +
            ' content_type=' + (media if SAFE_MEDIA_TYPE.fullmatch(media) else 'other') +
            ' body_bytes=' + (str(size) if type(size) is int and size >= 0 else 'unknown'))


def _read_once(repository, path, env):
    request = urllib.request.Request('https://api.github.com/repos/' + repository + path,
        headers={'Authorization': 'Bearer ' + env['GITHUB_TOKEN'],
                 'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28'})
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=45) as response:
        status = getattr(response, 'status', None)
        headers = getattr(response, 'headers', None)
        content_type = headers.get('Content-Type') if headers is not None else None
        raw = response.read(2 * 1024 * 1024 + 1)
    return status, content_type, raw


def _github_read(repository, path, env):
    # Only fixed GitHub repository endpoints. No user-supplied host or URL.
    # The last retried failure, kept so a read that recovers leaves one line in the run log: a
    # blip that repeats across runs is then visible instead of looking like a clean run (#1176).
    recovered = None
    for attempt in range(1, READ_ATTEMPTS + 1):
        last = attempt == READ_ATTEMPTS
        try:
            status, content_type, raw = _read_once(repository, path, env)
        except RedirectRefused:
            # NoRedirect refuses a redirect before any body is read: that is a refusal, not a blip.
            raise
        except urllib.error.HTTPError as error:
            # No body is read from a 5xx: the response object is closed unread, so the byte count
            # is unknown rather than zero.
            closer = getattr(error, 'close', None)
            if closer is not None:
                closer()
            if error.code in RETRYABLE_HTTP and not last:
                recovered = ('HTTP_' + str(error.code), attempt,
                             read_diagnostic(repository, path, error.code, None, None))
                print('GITHUB_READ_RETRY reason=' + recovered[0] + ' attempt=' + str(attempt) +
                      ' ' + recovered[2])
                time.sleep(READ_BACKOFF_SECONDS)
                continue
            print('GITHUB_READ_REFUSED reason=HTTP_' +
                  (str(error.code) if type(error.code) is int and 100 <= error.code <= 599 else 'UNKNOWN') +
                  ' ' + read_diagnostic(repository, path, error.code, None, None))
            raise
        except RETRYABLE_TRANSPORT as error:
            if certificate_failure(error):
                # A certificate that does not verify will not verify on a second read: refuse at
                # once, and name the cause the wrapped URLError would otherwise hide.
                print('GITHUB_READ_REFUSED reason=TRANSPORT class=SSLCertVerificationError ' +
                      read_diagnostic(repository, path, None, None, None))
                raise
            if not last:
                recovered = (transport_reason(error), attempt,
                             read_diagnostic(repository, path, None, None, None))
                print('GITHUB_READ_RETRY reason=' + recovered[0] + ' attempt=' + str(attempt) +
                      ' ' + recovered[2])
                time.sleep(READ_BACKOFF_SECONDS)
                continue
            print('GITHUB_READ_REFUSED reason=' + transport_reason(error) + ' ' +
                  read_diagnostic(repository, path, None, None, None))
            raise
        # An oversize body is refused on the first read: a retry cannot make it smaller.
        need(len(raw) <= 2 * 1024 * 1024, 'source response too large')
        try:
            payload = json.loads(raw)
        except ValueError:
            if not last:
                recovered = ('INVALID_JSON', attempt,
                             read_diagnostic(repository, path, status, content_type, len(raw)))
                print('GITHUB_READ_RETRY reason=' + recovered[0] + ' attempt=' + str(attempt) +
                      ' ' + recovered[2])
                time.sleep(READ_BACKOFF_SECONDS)
                continue
            print('GITHUB_READ_REFUSED reason=INVALID_JSON ' +
                  read_diagnostic(repository, path, status, content_type, len(raw)))
            raise
        if recovered is not None:
            # The reason, attempt and trailing fields describe the attempt that failed; the read
            # that succeeded is named by its own status, so the line cannot be misread as a 5xx
            # answer or as a single failed attempt.
            print('GITHUB_READ_RECOVERED reason=' + recovered[0] + ' attempt=' + str(recovered[1]) +
                  ' recovered_status=' + status_token(status) + ' ' + recovered[2])
        return payload


def pin_inputs(env, now=None):
    now = now or datetime.now(timezone.utc)
    need(execution_identity(env),
         'repository refused')
    need(env.get('GITHUB_EVENT_NAME') == 'workflow_dispatch' and env.get('GITHUB_RUN_ATTEMPT') == '1',
         'only a new manual dispatch is allowed')
    need(env.get('GITHUB_ACTOR_ID') == OWNER_ID and env.get('GITHUB_TRIGGERING_ACTOR') == 'reihlinstinct',
         'actor refused')
    need(env.get('SUBMISSION_CONFIRM') in {'FILE_ONE_APPROVED_CASE', 'FILE_ONE_APPROVED_CABLE_HAZARD', 'FILE_ONE_APPROVED_ABANDONED_BICYCLE', 'FILE_ONE_APPROVED_REPORT'} and
         env.get('TRIAL_OTHER_WRITERS_FENCED') == 'CONFIRMED', 'approval or writer fence missing')
    sha = env.get('GITHUB_SHA', '')
    need(re.fullmatch('[0-9a-f]{40}', sha), 'source SHA refused')
    original = env.get('APPROVED_ORIGINAL_SHA256', '')
    need(re.fullmatch('[0-9a-f]{64}', original), 'original identity refused')
    # A branch belongs to precisely one original photo; no text or plate in its name.
    need(env.get('GITHUB_REF') == 'refs/heads/submission/' + original[:24], 'submission branch refused')
    expires = datetime.fromisoformat(env.get('SUBMISSION_EXPIRES_AT', ''))
    need(expires.utcoffset() is not None and 0 < (expires - now).total_seconds() <= 21600,
         'approval expired or exceeds six hours')
    pin = dict(privateCommit=env.get('BATCH_PRIVATE_REF', ''), batchPath=env.get('BATCH_PRIVATE_PATH', ''),
               outerSha256=env.get('BATCH_APPROVED_OUTER_SHA256', ''),
               trialSha256=env.get('APPROVED_TRIAL_JSON_SHA256', ''), originalSha256=original,
               outgoingSha256=env.get('APPROVED_OUTGOING_SHA256', ''))
    need(re.fullmatch('[0-9a-f]{40}', pin['privateCommit']), 'immutable private ref required')
    need(re.fullmatch(r'batches/[A-Za-z0-9][A-Za-z0-9_-]{0,79}/input\.zip\.enc', pin['batchPath']),
         'private package path refused')
    for key in ('outerSha256', 'trialSha256', 'outgoingSha256'):
        need(re.fullmatch('[0-9a-f]{64}', pin[key]), 'approval digest refused')
    return pin


def source_guard(env, read=github_read, wait=0, sleep=None):
    """`wait` bounds a re-read of the whole guard while ONLY unfinished checks remain; 0 never waits."""
    return diagnostics.guard_with_wait(lambda: _source_guard_once(env, read), wait,
                                       sleep or time.sleep)


def _source_guard_once(env, read):
    pin = pin_inputs(env)
    approved_source = env.get('SUBMISSION_SOURCE_SHA', '')
    policy = env.get('SUBMISSION_SOURCE_POLICY', 'current')
    need(policy in {'current', 'pinned-known-good'}, 'source policy refused')
    need(policy != 'pinned-known-good' or approved_source, 'explicit fallback SHA required')
    need(policy != 'current' or not env.get('SUBMISSION_FALLBACK_PIN'), 'fallback pin requires explicit recovery policy')
    if approved_source:
        need(re.fullmatch('[0-9a-f]{40}', approved_source) and approved_source == env['GITHUB_SHA'],
             'approved green source SHA mismatch')
        if policy == 'pinned-known-good':
            # Explicit, fixed named recovery point. No arbitrary stale-source bypass.
            tag_sha = env.get('SUBMISSION_FALLBACK_PIN', '')
            need(re.fullmatch('[0-9a-f]{40}', tag_sha), 'immutable fallback tag object SHA required')
            # Address the annotated object, never a mutable tag-name ref. Renaming,
            # moving or deleting a ref cannot silently select different source bytes.
            tag = read('/git/tags/' + tag_sha, env)
            need(tag.get('sha') == tag_sha and tag.get('tag') == KNOWN_GOOD_TAG,
                 'fallback annotated tag identity refused')
            obj = tag.get('object', {})
            need(obj.get('type') == 'commit' and obj.get('sha') == approved_source,
                 'source is not exact pinned known-good commit')
        else:
            main = read('/git/ref/heads/main', env)['object']['sha']
            comparison = read('/compare/' + main + '...' + approved_source, env)
            need(comparison.get('behind_by') == 0 and comparison.get('status') in {'ahead', 'identical'} and
                 comparison.get('merge_base_commit', {}).get('sha') == main,
                 'approved source does not contain current main')
        review = read('/commits/' + approved_source + '/status?per_page=100', env)
        statuses = review.get('statuses', [])
        need(review.get('total_count') == len(statuses) and len(statuses) <= 100,
             'independent source review evidence incomplete')
        gates = [r for r in statuses if r.get('context') == 'Independent review gate']
        need(len(gates) == 1 and gates[0].get('state') == 'success',
             'explicit source lacks trusted exact-head independent PASS gate')
    else:
        approved_source = read('/git/ref/heads/main', env)['object']['sha']
    # Source CI is read from the original repo, while the execution ref must
    # independently identify the same approved commit in the fixed mirror.
    execution_read = read if env['GITHUB_REPOSITORY'] == REPOSITORY else github_execution_read
    branch = execution_read('/git/ref/heads/submission/' + pin['originalSha256'][:24], env)
    need(approved_source == env['GITHUB_SHA'] == branch['object']['sha'], 'branch is not exact approved source')
    checks = read('/commits/' + env['GITHUB_SHA'] + '/check-runs?per_page=100', env)
    rows = list(checks.get('check_runs', []))
    total = checks.get('total_count')
    # Page until every check-run row is read; a head with more than one page of
    # runs is not by itself a refusal. Hard cap 10 pages; any empty page,
    # shifting total or over-cap count still refuses closed.
    page = 1
    while isinstance(total, int) and len(rows) < total and page < 10:
        page += 1
        more = read('/commits/' + env['GITHUB_SHA'] + '/check-runs?per_page=100&page=' + str(page), env)
        batch = more.get('check_runs', [])
        need(batch and more.get('total_count') == total, 'incomplete source check evidence')
        rows.extend(batch)
    need(total == len(rows) and 0 < len(rows) <= 1000, 'incomplete source check evidence')
    # This workflow's own checks are necessarily running. Everything else must
    # already have passed on the approved source commit. Explicit-source review
    # status was checked above; it is separate from this technical-CI inventory.
    rows = [c for c in rows if c.get('name') not in LANE_CHECK_NAMES]
    names = {c['name'] for c in rows}
    need(REQUIRED_CHECKS <= names, 'source technical checks missing')
    diagnostics.check_green(rows, 'source technical CI is not green', REQUIRED_CHECKS)
    return pin


def bridge_mode(confirm):
    modes = {'FILE_ONE_APPROVED_CASE': 'TWO_CAR_ONCE',
             'FILE_ONE_APPROVED_CABLE_HAZARD': 'CABLE_HAZARD_ONCE',
             'FILE_ONE_APPROVED_ABANDONED_BICYCLE': 'ABANDONED_BICYCLE_ONCE',
             'FILE_ONE_APPROVED_REPORT': 'APPROVED_REPORT_ONCE'}
    need(confirm in modes, 'case mode refused')
    return modes[confirm]


def main():
    import sys
    env = os.environ
    if sys.argv[1:] == ['--source-only']:
        try:
            source_guard(env, wait=diagnostics.wait_from_env(env, 90))
            print('SUBMISSION_SOURCE_VERIFIED')
            return 0
        except BaseException as error:
            print('SUBMISSION_SOURCE_REFUSED ' + diagnostics.reason(error))
            return 1
    root = Path('/tmp/supervised-api-trial')
    api = None
    try:
        need(not sys.argv[1:], 'unsupported arguments')
        try:
            pin = source_guard(env, wait=diagnostics.wait_from_env(env, 90))
        except BaseException as error:
            # Before any private staging: a fixed public reason for the early refusal.
            print('SUBMISSION_SOURCE_REFUSED ' + diagnostics.reason(error))
            raise
        os.umask(0o077)
        root.mkdir(mode=0o700, exist_ok=False)
        from fetch_live_batch import stage
        stage(root / 'input.zip.enc', env=env, encrypted_only=True)
        subprocess.run(['openssl', 'enc', '-d', '-aes-256-cbc', '-pbkdf2', '-md', 'sha256', '-iter', '200000',
                        '-in', str(root / 'input.zip.enc'), '-out', str(root / 'input.zip'), '-pass', 'env:TRIAL_DATA_KEY'],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        # Parking stays unchanged. Cable hazards require a distinct dispatch confirmation
        # and an exact event/category path, verified live again before any case write.
        cable_hazard = env['SUBMISSION_CONFIRM'] == 'FILE_ONE_APPROVED_CABLE_HAZARD'
        abandoned_bicycle = env['SUBMISSION_CONFIRM'] == 'FILE_ONE_APPROVED_ABANDONED_BICYCLE'
        general_report = env['SUBMISSION_CONFIRM'] == 'FILE_ONE_APPROVED_REPORT'
        if general_report:
            from approved_report import validate_package as validate_general_package
            manifest, approved_photos = validate_general_package(root / 'input.zip', pin)
            for relative, data in approved_photos.items():
                destination = root / relative
                destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                destination.write_bytes(data)
        else:
            trial, photo = validate_package(root / 'input.zip', pin, cable_hazard=cable_hazard, abandoned_bicycle=abandoned_bicycle)
            (root / 'photos').mkdir(mode=0o700)
            (root / 'photos/approved.jpg').write_bytes(photo)
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from trial.l2tp import verify_municipal_routes
        def guard():
            verify_municipal_routes()
            source_guard(env)
        guard()
        keys = ('PATH', 'JAVA_HOME', 'J106_SUBSCRIPTION_KEY', 'J106_APP_USERNAME', 'J106_APP_PASSWORD',
                'REPORTER_FIRST_NAME', 'REPORTER_LAST_NAME', 'REPORTER_PHONE', 'REPORTER_ID_NUMBER', 'REPORTER_EMAIL')
        child = {k: env[k] for k in keys if k in env}
        child.update(CAR_CI_AUTHORIZED=bridge_mode(env['SUBMISSION_CONFIRM']), BATCH_PRIVATE_ROOT=str(root))
        from live_batch_hybrid import BridgeAdapter
        cp = Path('app/build/batch-bridge/classpath.txt').read_text().strip()
        need(bool(cp), 'production bridge unavailable')
        with (root / 'bridge-private.stderr').open('wb') as error:
            bridge_class = 'ApprovedReportCiBridge' if general_report else 'TwoCarCiBridge'
            api = BridgeAdapter(['java', '-cp', cp, 'io.github.reihlinstinct.reporter.municipal.' + bridge_class], child, error)
            if general_report:
                from approved_report import execute as execute_general_report
                def claim_for(original_hash):
                    return PrivateTrialClaim(original_hash, env['BATCH_PRIVATE_CONTENTS_TOKEN'], env['TRIAL_DATA_KEY'].encode())
                result = execute_general_report(manifest, claim_for, api, guard, env['GITHUB_RUN_ID'])
            else:
                claim = PrivateTrialClaim(pin['originalSha256'], env['BATCH_PRIVATE_CONTENTS_TOKEN'], env['TRIAL_DATA_KEY'].encode())
                result = execute(trial['report'], pin, claim, api, guard, env['GITHUB_RUN_ID'])
            (root / 'result.json.enc').write_bytes(encrypt_record(result, env['TRIAL_DATA_KEY'].encode()))
        print('ONE_APPROVED_CASE_COMPLETE_ENCRYPTED_RECEIPT_NO_REPLAY')
        return 0
    except BaseException:
        print('SUBMISSION_STOPPED_RECONCILE_NO_REPLAY')
        return 1
    finally:
        if api is not None:
            api.close()


if __name__ == '__main__':
    raise SystemExit(main())
