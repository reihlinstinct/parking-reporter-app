"""Inactive capability surface: an effects gateway, not a raw municipal client."""
from copy import deepcopy

from interrupted_issue_continuation import digest, hex_id
from interrupted_issue_port_proofs import qualify_writer
from live_batch_input import need


def guarded_api(*, action, expected_report, expected_plan, scope_now, lease_now, lease_digest, worker,
                gateway_id, verifier, gateway):
    """Bind operations to the reviewed gateway's atomic writer-epoch validation.

    `gateway.perform` must atomically validate epoch/capability, recheck attachment
    inventory where applicable, and issue the municipal effect without permitting a
    parallel writer. An ordinary HTTP client does not implement this contract.
    Network connections/configuration and proof issuers are intentionally absent.
    """
    need(action in ('complete_reserved','attach_only') and hex_id(lease_digest,64),'effect port unavailable')
    frozen=deepcopy(expected_report); plan=deepcopy(expected_plan)
    need(plan.get('action')==action and isinstance(frozen.get('photos'),list),'effect plan action refused')
    attached_case=[deepcopy(plan.get('municipalCase'))]
    expected_attached=list(plan.get('knownPresent',[])); dispatched=set()

    def dispatch(kind, payload):
        scope=scope_now()
        need(digest(plan)==scope.plan_sha,'effect plan changed')
        lease=lease_now(scope)
        qualify_writer(verifier,lease,scope,lease_digest=lease_digest,worker=worker,gateway=gateway_id)
        marker=(kind,payload.get('photo',{}).get('sha256') if kind=='attach' else None)
        effect_id=digest(dict(issue=scope.issue,planSha256=scope.plan_sha,kind=kind,photoSha256=marker[1]))
        need(marker not in dispatched, 'effect already started; do not replay')
        request=dict(scope=scope.values(),writerLease=deepcopy(lease),worker=worker,gateway=gateway_id,
                     operation=kind,effectId=effect_id,payload=deepcopy(payload),payloadSha256=digest(payload))
        # Once the gateway is called, absence of an acknowledgment is not absence of effect.
        dispatched.add(marker)
        # Deadline/epoch validation at actual dispatch is the remote gateway's
        # job; a local check or attestation alone cannot remove that race.
        result=gateway.perform(request)
        need(isinstance(result,dict) and set(result)=={'writerEpoch','payloadSha256','result'} and
             type(result['writerEpoch']) is int and result['writerEpoch']==scope.writer_epoch and
             result['payloadSha256']==request['payloadSha256'],'effect acknowledgment uncertain')
        return deepcopy(result['result'])

    class AttachOnly:
        def attach(self,case,report,photo):
            need(report==frozen and case==attached_case[0] and photo in frozen['photos'] and
                 photo['sha256'] in plan['missing'],'attachment outside pinned plan')
            result=dispatch('attach',dict(case=case,report=report,photo=photo,
                            expectedAttached=list(expected_attached),
                            inventoryPolicy='require-fresh-exact-case-inventory' if action=='attach_only' else 'same-session-created-case',
                            provedPreviouslyAbsent=photo['sha256'] in plan['priorUncertainProvedAbsent']))
            if result is True: expected_attached.append(photo['sha256'])
            return result
    class CreateAndAttach(AttachOnly):
        def create(self,report):
            need(report==frozen,'create outside pinned plan')
            case=dispatch('create',dict(report=report)); attached_case[0]=deepcopy(case); return case
    return AttachOnly() if action=='attach_only' else CreateAndAttach()
