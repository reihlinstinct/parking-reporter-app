"""Default-off composition for continuation storage, proof checks and writer fencing.

No environment-variable activation, remote adapter, CLI or endpoint is defined.
All ports are independently reviewed dependencies; tests use disposable fakes.
"""
from copy import deepcopy
import math

from interrupted_issue_continuation import digest, establish_plan, execute, hex_id
from interrupted_issue_history import git_oid, inspect, path_for, validate_row
from live_batch_input import need
from supervised_api_trial import encrypt_record


def cloned_trees(rows):
    need(isinstance(rows,(list,tuple)) and len(rows)==2 and all(isinstance(t,dict) and t for t in rows),
         'two complete private trees required')
    need(all(isinstance(p,str) and hex_id(h,40) for t in rows for p,h in t.items()), 'private tree identity refused')
    return [dict(row) for row in rows]


class ContinuationJournal:
    """Only the exact continuation slot can be written; acknowledge ciphertext readback."""
    def __init__(self, issue, pinned_trees, *, claim, claim_revision, password, current_trees, read_blob, put_cas, verify_lease):
        self.issue=issue
        self.path=path_for(issue)
        self.expected=cloned_trees(pinned_trees)
        need(self.path not in self.expected[0] and self.path not in self.expected[1], 'continuation already held')
        self.claim=deepcopy(claim); self.claim_revision=claim_revision
        self.password=password; self.current_trees=current_trees; self.read_blob=read_blob; self.put_cas=put_cas
        self.verify_lease=verify_lease
        self.last=None; self.poisoned=False

    def check(self):
        need(not self.poisoned and cloned_trees(self.current_trees())==self.expected, 'continuation writer fence moved')
        need(self.verify_lease(deepcopy(self.expected)) is True, 'exclusive writer proof unavailable')

    def save(self, issue, prior, row):
        need(issue==self.issue and prior==self.expected[0].get(self.path), 'continuation CAS predecessor changed')
        self.check()
        safe=validate_row(row,self.claim,self.claim_revision,self.issue)
        if self.last is None:
            need(prior is None and safe['state']=='opened', 'first continuation write must be create-only')
        else:
            allowed={
                'opened': {'creating','attaching','complete','aborted'}, 'creating': {'created'},
                'created': {'attaching'}, 'attaching': {'attached'}, 'attached': {'attaching','complete'},
            }
            need(safe['state'] in allowed.get(self.last['state'],set()) and safe['plan']==self.last['plan'],
                 'continuation state transition refused')
            if safe['state']=='attached':
                need(safe['currentPhoto']==self.last['currentPhoto'] and
                     safe['attached']==self.last['attached']+[safe['currentPhoto']], 'attachment acknowledgment changed')
            else:
                need(safe['attached']==self.last['attached'], 'attachment checkpoint skipped')
            if safe['state']!='created':
                need(safe['case']==self.last['case'], 'continuation case changed')
        self.poisoned=True
        cipher=encrypt_record(safe,self.password)
        wanted=git_oid(cipher)
        need(self.put_cas(self.path,prior,cipher)==wanted, 'continuation CAS acknowledgment uncertain')
        need(self.read_blob(self.path,wanted)==cipher, 'continuation write readback uncertain')
        updated=cloned_trees(self.expected); updated[0][self.path]=wanted
        need(cloned_trees(self.current_trees())==updated, 'continuation post-write fence moved')
        self.expected=updated; self.last=safe; self.poisoned=False
        return wanted


def run_qualified(*, enabled, permit, plan, pinned_trees, key_id, seed, password, clock,
                  current_trees, read_blob, put_cas, verify_owner, verify_prior_run,
                  verify_other_lanes, verify_exclusive_writer, read_inventory, qualify_inventory, api):
    """Single-case composition for a future reviewed entry point; disabled by default.

    `permit` is an independently verified envelope, not an authorization string.
    `plannedTreesSha256` pins both complete trees; `verify_other_lanes` must
    authenticate all possible successor records rather than treating an unknown
    record as clear. `read_inventory` is read-only and `qualify_inventory` must
    establish the live case's complete approved-photo inventory and freshness.
    Reviewers must qualify the provenance of every supplied port before activation.
    """
    need(enabled is True, 'interrupted issue continuation not enabled')
    pin=cloned_trees(pinned_trees)
    p=deepcopy(plan)
    need(isinstance(permit,dict) and set(permit)=={'issue','claimRevision','planSha256','plannedTreesSha256','writerFenceSha256','notAfter'} and
         permit['issue']==p['issue'] and permit['claimRevision']==p['priorRevision'] and
         permit['planSha256']==digest(p) and permit['plannedTreesSha256']==digest(pin) and
         hex_id(permit['writerFenceSha256'],64) and
         type(permit['notAfter']) is int and math.isfinite(clock()) and 0<permit['notAfter']-clock()<=21600,
         'invalid or expired continuation permit')
    hold=deepcopy(permit)
    need(cloned_trees(current_trees())==pin, 'continuation source trees changed')
    found=inspect(p['issue'],pin[0],read_blob,key_id=key_id,seed=seed,password=password)
    need(found['continuation'] is None and found['claimRevision']==p['priorRevision'], 'continuation already held or source moved')
    need(verify_exclusive_writer(deepcopy(hold),deepcopy(pin)) is True, 'exclusive writer proof unavailable')
    original=found['claim']
    need(establish_plan(p['issue'],found['claimRevision'],original,action=p['action'],
                        proved=p['approvedProof'],case_inventory=p['inventory'])==p, 'recovery plan is not history-bound')
    journal=ContinuationJournal(p['issue'],pin,claim=original,claim_revision=found['claimRevision'],password=password,
                                current_trees=current_trees,read_blob=read_blob,put_cas=put_cas,
                                verify_lease=lambda trees:verify_exclusive_writer(deepcopy(hold),trees))

    def current(issue):
        journal.check()
        r=inspect(issue,journal.expected[0],read_blob,key_id=key_id,seed=seed,password=password)
        need(r['continuation']==journal.last, 'continuation readback changed')
        return r['claimRevision'],r['claim']

    def verify(exact,phase):
        if exact!=p or permit!=hold or not math.isfinite(clock()) or clock()>=hold['notAfter']:
            return False
        journal.check()
        if verify_owner(deepcopy(hold),deepcopy(p)) is not True:
            return False
        if verify_other_lanes(deepcopy(journal.expected),p['issue'],p['priorRevision']) is not True:
            return False
        if phase in ('before_reservation','before_create','before_abort'):
            if verify_prior_run(deepcopy(original),deepcopy(p),phase) is not True:
                return False
        if p['action']=='attach_only':
            expected=p['knownPresent'] if journal.last is None else journal.last['attached']
            actual=read_inventory(deepcopy(p['municipalCase']))
            if not (isinstance(actual,dict) and set(actual)=={'case','attached','proof'} and
                    actual['case']==p['municipalCase'] and hex_id(actual['proof'],64) and
                    isinstance(actual['attached'],list) and all(hex_id(h,64) for h in actual['attached']) and
                    len(set(actual['attached']))==len(actual['attached']) and set(actual['attached'])==set(expected) and
                    qualify_inventory(deepcopy(actual),deepcopy(p),phase) is True):
                return False
            if phase=='before_reservation' and actual!=p['inventory']:
                return False
            if phase=='before_attachment_proved_absent':
                need(journal.last is not None and journal.last['currentPhoto'] in p['priorUncertainProvedAbsent'] and
                     journal.last['currentPhoto'] not in actual['attached'], 'negative photo evidence changed')
        journal.check()
        return True

    return execute(plan,original,verify=verify,current=current,journal=journal,api=api)
