"""Admission for a future reviewed login-only diagnostic. No network or secrets."""
from datetime import datetime, timedelta, timezone
import os
import re


def validate(env, now):
    required = {
        'GITHUB_REPOSITORY': 'reihlinstinct/parking-reporter-app',
        'GITHUB_REPOSITORY_ID': '1411863751',
        'GITHUB_REF': 'refs/heads/main',
        'GITHUB_ACTOR_ID': '337939899',
        'GITHUB_TRIGGERING_ACTOR': 'reihlinstinct',
        'GITHUB_RUN_ATTEMPT': '1',
        'GITHUB_EVENT_NAME': 'workflow_dispatch',
        'CONFIRM_INPUT': 'READ_ONLY_LOGIN',
    }
    if any(env.get(k) != v for k, v in required.items()):
        raise ValueError('admission refused')
    source = env.get('PROBE_SOURCE_SHA', '')
    if not re.fullmatch(r'[0-9a-f]{40}', source) or source != env.get('GITHUB_SHA'):
        raise ValueError('source refused')
    expiry = env.get('PROBE_EXPIRES_AT', '')
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z', expiry):
        raise ValueError('expiry refused')
    end = datetime.strptime(expiry, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
    if not now < end <= now + timedelta(minutes=30):
        raise ValueError('expiry refused')


if __name__ == '__main__':
    try:
        validate(os.environ, datetime.now(timezone.utc))
    except Exception:
        raise SystemExit('LOGIN_DIAGNOSTIC_ADMISSION_REFUSED') from None
    print('LOGIN_DIAGNOSTIC_ADMISSION_OK_NO_CASE_WRITES')
