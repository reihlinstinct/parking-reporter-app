"""Inactive orchestration port. No CLI, environment reads, network or approval inference."""
import copy
from bound_issue_input import bind,verify
from issue_reservation import execute
from live_batch_input import need


def run(manifest, approval, *, key_id, seed, history, claim_factory, api, guard, run_id):
    """Caller supplies an authenticated exact approved envelope and fenced current history.

    This controller does not establish owner authority. It recomputes admission: a nonvehicle
    reuse with no acknowledgment is admitted as a warning and files with that warning on its
    claim record, a matching acknowledgment yields the acknowledged-warning decision, and a
    mismatched one is refused. The controller never creates an acknowledgment.
    """
    need(isinstance(approval,dict) and set(approval)=={'kind','stableIssueId','admission'},
         'issue approval envelope refused')
    args=dict(key_id=key_id,seed=seed,kind=approval['kind'],stable_issue_id=approval['stableIssueId'])
    binding=verify(manifest,approval['admission'],**args)
    frozen=copy.deepcopy(approval)
    def current_guard():
        need(approval==frozen,'issue approval changed')
        verify(manifest,approval['admission'],**args)
        guard()
    def legacy(approved,identity):
        need(identity==binding['issueIdentity'],'issue identity changed')
        current_guard()
        state=history(approved,identity)
        need(isinstance(state,dict) and set(state)=={'snapshot','reused','sameIssueHeld'},
             'complete issue history state required')
        return state
    return execute(manifest,binding['issueIdentity'],approval['admission'],claim_factory,
                   api,current_guard,run_id,legacy)
