"""Explicit issue batches with immutable history and exact CAS write fencing.

No CLI, source policy, approval inference or municipal transport lives here.
All exact logical issues reserve before the first create, including mixed evidence reuse.
"""
import copy
from approved_report import canonical, normalize, reserve, perform
from bound_issue_input import verify
from multi_original_issue import scan_manifest, reserve_one
from issue_claim_store import IssueClaim
from issue_writer_fence import WriterFence
from live_batch_input import need
from report_issue_identity import admit


def execute(manifests,approvals,*,snapshots,photo_oids,key_id,seed,password,token,
            api,guard,current_trees,run_id,opener=None,results=None,reuse_source=None,observer=None):
    need(len(manifests)==len(approvals) and 1<=len(manifests)<=10,'issue batch shape refused')
    done=results if results is not None else []
    need(done==[] and isinstance(run_id,str) and 0<len(run_id)<=100,'issue batch run refused')
    manifests=[normalize(m)[0] for m in manifests]
    approvals=copy.deepcopy(approvals)
    frozen=canonical([manifests,approvals])
    trees=[{p:e[2] for p,e in s.entries.items()} for s in snapshots]
    need(len(trees)==2,'both snapshots required')
    fence=WriterFence(*trees);states=[];seen=set();report_ids=set();stable_ids=set()
    acknowledged_source=None
    # Full package identity and history validation before any reservation or effects.
    for m,a in zip(manifests,approvals):
        need(isinstance(a,dict) and set(a)=={'kind','stableIssueId','admission'},'issue approval envelope refused')
        rid=m['report']['reportId'];need(rid not in report_ids,'duplicate batch report');report_ids.add(rid)
        binding=verify(m,a['admission'],key_id=key_id,seed=seed,kind=a['kind'],stable_issue_id=a['stableIssueId'])
        identity=binding['issueIdentity'];need(identity not in seen,'duplicate batch issue');seen.add(identity)
        if a['kind']=='nonvehicle':
            need(a['stableIssueId'] not in stable_ids,'duplicate stable nonvehicle issue')
            stable_ids.add(a['stableIssueId'])
        originals={x['sha256'] for x in m['originals']}
        source, path = snapshots, None
        if 'acknowledgment' in a['admission']:
            need(callable(reuse_source), 'verified transport lineage required')
            if acknowledged_source is None:
                acknowledged_source=reuse_source()
            source, path = acknowledged_source
        state=scan_manifest(m, a, snapshots=source, photo_oids=photo_oids,
            key_id=key_id, seed=seed, password=password, allow_unclaimed=True, transport_path=path)
        # Same-package evidence reuse also needs the explicit nonvehicle Warning choice.
        others=[x for x in manifests if x is not m]
        state['reused']=state['reused'] or any(originals & {y['sha256'] for y in x['originals']} for x in others)
        states.append(state)
    def current_guard():
        need(canonical([manifests,approvals])==frozen,'issue batch changed')
        guard();fence.check(*current_trees())
        need(canonical([manifests,approvals])==frozen,'issue batch changed during guard')
    decisions=[]
    for m,a,state in zip(manifests,approvals,states):
        binding=a['admission']
        admission=admit(kind=a['kind'],original_sha=m['originals'][0]['sha256'],
            identity=binding['issueIdentity'],manifest_sha=binding['manifestSha256'],
            evidence_snapshot=state['snapshot'],evidence_reused=state['reused'],
            same_issue_held=state['sameIssueHeld'],acknowledgment=binding.get('acknowledgment'))
        if not admission['mayReserve']:
            return dict(outcome='warning',warning=admission['warning'],completed=done)
        decisions.append(admission)
    current_guard()
    api.preflight([copy.deepcopy(m['report']) for m in manifests])
    current_guard()
    class PreparedCaseApi:
        def __init__(self,report):self.report=copy.deepcopy(report)
        def preflight(self,reports):
            need(reports==[self.report],'prepared case report changed')
            current_guard()
        def create(self,report):return api.create(report)
        def attach(self,*args):return api.attach(*args)
    reserved=[]
    for m,a,state,admission in zip(manifests,approvals,states,decisions):
        identity=a['admission']['issueIdentity']
        # A non-vehicle reuse is a Warning that reserves and files (issue #1156), so the claim record
        # has to carry it: the journal entry is the only place the receipt can show why it was filed.
        carried=dict(a['admission'],stableIssueId=a['stableIssueId'],keyId=key_id)
        if admission['outcome'] in {'warning','acknowledged-warning'} and admission.get('warning'):
            carried['reuseWarning']=admission['warning']
        def factory(unused,identity=identity,carried=carried):
            return IssueClaim(identity,token,password,carried,
                              opener=opener,acknowledged=fence.acknowledge)
        # Observe only claim persistence here: multi-original reservation can also
        # fail during history or guard checks, which are not claim-write failures.
        if len(m['originals'])>1:
            # One logical issue journal owns every original; reserve it (no municipal effect) now.
            r=reserve_one(m,a,key_id=key_id,seed=seed,history=lambda *args,state=state:copy.deepcopy(state),
                claim_factory=factory,api=PreparedCaseApi(m['report']),guard=current_guard,run_id=run_id,
                observer=observer)
            if 'check' not in r:return dict(outcome='warning',warning=r['warning'],completed=done)
            reserved.append((r['state'],r['check']))
        else:
            reserved.append((reserve(m,canonical(m),factory,run_id,observer=observer),current_guard))
        current_guard()
    for state,check in reserved:
        done.append(perform(state,api,check,observer=observer))
    return dict(outcome='complete',completed=done)
