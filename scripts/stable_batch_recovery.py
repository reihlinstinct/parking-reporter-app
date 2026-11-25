"""Explicit reviewed Stable-derived deployment adapter. No municipal logic changes.

The diagnostics-only worker and fetch deltas are pinned by blob identity.
Every other production dependency remains byte-identical to Stable.
"""
from datetime import datetime, timezone
from pathlib import Path
import os
import re
import sys
import time
import approved_batch_worker as worker
from live_batch_input import need
import source_diagnostics as diagnostics

STABLE_SOURCE = '2b4814a6f640266dc84e0032744ab778e52aebcc'
STABLE_TAG_OBJECT = '3f06abc47e6d4e90090911a3ce2fe6a2c3e50118'
RECOVERY_BRANCH = 'submission/stable-approved-parking'
ALLOWED = {'.github/workflows/approved-case-batch.yml',
           'scripts/stable_batch_recovery.py', 'scripts/test_stable_batch_recovery.py',
           'docs/STABLE_BATCH_RECOVERY.md'}

DIAGNOSTIC_BLOBS = {'scripts/approved_batch_worker.py': 'e9ff8bd5b99f7a4b2986471b5717819e87f8a836', 'scripts/fetch_live_batch.py': 'deb59e3272743384a5b995a2227d4fdaa24cd10e', 'scripts/test_approved_batch_worker.py': 'f80c1eef008efa78e8236eeb671ef576e942806d'}


def pins(env, now=None):
    now = now or datetime.now(timezone.utc)
    need(env.get('GITHUB_REPOSITORY') == worker.REPOSITORY and
         env.get('GITHUB_REPOSITORY_ID') == worker.REPOSITORY_ID, 'recovery repository refused')
    need(env.get('GITHUB_ACTOR_ID') == worker.OWNER_ID and
         env.get('GITHUB_TRIGGERING_ACTOR') == 'reihlinstinct', 'recovery actor refused')
    need(env.get('GITHUB_EVENT_NAME') == 'workflow_dispatch' and
         env.get('GITHUB_RUN_ATTEMPT') == '1' and
         env.get('GITHUB_REF') == 'refs/heads/' + RECOVERY_BRANCH,
         'new recovery branch dispatch required')
    need(env.get('BATCH_SOURCE_POLICY') == 'stable-recovery-v1' and
         env.get('BATCH_CONFIRM') == 'FILE_APPROVED_REPORT_BATCH_ONCE' and
         env.get('TRIAL_OTHER_WRITERS_FENCED') == 'CONFIRMED', 'recovery policy refused')
    for key, length in [('GITHUB_SHA',40), ('BATCH_PRIVATE_REF',40),
                        ('BATCH_APPROVED_OUTER_SHA256',64)]:
        need(re.fullmatch('[0-9a-f]{'+str(length)+'}', env.get(key,'')), 'recovery pin refused')
    need(re.fullmatch(r'batches/[A-Za-z0-9][A-Za-z0-9_-]{0,79}/input\.zip\.enc',
                     env.get('BATCH_PRIVATE_PATH','')), 'recovery path refused')
    expiry = datetime.fromisoformat(env.get('SUBMISSION_EXPIRES_AT',''))
    need(expiry.utcoffset() is not None and 0 < (expiry-now).total_seconds() <= 21600,
         'recovery expiry refused')


def tree(sha, env, read):
    data = read('/git/trees/'+sha+'?recursive=1', env)
    rows = data.get('tree')
    need(data.get('truncated') is False and isinstance(rows,list) and 0<len(rows)<=10000,
         'recovery source tree incomplete')
    result = {}
    for row in rows:
        path = row.get('path')
        need(isinstance(path,str) and path not in result, 'recovery source path refused')
        result[path] = (row.get('mode'), row.get('type'), row.get('sha'))
    return {p:v for p,v in result.items() if v[1] != 'tree'}


def once(env, read):
    pins(env)
    tag = read('/git/tags/'+STABLE_TAG_OBJECT,env)
    need(tag.get('sha') == STABLE_TAG_OBJECT and tag.get('tag') == 'Stable' and
         tag.get('object',{}).get('type') == 'commit' and
         tag['object'].get('sha') == STABLE_SOURCE, 'recovery Stable identity refused')
    need(read('/git/ref/heads/'+RECOVERY_BRANCH,env)['object']['sha'] == env['GITHUB_SHA'],
         'recovery head moved')
    baseline, current = tree(STABLE_SOURCE,env,read), tree(env['GITHUB_SHA'],env,read)
    changed = {p for p in baseline.keys()|current.keys() if baseline.get(p)!=current.get(p)}
    need(changed and changed <= ALLOWED | DIAGNOSTIC_BLOBS.keys() and
         ALLOWED | DIAGNOSTIC_BLOBS.keys() <= current.keys(),
         'recovery production bytes changed')
    for path, blob in DIAGNOSTIC_BLOBS.items():
        need(current.get(path) == ('100644', 'blob', blob), 'diagnostic blob pin refused')
    # This changed production source has no inherited review exemption.
    status = read('/commits/'+env['GITHUB_SHA']+'/status?per_page=100',env)
    statuses = status.get('statuses',[])
    need(status.get('total_count') == len(statuses) and len(statuses) <= 100,
         'recovery review inventory incomplete')
    gates = [row for row in statuses if row.get('context') == 'Independent review gate']
    need(len(gates) == 1 and gates[0].get('state') == 'success',
         'exact diagnostic recovery review required')
    checks = read('/commits/'+env['GITHUB_SHA']+'/check-runs?per_page=100',env)
    rows = checks.get('check_runs',[])
    need(checks.get('total_count')==len(rows) and 0<len(rows)<=100,
         'recovery checks incomplete')
    # Only this workflow's own admission/execution rows are excluded, exactly as
    # in the original worker. No historical failures or arbitrary names waived.
    rows = [r for r in rows if r.get('name') not in {'batch-source','submit-batch'}]
    need(worker.REQUIRED_CHECKS <= {r.get('name') for r in rows}, 'recovery technical checks missing')
    diagnostics.check_green(rows,'recovery technical CI not green')


def guard(env, read=worker.github_read, wait=0, sleep=None):
    return diagnostics.guard_with_wait(lambda: once(env,read),wait,sleep or time.sleep)


def main():
    # Explicit admission adapter only. All original history, reservations, VPN,
    # per-effect admission, identity handling and receipts run unchanged.
    worker.source_guard = guard
    return worker.main()


if __name__ == '__main__':
    raise SystemExit(main())
