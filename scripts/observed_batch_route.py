"""Finite observed-worker successor. Saved655 admission stays unchanged."""
import os
import saved_main_route as saved
from live_batch_input import need

BASE = '655fab67949b075d5505bcb760895cb42fbc8a13'
BRANCH = 'submission/observed-batch-20261127'
ALLOWED = {'scripts/approved_batch_worker.py', 'scripts/observed_batch_route.py', '.github/workflows/approved-case-batch.yml', 'scripts/test_worker_input_phases.py', 'scripts/test_observed_batch_route.py'}

EXPECTED_BLOBS = {'.github/workflows/approved-case-batch.yml': 'fc05bed106260eef4d23ac42ec6a0c2f8089b8e6', 'scripts/approved_batch_worker.py': '74887dafb2677e32476bacef3627d4609e7085ca', 'scripts/test_worker_input_phases.py': 'df5f6e0e04dcba9d4b9bdd0bb2cd547097c17485'}

def environment_eligible(env, read):
    """Operator pre-dispatch check using metadata authority, not runner token.

    Runner contents/checks permission cannot read administrative environment
    metadata. GitHub separately enforces this policy before runner allocation.
    """
    # Fail closed on unsupported/custom protection metadata. Read only, never
    # expand policy or use an administrator bypass to admit this route.
    base = '/environments/submission-no-review'
    config = read(base, env)
    need(config.get('deployment_branch_policy') ==
         {'protected_branches': False, 'custom_branch_policies': True},
         'observed environment policy unsupported')
    rules = config.get('protection_rules')
    need(isinstance(rules, list) and len(rules) == 1 and
         rules[0].get('type') == 'branch_policy',
         'observed environment extra protection requires review')
    policies = read(base + '/deployment-branch-policies?per_page=100', env)
    rows = policies.get('branch_policies', [])
    need(type(policies.get('total_count')) is int and
         policies['total_count'] == len(rows) and 0 < len(rows) <= 100,
         'observed environment policy incomplete')
    # Only exact branch rules and the established single-segment submission/*
    # rule are understood. Unknown patterns never grant access by approximation.
    accepted = {BRANCH}
    if BRANCH.startswith('submission/') and '/' not in BRANCH[len('submission/'):]:
        accepted.add('submission/*')
    need(any(row.get('type') == 'branch' and row.get('name') in accepted
             for row in rows), 'observed environment branch refused')


def once(env, read):
    need(env.get('GITHUB_REF') == 'refs/heads/' + BRANCH, 'observed branch refused')
    need(env.get('BATCH_CONFIRM') == 'FILE_APPROVED_REPORT_BATCH_ONCE', 'general observed route only')
    # Original saved route stays exact and all actor/new-attempt/expiry/input/fence
    # protections remain. No fallback or check exclusion is added.
    original = dict(env, GITHUB_REF='refs/heads/' + saved.BRANCH, GITHUB_SHA=BASE)
    saved.guard(original, read=read)
    sha = env.get('GITHUB_SHA', '')
    need(read('/git/ref/heads/' + BRANCH, env)['object']['sha'] == sha, 'observed head moved')
    comparison = read('/compare/' + BASE + '...' + sha, env)
    need(comparison.get('status') == 'ahead' and comparison.get('behind_by') == 0 and
         comparison.get('merge_base_commit', {}).get('sha') == BASE, 'observed ancestry refused')
    baseline, current = saved.tree(BASE, env, read), saved.tree(sha, env, read)
    changed = {p for p in baseline.keys() | current.keys() if baseline.get(p) != current.get(p)}
    need(changed == ALLOWED and all(current[p][0:2] == ('100644', 'blob') for p in ALLOWED),
         'observed bytes refused')
    need(all(current[p][2] == blob for p, blob in EXPECTED_BLOBS.items()),
         'observed worker delta changed')
    saved.checks(sha, env, read)


def guard(env, read=saved.worker.github_read, wait=0, sleep=None):
    import time
    return saved.diagnostics.guard_with_wait(lambda: once(env, read), wait, sleep or time.sleep)


def main():
    saved.worker.source_guard = guard
    return saved.worker.main()


if __name__ == '__main__':
    raise SystemExit(main())
