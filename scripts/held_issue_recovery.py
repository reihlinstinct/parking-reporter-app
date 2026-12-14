"""Single-case, exact-revision recovery. No ordinary batch release or automatic retry."""
import copy
import hashlib
import json
import re

from approved_batch_history import decrypt_claim
from approved_report import canonical, normalize, perform
from bound_issue_input import bind
from issue_claim_store import IssueClaim
from issue_writer_fence import WriterFence
from live_batch_input import need, no_duplicates
from multi_original_issue import scan_manifest
from supervised_api_trial import MAX_RECORD
from submission_branch import OWNER_ID
RECORD_KEYS = {'schemaVersion', 'manifest', 'runId', 'state', 'noReplay', 'photos'}


def validate_recovery(value):
    need(isinstance(value, dict) and set(value) == {'heldBlob', 'heldRunId', 'nonIntake', 'evidenceSha256'} and
         value['nonIntake'] == 'OWNER_ATTESTS_106_CONFIRMED_NON_INTAKE' and
         isinstance(value['heldBlob'], str) and re.fullmatch('[0-9a-f]{40}', value['heldBlob']) and
         isinstance(value['heldRunId'], str) and re.fullmatch('[1-9][0-9]{0,29}', value['heldRunId']) and
         isinstance(value['evidenceSha256'], str) and re.fullmatch('[0-9a-f]{64}', value['evidenceSha256']),
         'exact owner reconciliation required')


def verify_old_run(recovery, read, current_run):
    validate_recovery(recovery)
    prior = recovery['heldRunId']
    need(prior != current_run, 'recovery needs a different failed run')
    job = read('/actions/runs/' + prior)
    need(isinstance(job, dict) and str(job.get('id')) == prior and
         job.get('path') == '.github/workflows/approved-case-batch.yml' and
         job.get('event') == 'workflow_dispatch' and job.get('run_attempt') == 1 and
         isinstance(job.get('actor'), dict) and str(job['actor'].get('id')) == OWNER_ID and
         job.get('status') == 'completed' and job.get('conclusion') == 'failure',
         'prior dispatch is not a terminal failed first attempt')


def execute(manifest, approval, recovery, *, snapshots, photo_oids, key_id, seed, password,
            token, api, guard, current_trees, run_id, opener=None):
    recovery = copy.deepcopy(recovery)
    validate_recovery(recovery)
    need(isinstance(run_id, str) and re.fullmatch('[1-9][0-9]{0,29}', run_id) and
         run_id != recovery['heldRunId'], 'new recovery run required')
    manifest, frozen = normalize(manifest)
    approval = copy.deepcopy(approval)
    need(len(manifest['originals']) == 1 and approval['kind'] == 'nonvehicle',
         'recovery limited to one nonvehicle report with one original')
    binding = bind(manifest, key_id=key_id, seed=seed, kind='nonvehicle', stable_issue_id=approval['stableIssueId'])
    need(approval['admission'] == binding, 'recovery requires exact issue admission without reuse override')
    identity = binding['issueIdentity']
    path = 'api-issues/' + identity + '.aesgcm'
    need(len(snapshots) == 2 and path not in snapshots[1].entries, 'recovery claim location ambiguous')
    entry = snapshots[0].entries.get(path)
    need(entry and entry[2] == recovery['heldBlob'], 'held revision changed')
    raw = snapshots[0].read(path, MAX_RECORD)
    oid = hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()
    need(oid == entry[2], 'held ciphertext does not match revision')
    old = json.loads(decrypt_claim(raw, password), object_pairs_hook=no_duplicates,
                     parse_constant=lambda _: (_ for _ in ()).throw(ValueError('invalid held claim')))
    journal_binding = dict(binding, stableIssueId=approval['stableIssueId'], keyId=key_id)
    need(isinstance(old, dict) and set(old) == {'schemaVersion', 'noReplay', 'issue', 'record'} and
         old['schemaVersion'] == 3 and old['noReplay'] is True and old['issue'] == journal_binding,
         'held issue binding changed')
    record = old['record']
    pending = [dict(sha256=x['sha256'], state='pending') for x in manifest['report']['photos']]
    need(isinstance(record, dict) and set(record) == RECORD_KEYS and record['schemaVersion'] == 1 and
         record['runId'] == recovery['heldRunId'] and record['state'] == 'creating' and
         record['noReplay'] is True and record['manifest'] == manifest and record['photos'] == pending,
         'held claim is not an unused pre-receipt recovery candidate')
    # Skip only this authenticated record as a duplicate. All other history stays in scope.
    state = scan_manifest(manifest, approval, snapshots=snapshots, photo_oids=photo_oids,
        key_id=key_id, seed=seed, password=password, allow_unclaimed=True,
        recovered_revision=(identity, oid))
    need(not state['sameIssueHeld'] and not state['reused'], 'other matching history prevents recovery')
    fence = WriterFence(*[{p: e[2] for p, e in s.entries.items()} for s in snapshots])
    def checked():
        guard()
        fence.check(*current_trees())
        need(canonical(manifest) == frozen, 'recovery manifest changed')
    checked()
    api.preflight([copy.deepcopy(manifest['report'])])
    checked()
    claim = IssueClaim(identity, token, password, journal_binding, opener=opener, acknowledged=fence.acknowledge)
    claim.claim.revision = oid  # Existing private CAS must consume this exact revision before create.
    record = dict(record, runId=run_id, recovery=recovery)
    return perform(dict(manifest=manifest, report=manifest['report'], originals=manifest['originals'],
                        claims=[claim], record=record, save=lambda: claim.save(record)), api, checked)
