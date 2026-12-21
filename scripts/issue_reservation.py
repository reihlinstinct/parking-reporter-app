"""Pure fixed-issue durable claim controller for the revised identity policy. No live caller."""
import copy
import hashlib
import re
from approved_report import canonical,normalize,perform,reserve
from live_batch_input import need
from report_issue_identity import admit, PARKING as VEHICLE_CATEGORIES


def execute(manifest,identity,admission,claim_factory,api,guard,run_id,legacy_check):
    """legacy_check verifies ALL original aliases, returns current immutable evidence snapshot.

    Every photo must be classified before admission. The port must refuse same issue on
    existing/uncertain history and identify harmless evidence-only reuse separately. Caller
    establishes owner authority; an acknowledgment in data does not do so on its own.
    """
    approved,frozen=normalize(manifest)
    need(len(approved['originals'])==1,'single-original first integration required')
    need(isinstance(admission,dict) and admission.get('issueIdentity')==identity,'issue binding refused')
    need(admission.get('manifestSha256')==hashlib.sha256(frozen.encode()).hexdigest(), 'manifest binding refused')
    kind=admission['kind'];report=approved['report']
    need(isinstance(report['subjectCode'],str) and re.fullmatch('[1-9][0-9]{0,9}',report['subjectCode']),
         'noncanonical category refused')
    need((kind=='vehicle' and report.get('plate') and report['subjectCode'] in VEHICLE_CATEGORIES) or
         (kind=='nonvehicle' and not report.get('plate') and report['subjectCode'] not in VEHICLE_CATEGORIES),
         'issue kind contradicts municipal report')
    expected=canonical(admission)
    evidence=legacy_check(approved,identity)
    result=admit(kind=kind,original_sha=approved['originals'][0]['sha256'],identity=identity,
                 manifest_sha=admission['manifestSha256'],evidence_snapshot=evidence['snapshot'],
                 evidence_reused=evidence['reused'],same_issue_held=evidence['sameIssueHeld'],
                 acknowledgment=admission.get('acknowledgment'))
    if not result['mayReserve']:return result
    def check():
        need(canonical(approved)==frozen and canonical(admission)==expected,'issue changed')
        guard()
        current=legacy_check(approved,identity)
        need(current==evidence,'historical evidence changed')
    check();api.preflight([copy.deepcopy(report)]);check()
    # Identity belongs to the logical issue. The original hash remains evidence only.
    state=reserve(approved,frozen,lambda original:claim_factory(identity),run_id)
    check()
    return perform(state,api,guard)
