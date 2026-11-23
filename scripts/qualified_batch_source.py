"""Exact reviewed, green, immutable batch source. No municipal or private reads."""
import re
from live_batch_input import need
import source_diagnostics as diagnostics
from submission_branch import REQUIRED_CHECKS

TAG_NAME = 'batch-known-good-executable-v1'


def verify(env, read):
    source = env.get('BATCH_SOURCE_SHA', '')
    tag_sha = env.get('BATCH_SOURCE_PIN', '')
    need(re.fullmatch('[0-9a-f]{40}', source) and source == env['GITHUB_SHA'],
         'batch qualified source SHA mismatch')
    need(re.fullmatch('[0-9a-f]{40}', tag_sha), 'batch immutable tag object required')
    ref = 'refs/heads/submission/batch-' + env['BATCH_APPROVED_OUTER_SHA256'][:24]
    need(env['GITHUB_REF'] == ref, 'batch package branch identity refused')
    need(read('/git/ref/heads/' + ref.removeprefix('refs/heads/'), env)['object']['sha'] == source,
         'batch package branch source changed')
    tag = read('/git/tags/' + tag_sha, env)
    need(tag.get('sha') == tag_sha and tag.get('tag') == TAG_NAME and
         tag.get('object', {}).get('type') == 'commit' and
         tag['object'].get('sha') == source, 'batch qualified tag identity refused')
    review = read('/commits/' + source + '/status?per_page=100', env)
    statuses = review.get('statuses', [])
    need(review.get('total_count') == len(statuses) and len(statuses) <= 100,
         'batch independent review evidence incomplete')
    gates = [row for row in statuses if row.get('context') == 'Independent review gate']
    need(len(gates) == 1 and gates[0].get('state') == 'success',
         'batch exact-head trusted independent PASS required')
    checks = read('/commits/' + source + '/check-runs?per_page=100', env)
    rows = checks.get('check_runs', [])
    need(checks.get('total_count') == len(rows) and 0 < len(rows) <= 100,
         'batch qualified checks incomplete')
    rows = [row for row in rows if row.get('name') not in {'batch-source', 'submit-batch'}]
    need(REQUIRED_CHECKS <= {row.get('name') for row in rows}, 'batch technical checks missing')
    diagnostics.check_green(rows, 'batch qualified technical CI not green')
