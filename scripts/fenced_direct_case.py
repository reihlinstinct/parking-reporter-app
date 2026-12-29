"""Fenced single-case filing fallback. No standalone or local entrypoint.

The existing approved workflow supplies the owner/source guard and the sole
municipal Actions lane. This controller adds a permanent shared original hold
before delegating to the existing prepare, durable claim, create and attach path.
"""
import re

from approved_report_batch import run_batch
from live_batch_input import need
from private_original_hold import valid_oid
from shared_original_hold import original_hold

CONFIRM = 'FILE_FENCED_DIRECT_CASE_ONCE'
ENABLE = 'FENCED_DIRECT_CASE_V1'
WORKFLOW = '.github/workflows/approved-case-batch.yml'


def check_context(env, repository, repo_id):
    # The existing batch pins also require the owner, expiry, exact source,
    # immutable encrypted input, and independent writer-fenced attestation.
    need(env.get('GITHUB_REPOSITORY') == repository and env.get('GITHUB_REPOSITORY_ID') == repo_id and
         env.get('GITHUB_REF') == 'refs/heads/main' and env.get('GITHUB_ACTIONS') == 'true' and
         env.get('GITHUB_WORKFLOW_REF') == repository + '/' + WORKFLOW + '@refs/heads/main' and
         env.get('DIRECT_CASE_FALLBACK_ENABLED') == ENABLE and
         re.fullmatch('[1-9][0-9]{0,19}', env.get('GITHUB_RUN_ID', '')) and
         not env.get('RELEASE_CLAIM_SHA256'), 'direct fallback not enabled in the fenced workflow')


def check_run(run, env, repository, repo_id, owner_id):
    need(isinstance(run, dict) and str(run.get('id')) == env['GITHUB_RUN_ID'] and
         run.get('run_attempt') == 1 and run.get('event') == 'workflow_dispatch' and
         run.get('status') == 'in_progress' and run.get('path') == WORKFLOW and
         run.get('head_branch') == 'main' and run.get('head_sha') == env['GITHUB_SHA'] and
         run.get('repository', {}).get('full_name') == repository and
         str(run.get('repository', {}).get('id')) == repo_id and
         str(run.get('actor', {}).get('id')) == owner_id,
         'direct fallback workflow run unverified')


def validate_case(manifests, groups):
    need(len(manifests) == 1 and not groups, 'direct fallback requires one ungrouped case')
    need(len(manifests[0]['originals']) == 1 and len(manifests[0]['report']['photos']) == 1,
         'direct fallback requires one original and one outgoing photo')


def run_single(manifests, *, api, claim_factory, reconcile, guard, heads, archive_tree, snapshots,
               hold, run_id, results, groups=None, on_receipt=None):
    validate_case(manifests, groups)
    archive, ledger = snapshots
    expected_heads = [archive.commit, ledger.commit]
    expected_archive = {p: e[2] for p, e in archive.entries.items()}
    original = manifests[0]['originals'][0]['sha256']
    original_hold(original)  # Validate before constructing the archive path.
    claim_path = 'api-trials/' + original + '.aesgcm'
    attempted = False

    def fenced():
        guard()
        need(heads()[1] == expected_heads[1], 'direct fallback ledger moved; reconcile without replay')
        need(archive_tree() == expected_archive, 'direct fallback archive moved; reconcile without replay')

    def acknowledge(identity, prior, saved):
        need(identity == original and expected_archive.get(claim_path) == prior and valid_oid(saved),
             'direct fallback archive claim acknowledgment unverified')
        expected_archive[claim_path] = saved

    def claim_shared(trials):
        nonlocal attempted
        need(not attempted, 'direct fallback hold already attempted')
        attempted = True
        reconcile(trials)  # Verifies original and outgoing against both immutable histories.
        need(heads() == expected_heads, 'direct fallback history moved before hold')
        need(trials[0]['originalSha256'] == original, 'direct fallback original changed')
        expected_heads[1] = hold.claim(original, ledger)
        need(heads() == expected_heads, 'direct fallback history moved after hold')

    # run_batch calls reconcile before the first municipal request and guards
    # every effect. After the hold, only its own encrypted archive claims are
    # allowed by the existing sole-writer workflow lane; the ledger cannot move.
    # Any ambiguous reservation, create or attachment stops without deleting it.
    return run_batch(manifests, api=api, claim_factory=lambda identity: claim_factory(identity, acknowledge),
                     reconcile=claim_shared, guard=fenced, run_id=run_id, results=results, groups=groups,
                     on_receipt=on_receipt)
