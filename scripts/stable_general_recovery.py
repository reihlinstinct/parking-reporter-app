"""Fail-closed admission for a Stable-derived general-report child.

New source policy. Requires exact-head independent review and native CI.
No activation, dispatch, municipal call or private claim occurs in this module.
"""
from datetime import datetime, timezone
import re
import time
import approved_batch_worker as worker
import source_diagnostics as diagnostics
from live_batch_input import need
from stable_general_pins import BASELINE, BRANCH, BLOBS, META


def pins(env, now=None):
    now = now or datetime.now(timezone.utc)
    need(env.get('GITHUB_REPOSITORY') == worker.REPOSITORY and
         env.get('GITHUB_REPOSITORY_ID') == worker.REPOSITORY_ID, 'general repository refused')
    need(env.get('GITHUB_ACTOR_ID') == worker.OWNER_ID and
         env.get('GITHUB_TRIGGERING_ACTOR') == 'reihlinstinct', 'general actor refused')
    need(env.get('GITHUB_EVENT_NAME') == 'workflow_dispatch' and
         env.get('GITHUB_RUN_ATTEMPT') == '1' and
         env.get('GITHUB_REF') == 'refs/heads/' + BRANCH, 'new exact general child required')
    need(env.get('BATCH_SOURCE_POLICY') == 'stable-general-v1' and
         env.get('BATCH_CONFIRM') == 'FILE_APPROVED_REPORT_BATCH_ONCE' and
         env.get('TRIAL_OTHER_WRITERS_FENCED') == 'CONFIRMED', 'general policy refused')
    for key, length in [('GITHUB_SHA', 40), ('BATCH_PRIVATE_REF', 40),
                        ('BATCH_APPROVED_OUTER_SHA256', 64)]:
        need(re.fullmatch('[0-9a-f]{' + str(length) + '}', env.get(key, '')), 'general pin refused')
    need(re.fullmatch(r'batches/[A-Za-z0-9][A-Za-z0-9_-]{0,79}/input\.zip\.enc',
                     env.get('BATCH_PRIVATE_PATH', '')), 'general path refused')
    expiry = datetime.fromisoformat(env.get('SUBMISSION_EXPIRES_AT', ''))
    need(expiry.utcoffset() is not None and 0 < (expiry-now).total_seconds() <= 21600,
         'general expiry refused')


def tree(sha, env, read):
    data = read('/git/trees/' + sha + '?recursive=1', env)
    rows = data.get('tree')
    need(data.get('truncated') is False and isinstance(rows, list) and 0 < len(rows) <= 10000,
         'general source tree incomplete')
    result = {}
    for row in rows:
        path = row.get('path')
        need(isinstance(path, str) and path not in result, 'general source path refused')
        result[path] = (row.get('mode'), row.get('type'), row.get('sha'))
    return {p: v for p, v in result.items() if v[1] != 'tree'}


def once(env, read):
    pins(env)
    head = env['GITHUB_SHA']
    need(read('/git/ref/heads/' + BRANCH, env)['object']['sha'] == head, 'general head moved')
    comparison = read('/compare/' + BASELINE + '...' + head, env)
    need(comparison.get('behind_by') == 0 and comparison.get('status') == 'ahead' and
         comparison.get('merge_base_commit', {}).get('sha') == BASELINE,
         'general saved green ancestry refused')
    baseline, current = tree(BASELINE, env, read), tree(head, env, read)
    changed = {p for p in baseline.keys() | current.keys() if baseline.get(p) != current.get(p)}
    need(changed and changed <= BLOBS.keys() | META and
         BLOBS.keys() | META <= current.keys(), 'general production bytes changed')
    for path, blob in BLOBS.items():
        need(current.get(path) == ('100644', 'blob', blob), 'general blob pin refused')
    # The adapter and its own pin inventory cannot hash themselves. Exact-head
    # trusted independent status covers them, tests and workflow as a whole.
    status = read('/commits/' + head + '/status?per_page=100', env)
    statuses = status.get('statuses', [])
    need(status.get('total_count') == len(statuses) and 0 < len(statuses) <= 100,
         'general independent evidence incomplete')
    gates = [r for r in statuses if r.get('context') == 'Independent review gate']
    need(len(gates) == 1 and gates[0].get('state') == 'success',
         'general exact head independent review required')
    checks = read('/commits/' + head + '/check-runs?per_page=100', env)
    rows = checks.get('check_runs', [])
    need(checks.get('total_count') == len(rows) and 0 < len(rows) <= 100,
         'general technical checks incomplete')
    rows = [r for r in rows if r.get('name') not in {'batch-source', 'submit-batch'}]
    need(worker.REQUIRED_CHECKS | {'gitleaks'} <=
         {r.get('name') for r in rows}, 'general technical checks missing')
    scanners = [r for r in rows if r.get('name') == 'gitleaks']
    need(scanners and all(r.get('status') == 'completed' and r.get('conclusion') == 'success'
                          for r in scanners), 'general scanner did not succeed')
    diagnostics.check_green(rows, 'general technical CI not green')


def guard(env, read=worker.github_read, wait=0, sleep=None):
    return diagnostics.guard_with_wait(lambda: once(env, read), wait, sleep or time.sleep)


def main():
    worker.source_guard = guard
    return worker.main()


if __name__ == '__main__':
    raise SystemExit(main())
