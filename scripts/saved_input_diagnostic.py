"""Read-only runner input probe on a pinned saved-source derivative. No filing entry point."""
import os
from pathlib import Path
import saved_main_route as saved
from live_batch_input import need
from diagnose_batch_input import diagnose
from approved_report_batch import validate_batch_package

BASE = '655fab67949b075d5505bcb760895cb42fbc8a13'
BRANCH = 'submission/input-diagnostic-20261127'
ALLOWED = {'.github/workflows/diagnose-batch-input.yml',
           'scripts/saved_input_diagnostic.py', 'scripts/test_saved_input_diagnostic.py',
           'scripts/test_diagnose_batch_input.py'}


def environment_eligible(env, read):
    """Operator pre-dispatch check using metadata authority, not runner token.

    Runner contents/checks permission cannot read administrative environment
    metadata. GitHub separately enforces this policy before runner allocation.
    """
    # Fail closed on unsupported/custom protection metadata. Read only, never
    # expand policy or use an administrator bypass to admit a diagnostic.
    base = '/environments/submission-no-review'
    config = read(base, env)
    need(config.get('deployment_branch_policy') ==
         {'protected_branches': False, 'custom_branch_policies': True},
         'diagnostic environment policy unsupported')
    rules = config.get('protection_rules')
    need(isinstance(rules, list) and len(rules) == 1 and
         rules[0].get('type') == 'branch_policy',
         'diagnostic environment extra protection requires review')
    policies = read(base + '/deployment-branch-policies?per_page=100', env)
    rows = policies.get('branch_policies', [])
    need(type(policies.get('total_count')) is int and
         policies['total_count'] == len(rows) and 0 < len(rows) <= 100,
         'diagnostic environment policy incomplete')
    # Only exact branch rules and the established single-segment submission/*
    # rule are understood. Unknown patterns never grant access by approximation.
    accepted = {BRANCH}
    if BRANCH.startswith('submission/') and '/' not in BRANCH[len('submission/'):]:
        accepted.add('submission/*')
    need(any(row.get('type') == 'branch' and row.get('name') in accepted
             for row in rows), 'diagnostic environment branch refused')


def guard(env, read=saved.worker.github_read):
    need(env.get('GITHUB_REF') == 'refs/heads/' + BRANCH, 'diagnostic branch refused')
    need(env.get('BATCH_CONFIRM') == 'FILE_APPROVED_REPORT_BATCH_ONCE', 'general diagnostic only')
    # Original saved route stays exact and all actor/new-attempt/expiry/input/fence
    # protections remain. No fallback or check exclusion is added.
    original = dict(env, GITHUB_REF='refs/heads/' + saved.BRANCH, GITHUB_SHA=BASE)
    saved.guard(original, read=read)
    sha = env.get('GITHUB_SHA', '')
    need(read('/git/ref/heads/' + BRANCH, env)['object']['sha'] == sha, 'diagnostic head moved')
    comparison = read('/compare/' + BASE + '...' + sha, env)
    need(comparison.get('status') == 'ahead' and comparison.get('behind_by') == 0 and
         comparison.get('merge_base_commit', {}).get('sha') == BASE, 'diagnostic ancestry refused')
    baseline, current = saved.tree(BASE, env, read), saved.tree(sha, env, read)
    changed = {p for p in baseline.keys() | current.keys() if baseline.get(p) != current.get(p)}
    need(changed == ALLOWED and all(current[p][0:2] == ('100644', 'blob') for p in ALLOWED),
         'diagnostic bytes refused')
    saved.checks(sha, env, read)


def main():
    # Existing phase logger reports only a bounded HTTP status or phase, never
    # exception text, paths, credentials or report contents. Always removes temp.
    return diagnose(dict(os.environ), source=guard, reader=validate_batch_package)


if __name__ == '__main__':
    raise SystemExit(main())
