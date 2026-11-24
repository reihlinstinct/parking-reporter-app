"""One explicit recovery integration, authenticated proof and fresh full-history fence."""
import copy
import hashlib
import json

from approved_report import canonical
from bound_issue_input import verify as verify_binding
from issue_continuation_store import ContinuationStore
from issue_history_snapshot import scan
from issue_precreate_continuation import execute
from issue_precreate_evidence import verify as verify_evidence
from issue_precreate_fetch import retrieve
from issue_writer_fence import WriterFence
from live_batch_input import need
from report_issue_identity import warning


def run(manifests, approvals, continuation, *, snapshots, photo_oids, key_id, seed, password,
        token, api, guard, current_trees, run_id, env, evidence_fetch=retrieve, store=ContinuationStore):
    need(len(manifests)==len(approvals)==1, 'single held issue required')
    need(isinstance(continuation,dict) and set(continuation)=={'proof','historyAcknowledgment'},
         'explicit continuation package required')
    proof=continuation['proof']
    manifest, approval=manifests[0], approvals[0]
    binding=verify_binding(manifest,approval['admission'],key_id=key_id,seed=seed,
                           kind=approval['kind'],stable_issue_id=approval['stableIssueId'])
    need(binding['kind']=='nonvehicle' and binding['issueIdentity']==proof['issueIdentity'] and
         binding['manifestSha256']==proof['manifestSHA256'], 'continuation package binding changed')
    identity=binding['issueIdentity']; path='api-issues/'+identity+'.aesgcm'
    need(path in snapshots[0].entries and path not in snapshots[1].entries,
         'exact held issue location refused')
    claim_blob=snapshots[0].entries[path][2]
    cipher=snapshots[0].read(path,1024*1024)
    # This production caller cannot self-certify proof from package content.
    evidence=evidence_fetch(proof,env)
    claim,verified=verify_evidence(proof,claim_cipher=cipher,claim_blob=claim_blob,
                                   password=password,**evidence)
    need(claim['record']['manifest']==manifest and
         claim['issue']==dict(approval['admission'],stableIssueId=approval['stableIssueId'],keyId=key_id),
         'unchanged approved issue required')
    original=manifest['originals'][0]['sha256']; outgoing=manifest['report']['photos'][0]['sha256']
    history=scan(snapshots,original,outgoing,identity,password,key_id=key_id,seed=seed,
                 photo_oids={h:photo_oids[h] for h in {original,outgoing}})
    need(history['sameIssueHeld'] is True and history['reused'] is True,
         'held issue current history missing')
    # A new conscious reuse acknowledgment binds the fresh snapshot, while the
    # municipal manifest/issue binding remain byte-for-byte unchanged.
    expected_warning=warning(original,identity,binding['manifestSha256'],history['snapshot'])
    need(continuation['historyAcknowledgment']==expected_warning,
         'fresh conscious reuse acknowledgment required')
    trees=[{p:e[2] for p,e in s.entries.items()}for s in snapshots]
    fence=WriterFence(*trees)
    attempt=hashlib.sha256(canonical(proof).encode()).hexdigest()
    need('api-continuations/'+attempt+'.aesgcm' not in fence.archive,
         'continuation attempt already held')
    frozen=copy.deepcopy(manifest)
    def current_guard():
        need(manifest==frozen,'continuation manifest changed')
        guard()
        fence.check(*current_trees())
    current_guard()
    issue=store(identity,token,password,fence,revision=claim_blob)
    journal=store(attempt,token,password,fence,attempt=True)
    return execute(claim,proof,current_blob=claim_blob,
        current_cipher_sha=hashlib.sha256(cipher).hexdigest(),verified_proof=verified,
        issue_cas=issue,attempt_journal=journal,api=api,guard=current_guard,run_id=run_id)
