"""Explicit pre-create continuation controller. No CLI, network or default activation.

Caller independently authenticates the historical proof and current issue ciphertext.
The same issue is updated by exact CAS; no claim is released or renamed.
"""
import copy
import hashlib
import re

from approved_report import canonical, normalize, perform
from live_batch_input import need

HEX40 = re.compile(r'[0-9a-f]{40}\Z')
HEX64 = re.compile(r'[0-9a-f]{64}\Z')
PROOF_FIELDS = {'priorRunId', 'priorSource', 'priorArtifactSHA256', 'priorLogSHA256',
                'priorClaimBlob', 'priorClaimSHA256', 'manifestSHA256', 'issueIdentity'}


def validate(claim, proof, *, current_blob, current_cipher_sha, verified_proof):
    """verified_proof comes from an independent authenticated evidence verifier.

    Equality binds the complete evidence set; this function does not derive a grant
    from a self-described proof or from an untrusted package.
    """
    need(isinstance(proof, dict) and set(proof) == PROOF_FIELDS, 'proof shape refused')
    need(proof == verified_proof, 'independently verified proof required')
    need(all(isinstance(proof[k], str) and
             (HEX40.fullmatch(proof[k]) if k in {'priorSource', 'priorClaimBlob'}
              else re.fullmatch(r'[1-9][0-9]{0,19}', proof[k]) if k == 'priorRunId'
              else HEX64.fullmatch(proof[k])) for k in PROOF_FIELDS), 'proof pin refused')
    need(current_blob == proof['priorClaimBlob'] and
         current_cipher_sha == proof['priorClaimSHA256'], 'held issue changed')
    need(isinstance(claim, dict) and set(claim) == {'schemaVersion', 'noReplay', 'issue', 'record'}
         and claim['schemaVersion'] == 3 and claim['noReplay'] is True, 'held envelope refused')
    binding, record = claim['issue'], claim['record']
    need(isinstance(binding, dict) and binding.get('kind') == 'nonvehicle' and
         binding.get('issueIdentity') == proof['issueIdentity'] and
         binding.get('manifestSha256') == proof['manifestSHA256'], 'issue binding changed')
    need(isinstance(record, dict) and set(record) ==
         {'schemaVersion', 'manifest', 'runId', 'state', 'noReplay', 'photos'} and
         record['schemaVersion'] == 1 and record['noReplay'] is True and
         record['state'] == 'creating' and record['runId'] == proof['priorRunId'],
         'only exact pre-create held record supported')
    manifest, frozen = normalize(record['manifest'])
    need(len(manifest['originals']) == 1 and len(manifest['report']['photos']) == 1 and
         'plate' not in manifest['report'] and 'plateClass' not in manifest['report'],
         'single nonvehicle continuation required')
    need(hashlib.sha256(frozen.encode()).hexdigest() == proof['manifestSHA256'],
         'approved manifest changed')
    need(record['photos'] == [dict(sha256=manifest['report']['photos'][0]['sha256'], state='pending')],
         'photo state changed')
    return manifest, frozen


def execute(claim, proof, *, current_blob, current_cipher_sha, verified_proof,
            issue_cas, attempt_journal, api, guard, run_id):
    """Explicit ports: issue_cas must bind current_blob before any write.

    guard must recheck source, immutable current history, exact approved bytes,
    conscious reuse and the exclusive writer fence. Both journals are encrypted
    and persistence-acknowledged by their caller-owned adapters. Any uncertainty
    stops with the same issue still held. No effect call is retried here.
    """
    manifest, frozen = validate(claim, proof, current_blob=current_blob,
                               current_cipher_sha=current_cipher_sha, verified_proof=verified_proof)
    need(isinstance(run_id, str) and re.fullmatch(r'[1-9][0-9]{0,19}', run_id) and
         run_id != proof['priorRunId'], 'new explicit run required')
    need(issue_cas.revision == current_blob, 'exact existing issue CAS required')
    need(attempt_journal.revision is None, 'new create-only attempt journal required')
    binding = copy.deepcopy(claim['issue'])
    record = copy.deepcopy(claim['record'])
    proof_pin = hashlib.sha256(canonical(proof).encode()).hexdigest()
    guard()
    api.preflight([copy.deepcopy(manifest['report'])])
    guard()
    # Create-only attempt journal first. A second dispatch must not reopen it.
    attempt_journal.save(dict(schemaVersion=1, state='reserved', noReplay=True,
                              proof=copy.deepcopy(proof), proofSHA256=proof_pin, runId=run_id))
    record['precreateContinuation'] = dict(proofSHA256=proof_pin, priorRunId=record['runId'], runId=run_id)
    def save():
        need(canonical(manifest) == frozen, 'approved continuation changed')
        issue_cas.save(dict(schemaVersion=3, noReplay=True, issue=copy.deepcopy(binding),
                            record=copy.deepcopy(record)))
    state = dict(manifest=manifest, frozen=frozen, report=manifest['report'],
                 originals=manifest['originals'], claims=[issue_cas], record=record, save=save)
    # perform persists creating, runs the final guard, then calls create exactly once.
    result = perform(state, api, guard)
    attempt_journal.save(dict(schemaVersion=1, state='complete', noReplay=True,
                              proofSHA256=proof_pin, runId=run_id, result=copy.deepcopy(result)))
    return result
