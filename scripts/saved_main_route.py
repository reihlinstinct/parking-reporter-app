"""Pinned main-derived saved submission lane. Municipal worker stays unchanged."""
from datetime import datetime, timezone
import sys
import approved_batch_worker as worker
import source_diagnostics as diagnostics
from live_batch_input import need

BASE = '655fab67949b075d5505bcb760895cb42fbc8a13'
BRANCH = 'submission/stable-main-20261130'
ALLOWED = {'.github/workflows/approved-case-batch.yml',
           '.github/workflows/repository-checks.yml',
           'scripts/saved_main_route.py', 'scripts/test_saved_main_route.py',
           'docs/SAVED_MAIN_ROUTE.md',
           # Multi-original-aware issue history scanner port (PR 955), nothing else.
           'docs/CI_ISSUE_FILING.md', 'scripts/bound_issue_input.py', 'scripts/ci_issue_batch.py',
           'scripts/issue_archive_alias.py', 'scripts/issue_batch_package.py',
           'scripts/issue_history_snapshot.py', 'scripts/multi_original_issue.py',
           'scripts/test_bound_issue_input.py', 'scripts/test_ci_issue_worker_entrypoint.py',
           'scripts/test_issue_archive_alias.py', 'scripts/test_issue_history_snapshot.py',
           'scripts/test_multi_original_issue.py',
           # Carried by merged PRs 977/978 on this branch.
           'scripts/submission_branch.py', 'scripts/test_ci_issue_batch.py',
           'scripts/test_github_read_retry.py'}


def pins(env, now=None):
    need(env.get('GITHUB_REF') == 'refs/heads/' + BRANCH, 'saved branch refused')
    # Reuse every original actor, attempt, expiry, input and fence check. Only
    # the exact fixed branch replaces the original main-ref requirement.
    original = dict(env, GITHUB_REF='refs/heads/main')
    worker.pin_inputs(original, now)


def tree(sha, env, read):
    data = read('/git/trees/' + sha + '?recursive=1', env)
    rows = data.get('tree')
    need(data.get('truncated') is False and isinstance(rows, list) and
         0 < len(rows) <= 10000, 'saved tree incomplete')
    result = {}
    for row in rows:
        path = row.get('path')
        need(isinstance(path, str) and path not in result, 'saved tree path refused')
        result[path] = (row.get('mode'), row.get('type'), row.get('sha'))
    return {p: v for p, v in result.items() if v[1] != 'tree'}


def checks(sha, env, read):
    data = read('/commits/' + sha + '/check-runs?per_page=100', env)
    rows = data.get('check_runs', [])
    need(type(data.get('total_count')) is int and data['total_count'] == len(rows)
         and 0 < len(rows) <= 100, 'saved checks incomplete')
    rows = [r for r in rows if r.get('name') not in {'batch-source', 'submit-batch'}]
    need(worker.REQUIRED_CHECKS <= {r.get('name') for r in rows}, 'saved technical checks missing')
    diagnostics.check_green(rows, 'saved source technical CI not green')


def once(env, read):
    pins(env)
    sha = env['GITHUB_SHA']
    need(read('/git/ref/heads/' + BRANCH, env)['object']['sha'] == sha,
         'saved branch moved')
    comparison = read('/compare/' + BASE + '...' + sha, env)
    need(comparison.get('status') == 'ahead' and comparison.get('behind_by') == 0
         and comparison.get('merge_base_commit', {}).get('sha') == BASE,
         'saved branch ancestry refused')
    baseline, current = tree(BASE, env, read), tree(sha, env, read)
    changed = {p for p in baseline.keys() | current.keys() if baseline.get(p) != current.get(p)}
    need(changed == ALLOWED and all(current[p][0:2] == ('100644', 'blob') for p in ALLOWED),
         'saved production bytes changed')
    checks(BASE, env, read)
    checks(sha, env, read)


def guard(env, read=worker.github_read, wait=0, sleep=None):
    import time
    return diagnostics.guard_with_wait(lambda: once(env, read), wait, sleep or time.sleep)


def main():
    # Adapt admission only. Input validation, VPN, reservations, effects,
    # attachment, encrypted receipts and no-replay logic are the original code.
    worker.source_guard = guard
    return worker.main()


if __name__ == '__main__':
    raise SystemExit(main())
