"""Require an independently reviewed source, unchanged on the protected reader paths."""
import os
import re
from case_readonly import assert_read_day
from submission_branch import github_read

# Everything the reader executes: its own module, this guard, the GitHub reader it
# imports, the transport it brings up, and the workflow that wires them together.
# A reviewed commit may be an ancestor of the executing commit, but none of these
# paths may change between the two.
PROTECTED = (
    '.github/workflows/case-readonly.yml',
    'scripts/case_readonly.py',
    'scripts/case_readonly_source_guard.py',
    'scripts/submission_branch.py',
    'scripts/live_batch_input.py',
    'trial/l2tp.py',
)
# The compare endpoint lists at most 300 changed files across 250 commits.
MAX_COMMITS = 250
MAX_FILES = 300


def _reviewed(sha, env, read):
    result = read('/commits/' + sha + '/status?per_page=100', env)
    statuses = result.get('statuses', [])
    if result.get('total_count') != len(statuses) or len(statuses) > 100:
        raise ValueError('review inventory refused')
    gates = [s for s in statuses if s.get('context') == 'Independent review gate']
    if len(gates) != 1 or gates[0].get('state') != 'success':
        raise ValueError('exact source independent review required')


def _unchanged_protected_paths(sha, head, env, read):
    if sha == head:
        return
    result = read('/compare/' + sha + '...' + head, env)
    if result.get('status') not in ('ahead', 'identical'):
        raise ValueError('reviewed source is not an ancestor of the executing commit')
    if result.get('total_commits', 0) > MAX_COMMITS or result.get('ahead_by', 0) > MAX_COMMITS:
        raise ValueError('compare inventory refused')
    files = result.get('files')
    if not isinstance(files, list) or len(files) > MAX_FILES:
        raise ValueError('compare file inventory refused')
    if result.get('total_commits') and not files:
        raise ValueError('compare file inventory refused')
    for entry in files:
        if entry.get('filename') in PROTECTED:
            raise ValueError('protected source changed after review')


def verify(env, read=github_read, now=None):
    assert_read_day(now, env)
    sha = env.get('READ_SOURCE_SHA', '')
    head = env.get('GITHUB_SHA', '')
    if not re.fullmatch('[0-9a-f]{40}', sha) or not re.fullmatch('[0-9a-f]{40}', head):
        raise ValueError('source SHA refused')
    _reviewed(sha, env, read)
    _unchanged_protected_paths(sha, head, env, read)


if __name__ == '__main__':
    try:
        verify(os.environ)
    except Exception:
        raise SystemExit('READ_ONLY_SOURCE_REFUSED') from None
    print('READ_ONLY_EXACT_SOURCE_VERIFIED')
