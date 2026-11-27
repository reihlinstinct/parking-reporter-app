"""Default-off, exact-qualified source carrier for one multi-original issue.

This module never changes the global main admission or native review gate.
The qualified SHA variable is populated only after operational qualification.
"""
import os
import re
import time
from live_batch_input import need
import source_diagnostics as diagnostics
import approved_batch_worker as worker
from submission_branch import github_read, REQUIRED_CHECKS

BRANCH = 'refs/heads/submission/issue-v3-carrier-20261127'
BASE = '2e1fef28273b458cddbcc963dfc7ebee58911ad0'
OWN_CHECKS = {'issue-carrier-source', 'submit-issue-carrier'}


def pin_inputs(env, now=None):
    worker.pin_inputs(env, now, expected_ref=BRANCH)
    need(env.get('BATCH_CONFIRM') == 'FILE_APPROVED_ISSUE_BATCH_ONCE',
         'carrier permits explicit issue mode only')
    sha = env.get('GITHUB_SHA', '')
    need(re.fullmatch('[0-9a-f]{40}', env.get('ISSUE_CARRIER_SOURCE_SHA', '')) and
         env['ISSUE_CARRIER_SOURCE_SHA'] == sha,
         'exact carrier source pin required')
    need(env.get('APPROVED_BATCH_ROUTE_ENABLED') == 'APPROVED_BATCH_V1',
         'batch route not activated')


def _source_guard_once(env, read):
    pin_inputs(env)
    sha = env['GITHUB_SHA']
    # The event-SHA workflow maps this mutable repository variable. No
    # dispatch input can choose its value. Branch/SHA are rechecked at every
    # guard; unset is the default refusal. Qualification custody is operational.
    need(env.get('ISSUE_CARRIER_QUALIFIED_SHA') == sha,
         'carrier source has not been qualified')
    branch = read('/git/ref/heads/' + BRANCH.removeprefix('refs/heads/'), env)
    need(branch.get('object', {}).get('sha') == sha, 'carrier branch moved')
    main = read('/git/ref/heads/main', env)['object']['sha']
    for ancestor in (BASE, main):
        comparison = read('/compare/' + ancestor + '...' + sha, env)
        need(comparison.get('behind_by') == 0 and
             comparison.get('status') in {'ahead', 'identical'} and
             comparison.get('merge_base_commit', {}).get('sha') == ancestor,
             'carrier must contain reviewed base and current main')
    checks = read('/commits/' + sha + '/check-runs?per_page=100', env)
    rows = checks.get('check_runs', [])
    need(checks.get('total_count') == len(rows) and 0 < len(rows) <= 100,
         'carrier technical evidence incomplete')
    # The native review bootstrap is a main-merge check, not this isolated
    # operational qualification. Do not change it or manufacture its status.
    rows = [r for r in rows if r.get('name') not in OWN_CHECKS | {'Independent review gate'}]
    need(REQUIRED_CHECKS <= {r.get('name') for r in rows},
         'carrier technical checks missing')
    diagnostics.check_green(rows, 'carrier technical CI not green')


def source_guard(env, read=github_read, wait=0, sleep=None):
    return diagnostics.guard_with_wait(lambda: _source_guard_once(env, read),
                                       wait, sleep or time.sleep)


def issue_package_check(manifests, approvals):
    need(len(manifests) == len(approvals) == 1, 'carrier permits exactly one issue')
    manifest = manifests[0]
    need(2 <= len(manifest['originals']) <= 6 and
         len(manifest['originals']) == len(manifest['report']['photos']),
         'carrier requires complete ordered multi-original photo pairs')
    need(approvals[0]['kind'] == 'nonvehicle', 'carrier issue kind refused')


def main():
    return worker.main(source_check=source_guard, issue_package_check=issue_package_check)


if __name__ == '__main__':
    raise SystemExit(main())
