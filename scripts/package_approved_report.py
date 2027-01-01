"""Approved report -> dispatch-ready encrypted package and pin set. Offline, data only.

Input is an approved spec JSON in the exact shape build_report_batch_package.py accepts,
together with the originals and outgoing JPEGs it names. The package is built by that
builder, which reads it back through the worker validator and the compiled production
preflight, then encrypted with the same openssl envelope the filing lane decrypts with
TRIAL_DATA_KEY. Both layouts are encrypted: the flat single-case package the filing lane
reads, and the multi-case batch layout the batch lane reads, each with its own envelope
digest in the pins. Output is the two encrypted packages plus dispatch-pins.json - the exact
pins a submission dispatch consumes.

This lane produces a package. It never contacts the municipality, never dispatches a
workflow, never writes a case, and never holds municipal or reporter credentials.
"""
import hashlib
import json
import os
from datetime import datetime, timedelta
from pathlib import Path
import re
import subprocess
import sys
import zipfile
import urllib.error
import urllib.request

import build_report_batch_package as builder
from live_batch_input import need

ENVELOPE = ('openssl', 'enc', '-aes-256-cbc', '-pbkdf2', '-md', 'sha256', '-iter', '200000', '-salt')
MAX_CASES = 1
MAX_HOURS = 6
# A source commit carries a few checks that are skipped on purpose on this path
# (Scorecard does not run on every push and the weekly scan is scheduled), and the
# scorecard workflow's own summary is skipped with it. Skipped and neutral stay
# green for those names only: a required build or test that was skipped is not
# evidence of a green source, so it refuses.
OPTIONAL_CHECK_NAMES = frozenset({'Scorecard analysis', 'scan-weekly'})
# 'Run summary' is not a unique job name: android.yml and the release workflows use
# it too, and one of those gates skipping must not pass as green. The scorecard
# suite's summary is only tolerated when Scorecard analysis itself was skipped on
# the same commit.
CONDITIONAL_CHECK_NAMES = frozenset({'Run summary'})
OPTIONAL_CONCLUSIONS = ('skipped', 'neutral')
CASE_PREFIX = 'cases/000/'
# This lane's own check run is necessarily in flight, or stale from an earlier
# attempt, at the commit it is asked to verify. It is evidence about the package,
# not about the source, so it is excluded exactly as the filing lane excludes its
# own two checks. Every other run on the commit must still be completed and green.
SELF_CHECK_NAMES = frozenset({'package'})
MAX_PAGES = 10


def seal_envelope(plain, sealed, environment, label):
    """Encrypt one plaintext package into its sealed envelope.

    ``label`` names the layout ('package' or 'batch package') so a refusal points at
    the envelope the reader has to look at, and the encryption failure names the
    output file itself. One wording for both layouts sent a reader whose batch
    envelope failed to the flat package, which was present.
    """
    try:
        subprocess.run(ENVELOPE + ('-in', str(plain), '-out', str(sealed),
                                   '-pass', 'env:TRIAL_DATA_KEY'),
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=120, env=environment)
    except (OSError, subprocess.SubprocessError):
        need(False, 'package encryption failed: %s' % sealed.name)
    need(sealed.is_file() and sealed.stat().st_size > 0, 'encrypted %s missing' % label)


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _api(path, token, urlopen=urllib.request.urlopen):
    request = urllib.request.Request('https://api.github.com' + path, headers={
        'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json',
        'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'package-approved-report'})
    try:
        with urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode('utf-8'))
    except urllib.error.HTTPError as error:
        need(False, 'source checks unreadable: HTTP %d' % error.code)
    except (OSError, ValueError):
        need(False, 'source checks unreadable')


def verify_source(sha, token, repo, fetch=None, dispatch_sha=None):
    """Refuse a source that is not an exact commit with green completed checks.

    Also refuse a source that is the head of the ref this dispatch runs on: the dispatch
    writes its own check row there, so the lane would read that row instead of source
    evidence. `dispatch_sha` must be absent or an exact commit, and must not equal `sha`;
    the refusal happens before any check-run fetch, private checkout or package read.
    """
    need(isinstance(sha, str) and re.fullmatch('[0-9a-f]{40}', sha), 'exact 40-hex source commit required')
    need(dispatch_sha is None or (isinstance(dispatch_sha, str) and re.fullmatch('[0-9a-f]{40}', dispatch_sha)),
         'dispatch head refused')
    need(dispatch_sha is None or dispatch_sha != sha, 'packaging source is the dispatch head')
    need(isinstance(repo, str) and re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo), 'repository refused')
    need(isinstance(token, str) and bool(token), 'checks token unavailable')
    fetch = fetch or _api
    # Read every page, or refuse. A head with more than one page of check runs
    # must not pass on the strength of page one alone, and a shifting total
    # means the inventory changed while it was being read.
    runs, total, page = [], None, 1
    while page <= MAX_PAGES:
        payload = fetch('/repos/%s/commits/%s/check-runs?per_page=100&page=%d' % (repo, sha, page), token)
        need(isinstance(payload, dict), 'source checks unreadable')
        batch, count = payload.get('check_runs'), payload.get('total_count')
        need(isinstance(batch, list) and isinstance(count, int) and count >= 0,
             'source check evidence incomplete')
        total = count if total is None else total
        need(count == total, 'source check evidence incomplete')
        runs.extend(batch)
        if len(runs) >= total:
            break
        need(bool(batch), 'source check evidence incomplete')
        page += 1
    need(total == len(runs), 'source check evidence incomplete')
    need(bool(runs), 'source has no check runs')
    for run in runs:
        need(isinstance(run, dict), 'source check run refused')
    runs = [run for run in runs if run.get('name') not in SELF_CHECK_NAMES]
    need(bool(runs), 'source has no check runs of its own')
    # 'Run summary' exists in several workflows. Only the scorecard suite's own
    # summary may be skipped, so the allowance is scoped to the check suite that
    # carries the skipped Scorecard analysis, never to the bare name.
    optional = set(OPTIONAL_CHECK_NAMES)
    scorecard_suites = {(run.get('check_suite') or {}).get('id') for run in runs
                        if run.get('name') == 'Scorecard analysis'
                        and run.get('conclusion') in OPTIONAL_CONCLUSIONS
                        and isinstance((run.get('check_suite') or {}).get('id'), int)}
    if scorecard_suites:
        optional |= CONDITIONAL_CHECK_NAMES
    green = 0
    for run in runs:
        name = run.get('name') if isinstance(run.get('name'), str) else 'unnamed'
        need(run.get('status') == 'completed', 'source check not completed: ' + name)
        conclusion = run.get('conclusion')
        if conclusion in OPTIONAL_CONCLUSIONS:
            if name in CONDITIONAL_CHECK_NAMES:
                suite = (run.get('check_suite') or {}).get('id')
                need(isinstance(suite, int) and suite in scorecard_suites,
                     'required source check was skipped: ' + name)
                continue
            need(name in optional, 'required source check was skipped: ' + name)
            continue
        need(conclusion == 'success',
             'source check not green: %s = %s' % (name, conclusion))
        if name not in optional:
            green += 1
    need(green > 0, 'source has no green required check')
    return len(runs)


def _single_case_package(batch_zip, target, pin):
    """Rewrite the batch package as the flat single-case layout the filing lane reads."""
    from approved_report import validate_package
    created = consumed = False
    try:
        with zipfile.ZipFile(batch_zip) as source:
            # The single-case assumption is stated here, not only in the caller: exactly
            # one case directory, and it is the one this lane lifts.
            root = CASE_PREFIX.split('/')[0] + '/'
            cases = {name.split('/')[1] for name in source.namelist()
                     if name.startswith(root) and name.count('/') >= 2}
            need(cases == {CASE_PREFIX.split('/')[1]}, 'package must hold exactly one case')
            names = [name for name in source.namelist() if name.startswith(CASE_PREFIX)]
            need(bool(names), 'package has no case')
            with zipfile.ZipFile(target, 'x', zipfile.ZIP_DEFLATED) as archive:
                created = True
                for name in sorted(names):
                    archive.writestr(name[len(CASE_PREFIX):], source.read(name))
            consumed = True
        validate_package(target, pin)
    except BaseException:
        # Leave nothing half-written behind: a local retry into the same directory must
        # reach the real refusal, not the empty-directory check. Only remove what this
        # call itself created or consumed.
        for path, owned in ((target, created), (batch_zip, consumed)):
            if not owned:
                continue
            try:
                path.unlink()
            except OSError:
                pass
        raise
    return target


def package(spec_path, out_dir, expires_hours=MAX_HOURS, key=None, now=None):
    """Build, validate, encrypt and pin one approved report. Returns the pin set."""
    spec_path, out_dir = Path(spec_path), Path(out_dir)
    need(spec_path.is_file(), 'approved spec missing')
    need(out_dir.is_dir() and not any(out_dir.iterdir()), 'output directory must exist and be empty')
    need(type(expires_hours) is int and 0 < expires_hours <= MAX_HOURS,
         'approval expiry must be within six hours')
    key = key if key is not None else os.environ.get('TRIAL_DATA_KEY')
    need(isinstance(key, str) and len(key) >= 16, 'encryption key unavailable')
    try:
        spec = json.loads(spec_path.read_text(encoding='utf-8'))
    except (ValueError, UnicodeError, OSError):
        need(False, 'approved spec refused')
    need(isinstance(spec, dict) and isinstance(spec.get('cases'), list), 'approved spec refused')
    need(len(spec['cases']) == MAX_CASES, 'this lane packages exactly one approved case')

    package_path = out_dir / 'approved-report-package.zip'
    batch_path = out_dir / 'approved-report-batch.zip'
    result = builder.build(spec, batch_path, spec_path.parent)
    # The builder emits the multi-case batch layout (manifest.json plus cases/NNN/). The
    # filing lane's single-report reader wants the flat layout, so the one case is lifted
    # to the root and the result is validated by that lane's own reader before encryption:
    # a package the filer cannot read is refused here, not ten minutes into a dispatch.
    _single_case_package(batch_path, package_path, result['pins'][0])
    # The batch layout is published beside the flat package, not deleted: the batch lane's
    # reader requires it, and each artifact carries its own digest in the pins.
    encrypted = out_dir / 'approved-report-package.zip.enc'
    batch_encrypted = out_dir / 'approved-report-batch.zip.enc'
    environment = dict(os.environ, TRIAL_DATA_KEY=key)
    # Each envelope names itself in its refusal: a single wording for both sent a
    # reader whose batch envelope failed to the flat package, which was present.
    for plain, sealed, label in ((package_path, encrypted, 'package'),
                                 (batch_path, batch_encrypted, 'batch package')):
        seal_envelope(plain, sealed, environment, label)

    pin = result['pins'][0]
    now = now or datetime.now().astimezone()
    pins = dict(schemaVersion=1,
                outerSha256=sha256_file(encrypted),
                jsonSha256=pin['trialSha256'],
                originalSha256=pin['originalSha256'],
                outgoingSha256=pin['outgoingSha256'],
                packageSha256=sha256_file(package_path),
                batchSha256=sha256_file(batch_path),
                batchOuterSha256=sha256_file(batch_encrypted),
                cases=result['cases'],
                expiresAt=(now + timedelta(hours=expires_hours)).isoformat(timespec='seconds'))
    need(re.fullmatch('[0-9a-f]{64}', pins['outerSha256']) is not None, 'outer digest refused')
    for field in ('jsonSha256', 'originalSha256', 'outgoingSha256', 'packageSha256',
                  'batchSha256', 'batchOuterSha256'):
        need(re.fullmatch('[0-9a-f]{64}', pins[field]) is not None, field + ' refused')
    (out_dir / 'dispatch-pins.json').write_text(
        json.dumps(pins, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    return dict(encrypted=str(encrypted), package=str(package_path), batch=str(batch_path),
                batch_encrypted=str(batch_encrypted), pins=pins)


def main(argv):
    need(len(argv) in (2, 3), 'usage: package_approved_report.py SPEC.json OUT_DIR [EXPIRES_HOURS]')
    hours = MAX_HOURS
    if len(argv) == 3:
        # A non-numeric value must refuse in the lane's own shape, not with a traceback.
        need(re.fullmatch(r'[0-9]{1,3}', argv[2]) is not None, 'approval expiry refused')
        hours = int(argv[2])
    result = package(argv[0], argv[1], hours)
    print(json.dumps(dict(encrypted=result['encrypted'], batch=result['batch'],
                          batch_encrypted=result['batch_encrypted'], pins=result['pins']), sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
