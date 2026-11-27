"""Read-only runner input probe on a pinned saved-source derivative. No filing entry point."""
import os
from pathlib import Path
import saved_main_route as saved
from live_batch_input import need
from diagnose_batch_input import diagnose
from approved_report_batch import validate_batch_package

BASE = '655fab67949b075d5505bcb760895cb42fbc8a13'
BRANCH = 'diagnostic/saved-input-20261127'
ALLOWED = {'.github/workflows/diagnose-batch-input.yml',
           'scripts/saved_input_diagnostic.py', 'scripts/test_saved_input_diagnostic.py',
           'scripts/test_diagnose_batch_input.py'}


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
