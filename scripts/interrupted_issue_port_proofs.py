"""Verifier for independently trusted recovery-port attestations. No signing/export API."""
from copy import deepcopy
from dataclasses import dataclass
import re

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from approved_report import canonical
from interrupted_issue_continuation import digest, hex_id
from live_batch_input import need

LIFETIME = {'owner':21600,'writer':60,'cross-lane':60,'prior-run':300,'inventory':30}
DOMAIN = 'parking-report/interrupted-issue-port/v1\0'
ROLES = frozenset(LIFETIME)


class Verifier:
    """Accept only explicitly pinned, one-role public keys provisioned outside inputs."""
    def __init__(self, roots, *, clock, revoked):
        need(isinstance(roots,dict) and set(roots)==ROLES and
             all(isinstance(key,bytes) and len(key)==32 for key in roots.values()) and
             len(set(roots.values()))==len(ROLES), 'distinct recovery trust roots required')
        self.roots={role:Ed25519PublicKey.from_public_bytes(key) for role,key in roots.items()}
        self.clock=clock; self.revoked=revoked

    def verify(self, role, envelope, expected):
        need(role in self.roots and isinstance(envelope,dict) and
             set(envelope)=={'schema','role','issuedAt','expiresAt','payload','signature'} and
             type(envelope['schema']) is int and envelope['schema']==1 and envelope['role']==role and
             envelope['payload']==expected, 'attestation scope or role refused')
        start,end=envelope['issuedAt'],envelope['expiresAt']; now=self.clock()
        need(type(now) is int and type(start) is int and type(end) is int and
             0<end-start<=LIFETIME[role] and start<=now<end, 'attestation expired or not yet valid')
        need(isinstance(envelope['signature'],str) and re.fullmatch('[a-f0-9]{128}',envelope['signature']),
             'attestation signature format refused')
        signed={k:v for k,v in envelope.items() if k!='signature'}
        try:
            self.roots[role].verify(bytes.fromhex(envelope['signature']),(DOMAIN+canonical(signed)).encode())
        except InvalidSignature:
            raise ValueError('attestation signature invalid') from None
        need(self.revoked(role,digest(signed)) is False, 'attestation revocation state unavailable')
        return deepcopy(expected)


@dataclass(frozen=True)
class Scope:
    issue: str
    claim_revision: str
    plan_sha: str
    archive_head: str
    ledger_head: str
    writer_epoch: int

    def values(self):
        need(hex_id(self.issue,64) and hex_id(self.claim_revision,40) and hex_id(self.plan_sha,64) and
             hex_id(self.archive_head,40) and hex_id(self.ledger_head,40) and
             type(self.writer_epoch) is int and self.writer_epoch>0, 'invalid recovery port scope')
        return dict(issue=self.issue,claimRevision=self.claim_revision,planSha256=self.plan_sha,
                    archiveHead=self.archive_head,ledgerHead=self.ledger_head,writerEpoch=self.writer_epoch)


def qualify_owner(verifier, envelope, scope, permit, action):
    need(action in {'complete_reserved','abort_reserved','attach_only'} and
         permit['issue']==scope.issue and permit['claimRevision']==scope.claim_revision and
         permit['planSha256']==scope.plan_sha, 'owner permit scope differs')
    return verifier.verify('owner',envelope,dict(scope=scope.values(),permitSha256=digest(permit),action=action))


def qualify_writer(verifier, envelope, scope, *, lease_digest, worker, gateway):
    need(hex_id(lease_digest,64) and isinstance(worker,str) and 0<len(worker)<=120 and
         isinstance(gateway,str) and 0<len(gateway)<=120, 'writer lease binding refused')
    return verifier.verify('writer',envelope,dict(scope=scope.values(),leaseSha256=lease_digest,
                           worker=worker,gateway=gateway,exclusive=True,oldWorkersStopped=True))


def qualify_other_lanes(verifier, envelope, scope, *, complete_index_digest):
    need(hex_id(complete_index_digest,64), 'complete cross-lane index missing')
    return verifier.verify('cross-lane',envelope,dict(scope=scope.values(),indexSha256=complete_index_digest,
                           lanes=['canonical-issue','legacy-trial','owner-successor-v1','continuation-v1'],
                           verdict='no-conflict'))


def qualify_prior_run(verifier, envelope, scope, *, plan, pinned_effect_log, pinned_source):
    need(isinstance(plan,dict) and hex_id(pinned_effect_log,64) and hex_id(pinned_source,40) and
         digest(plan)==scope.plan_sha and plan.get('action') in {'complete_reserved','abort_reserved','attach_only'},
         'exact prior run proof needed')
    payload=dict(scope=scope.values(),priorRunId=plan['priorRunId'],proofSha256=plan['approvedProof'],
                 sourceCommit=pinned_source,effectLogSha256=pinned_effect_log,noLaterEffect=True)
    if plan['action']=='attach_only':
        # The original run accepted a case. Do not reuse or reinterpret a pre-create proof.
        # Inventory (including any uncertain upload) is qualified separately against this case.
        need(isinstance(plan.get('municipalCase'),dict) and plan['municipalCase'],'exact accepted case needed')
        payload.update(outcome='terminated-after-case-acceptance',caseSha256=digest(plan['municipalCase']),
                       oldWorkersStopped=True)
    else:
        payload.update(outcome='terminated-before-create')
    return verifier.verify('prior-run',envelope,payload)


def qualify_inventory(verifier, envelope, scope, *, inventory, verified_case, independently_known_source,
                      source_observed_at):
    now=verifier.clock()
    need(type(source_observed_at) is int and 0<=now-source_observed_at<=LIFETIME['inventory'] and
         isinstance(inventory,dict) and set(inventory)=={'case','attached','proof'} and
         inventory['case']==verified_case and hex_id(inventory['proof'],64) and isinstance(inventory['attached'],list) and
         all(hex_id(h,64) for h in inventory['attached']) and len(set(inventory['attached']))==len(inventory['attached']) and
         isinstance(independently_known_source,str) and 0<len(independently_known_source)<=120,
         'complete fresh case inventory required')
    return verifier.verify('inventory',envelope,dict(scope=scope.values(),case=verified_case,
                           authority=independently_known_source,inventorySha256=digest(inventory),
                           observedAt=source_observed_at,complete=True))
