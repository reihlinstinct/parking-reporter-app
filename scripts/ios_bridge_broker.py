"""iOS bridge broker: validate an iOS-produced approved package, offline.

The Android approved-report lane can act as the broker for an iOS filing: iOS
exports a package, the broker validates it against the same pinned contract the
Android lane already enforces (`approved_report.validate_package`), and only a
separately enabled dispatch files it.

This module implements the first half only: the dispatch gates and the offline
package validation. The package arrives as an artifact of a run in this
repository, and the artifact must contain `ios-package.zip` at its root: the
download step extracts the artifact into a directory and BROKER_PACKAGE_PATH
names that file, so an artifact that is the zip itself would land as a
directory member rather than the expected path. It makes no municipal request, reads no credential and
writes no claim. The filing half is deliberately absent until the staged proof
order reaches it (offline package validation, broker dry run, one real filing
with the owner's explicit go).
"""
import hashlib
import os
import re
from datetime import datetime, timezone
from pathlib import Path

import approved_report as a

REPOSITORY = 'reihlinstinct/parking-reporter-app'
REPOSITORY_ID = '1411863751'
OWNER_ID = '337939899'

VALIDATE_CONFIRM = 'VALIDATE_IOS_BRIDGE_PACKAGE'
FILE_CONFIRM = 'FILE_IOS_BRIDGE_PACKAGE_ONCE'
FILING_REF = re.compile(r'refs/heads/(main|submission/stable-main-[0-9]{8})\Z')
PIN_ENV = {'trialSha256': 'BROKER_TRIAL_SHA256',
           'originalSha256': 'BROKER_ORIGINAL_SHA256',
           'outgoingSha256': 'BROKER_OUTGOING_SHA256'}

ERROR_CODES = frozenset({
    'GATES', 'EXPIRY', 'PACKAGE_MISSING', 'PACKAGE_SIZE', 'PACKAGE_DIGEST',
    'PACKAGE_INVALID', 'PIN_INVALID', 'FILE_NOT_ENABLED', 'LOCAL_IO', 'INTERNAL',
})


class BrokerRefusal(ValueError):
    def __init__(self, code, message):
        self.code = code if code in ERROR_CODES else 'INTERNAL'
        super().__init__(message)


def refuse(code, message):
    raise BrokerRefusal(code, message)


def pin_inputs(env, now=None):
    """Owner dispatch gates for the broker. No municipal effect, no credential.

    Every value is checked before the package is opened, so a refused dispatch
    never reads private bytes.
    """
    now = now or datetime.now(timezone.utc)
    if not (env.get('GITHUB_REPOSITORY') == REPOSITORY and env.get('GITHUB_REPOSITORY_ID') == REPOSITORY_ID):
        refuse('GATES', 'broker repository refused')
    if not (env.get('GITHUB_EVENT_NAME') == 'workflow_dispatch' and env.get('GITHUB_RUN_ATTEMPT') == '1'):
        refuse('GATES', 'new owner broker dispatch required')
    if not FILING_REF.fullmatch(env.get('GITHUB_REF', '')):
        refuse('GATES', 'broker dispatch on an approved filing ref required')
    if not (env.get('GITHUB_ACTOR_ID') == OWNER_ID and env.get('GITHUB_TRIGGERING_ACTOR') == 'reihlinstinct'):
        refuse('GATES', 'broker actor refused')
    # Enforced here as well as in the job condition: the script is the last
    # thing between a dispatch and the package, so it does not rely on the
    # workflow for the feature flag.
    if env.get('BROKER_FEATURE_FLAG') != 'VALIDATE_ONLY':
        refuse('GATES', 'broker feature flag refused')
    confirm = env.get('BROKER_CONFIRM')
    if confirm not in {VALIDATE_CONFIRM, FILE_CONFIRM}:
        refuse('GATES', 'broker approval refused')
    if confirm == FILE_CONFIRM:
        # Filing is a separate, later stage. Refuse here rather than half-implement it.
        refuse('FILE_NOT_ENABLED', 'broker filing is not enabled in this build')
    if not re.fullmatch('[0-9a-f]{64}', env.get('BROKER_PACKAGE_SHA256', '')):
        refuse('PIN_INVALID', 'package digest pin refused')
    try:
        pins = {key: env[name] for key, name in PIN_ENV.items()}
    except KeyError:
        refuse('PIN_INVALID', 'package pins missing')
    if any(not re.fullmatch('[0-9a-f]{64}', value or '') for value in pins.values()):
        refuse('PIN_INVALID', 'package pins refused')
    try:
        expiry = datetime.fromisoformat(env.get('SUBMISSION_EXPIRES_AT', ''))
    except ValueError:
        refuse('EXPIRY', 'approval expiry refused')
    if expiry.utcoffset() is None or not 0 < (expiry - now).total_seconds() <= 21600:
        refuse('EXPIRY', 'approval expired or too long')
    return dict(confirm=confirm, pins=pins, package_sha256=env['BROKER_PACKAGE_SHA256'], expiry=expiry)


def digest(path):
    hasher = hashlib.sha256()
    with open(path, 'rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            hasher.update(chunk)
    return hasher.hexdigest()


def validate_package(path, pins, expected_sha256):
    """Validate one package against its pins. Returns a fixed summary, never the data."""
    path = Path(path)
    if not path.is_file():
        refuse('PACKAGE_MISSING', 'package missing')
    if not 0 < path.stat().st_size <= a.MAX_PACKAGE:
        refuse('PACKAGE_SIZE', 'package size refused')
    if digest(path) != expected_sha256:
        refuse('PACKAGE_DIGEST', 'package digest mismatch')
    # The digest above is computed by path and the contract re-opens the same
    # path by name. Inside the per-job runner temp directory only this job
    # writes there; a path outside it would need a descriptor-based read.
    try:
        manifest, outgoing = a.validate_package(path, pins)
    except Exception:
        # Never echo the underlying text: it can name private paths or bytes.
        refuse('PACKAGE_INVALID', 'package refused by the approved contract')
    report = manifest['report']
    return dict(cases=1, photos=len(outgoing), subject=report['subjectCode'],
                originals=len(manifest['originals']))


def main(env=None, emit=print):
    env = os.environ if env is None else env
    try:
        gates = pin_inputs(env)
        summary = validate_package(env['BROKER_PACKAGE_PATH'], gates['pins'], gates['package_sha256'])
    except BrokerRefusal as error:
        emit('BROKER_REFUSED_' + error.code + '_NO_MUNICIPAL_REQUEST')
        return 1
    except Exception:
        emit('BROKER_REFUSED_INTERNAL_NO_MUNICIPAL_REQUEST')
        return 1
    emit('BROKER_VALIDATE_ONLY_OK_CASES_{cases}_PHOTOS_{photos}_ORIGINALS_{originals}'
         '_SUBJECT_{subject}_NO_MUNICIPAL_REQUEST'.format(**summary))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
