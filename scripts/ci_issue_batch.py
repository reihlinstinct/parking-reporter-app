"""Inactive actual-controller integration with immutable history and exact CAS write fence.

Network, package approval/source validation and live tree retrieval remain explicit ports.
No CLI or environment activation is provided by this slice.
"""
import copy
from bound_issue_input import verify
from multi_original_issue import scan_manifest, execute_one
from ci_issue_controller import run
from issue_claim_store import IssueClaim
from issue_writer_fence import WriterFence
from live_batch_input import need
from report_issue_identity import admit


def execute(manifests,approvals,*,snapshots,photo_oids,key_id,seed,password,token,
            api,guard,current_trees,run_id,opener=None,results=None):
    need(len(manifests)==len(approvals) and 1<=len(manifests)<=10,'issue batch shape refused')
    trees=[{p:e[2] for p,e in s.entries.items()} for s in snapshots]
    need(len(trees)==2,'both snapshots required')
    fence=WriterFence(*trees);states=[];seen=set();stable_ids=set()
    # All identities and complete evidence snapshots checked before ANY case effects.
    for m,a in zip(manifests,approvals):
        binding=verify(m,a['admission'],key_id=key_id,seed=seed,kind=a['kind'],stable_issue_id=a['stableIssueId'])
        identity=binding['issueIdentity'];need(identity not in seen,'duplicate batch issue');seen.add(identity)
        if a['kind']=='nonvehicle':
            need(a['stableIssueId'] not in stable_ids,'duplicate stable nonvehicle issue')
            stable_ids.add(a['stableIssueId'])
        state=scan_manifest(m, a, snapshots=snapshots, photo_oids=photo_oids,
            key_id=key_id, seed=seed, password=password)
        states.append(state)
    def current_guard():
        # History is a cached classification of immutable snapshots, not a fresh rescan.
        # Compare the full live private trees before every effect; any movement holds.
        guard();fence.check(*current_trees())
    done=results if results is not None else []
    # Do not partially file a batch whose later case still needs a conscious Warning choice.
    for m,a,state in zip(manifests,approvals,states):
        binding=a['admission']
        admission=admit(kind=a['kind'],original_sha=m['originals'][0]['sha256'],
            identity=binding['issueIdentity'],manifest_sha=binding['manifestSha256'],
            evidence_snapshot=state['snapshot'],evidence_reused=state['reused'],
            same_issue_held=state['sameIssueHeld'],acknowledgment=binding.get('acknowledgment'))
        if not admission['mayReserve']:
            return dict(outcome='warning',warning=admission['warning'],completed=done)
    current_guard()
    prepared=[copy.deepcopy(m['report']) for m in manifests]
    api.preflight(copy.deepcopy(prepared))
    current_guard()
    class PreparedCaseApi:
        def __init__(self,report):self.report=copy.deepcopy(report)
        def preflight(self,reports):
            need(reports==[self.report],'prepared case report changed')
            current_guard()
        def create(self,report):return api.create(report)
        def attach(self,*args):return api.attach(*args)
    for m,a,state in zip(manifests,approvals,states):
        def factory(identity):
            return IssueClaim(identity,token,password,dict(a['admission'],stableIssueId=a['stableIssueId'],keyId=key_id),opener=opener,acknowledged=fence.acknowledge)
        # Single-original manifests file through the single-original controller
        # (ci_issue_controller.run -> issue_reservation.execute: reservation, create,
        # attach). execute_one is the multi-original controller only; its
        # 'multi-original issue required' refusal never blocks single-photo filing.
        controller=execute_one if len(m['originals']) > 1 else run
        result=controller(m,a,key_id=key_id,seed=seed,history=lambda *args:copy.deepcopy(state),
                   claim_factory=factory,api=PreparedCaseApi(m['report']),guard=current_guard,run_id=run_id)
        if result.get('outcome')=='warning':return dict(outcome='warning',warning=result['warning'],completed=done)
        done.append(result)
    return dict(outcome='complete',completed=done)
