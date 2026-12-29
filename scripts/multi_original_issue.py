"""Synthetic-testable multi-original nonvehicle issue adapter. No authority or live calls.

Every original/outgoing pair is authenticated independently against the same complete history.
One logical issue journal contains all evidence and progress; existing/uncertain issue IDs hold.
"""
import copy
import hashlib
from approved_report import canonical, normalize, perform, IssueEffectEvent, observe_issue_effect
from bound_issue_input import verify
from issue_history_snapshot import scan
from live_batch_input import need
from report_issue_identity import admit


def scan_manifest(manifest, approval, *, snapshots, photo_oids, key_id, seed, password, allow_unclaimed=None, transport_path=None, recovered_revision=None):
    binding=verify(manifest,approval['admission'],key_id=key_id,seed=seed,
                   kind=approval['kind'],stable_issue_id=approval['stableIssueId'])
    multi=len(manifest['originals']) > 1
    states=[]
    for original,photo in zip(manifest['originals'],manifest['report']['photos']):
        hashes={original['sha256'],photo['sha256']}
        states.append(scan(snapshots,original['sha256'],photo['sha256'],binding['issueIdentity'],password,
            key_id=key_id,seed=seed,photo_oids={h:photo_oids[h] for h in hashes},
            allow_unclaimed=multi if allow_unclaimed is None else allow_unclaimed,
            stable_issue_id=approval['stableIssueId'] if approval['kind']=='nonvehicle' else None,
            current_kind=approval['kind'], transport_path=transport_path, recovered_revision=recovered_revision))
    if not multi:
        return states[0]
    return dict(snapshot=hashlib.sha256(canonical(states).encode()).hexdigest(),
                reused=any(s['reused'] for s in states),
                sameIssueHeld=any(s['sameIssueHeld'] for s in states))


def reserve_one(manifest, approval, *, key_id, seed, history, claim_factory, api, guard, run_id, observer=None):
    """Admit, preflight and create-only reserve ONE multi-original issue. No municipal write.

    Returns dict(state, check) for perform(), or the admission decision when it refuses."""
    need(isinstance(approval,dict) and set(approval)=={'kind','stableIssueId','admission'} and
         approval['kind']=='nonvehicle','explicit nonvehicle issue required')
    approved,frozen=normalize(manifest)
    need(len(approved['originals'])>1,'multi-original issue required')
    need(isinstance(run_id,str) and 0<len(run_id)<=100,'issue run refused')
    args=dict(key_id=key_id,seed=seed,kind='nonvehicle',stable_issue_id=approval['stableIssueId'])
    binding=verify(approved,approval['admission'],**args)
    expected=canonical(approval)
    evidence=history(approved,binding['issueIdentity'])
    need(isinstance(evidence,dict) and set(evidence)=={'snapshot','reused','sameIssueHeld'},
         'complete multi-original history required')
    decision=admit(kind='nonvehicle',original_sha=approved['originals'][0]['sha256'],
        identity=binding['issueIdentity'],manifest_sha=binding['manifestSha256'],
        evidence_snapshot=evidence['snapshot'],evidence_reused=evidence['reused'],
        same_issue_held=evidence['sameIssueHeld'],acknowledgment=approval['admission'].get('acknowledgment'))
    if not decision['mayReserve']:
        return decision
    def check():
        need(canonical(approved)==frozen and canonical(approval)==expected,'issue input changed')
        verify(approved,approval['admission'],**args)
        guard()
        # Caller history is an immutable-snapshot classification. The caller guard
        # checks full live trees; this comparison detects classification/input drift only.
        need(history(approved,binding['issueIdentity'])==evidence,'historical classification changed')
        need(canonical(approved)==frozen and canonical(approval)==expected,'issue input changed during guard')
    check();api.preflight([copy.deepcopy(approved['report'])]);check()
    claim=claim_factory(binding['issueIdentity'])
    record=dict(schemaVersion=1,manifest=approved,runId=run_id,state='reserved',noReplay=True,
        photos=[dict(sha256=p['sha256'],state='pending') for p in approved['report']['photos']])
    poisoned=False
    def save():
        nonlocal poisoned
        need(not poisoned,'issue persistence uncertain')
        try:
            need(canonical(approved)==frozen,'issue evidence changed')
            claim.save(copy.deepcopy(record))
        except BaseException:
            poisoned=True
            raise
    try:
        save()
    except Exception:
        observe_issue_effect(observer, IssueEffectEvent.CLAIM_UNVERIFIED)
        raise
    check()
    state=dict(manifest=approved,frozen=frozen,report=approved['report'],originals=approved['originals'],
               claims=[claim],record=record,save=save)
    return dict(state=state,check=check)


def execute_one(manifest, approval, **kw):
    reserved=reserve_one(manifest,approval,**kw)
    if 'check' not in reserved:
        return reserved
    return perform(reserved['state'],kw['api'],reserved['check'])
