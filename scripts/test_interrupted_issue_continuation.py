"""Synthetic fixtures only; no repository, browser or municipal transport."""
import copy
import unittest

from interrupted_issue_continuation import digest, establish_plan, execute

ISSUE, REVISION, PROOF = 'a'*64, 'b'*40, 'c'*64
P1, P2 = 'd'*64, 'e'*64
CASE = dict(CaseIdInCRM='synthetic-case', WebCaseIdInCRM='synthetic-web')


def claim(state='reserved', photos=('pending', 'pending')):
    report = dict(reportId='synthetic', text='Synthetic authorized caption', subjectCode='1234',
                  streetCode='', streetName='', houseNumber='', locationDescription='Synthetic place',
                  coordinateX=220000, coordinateY=630000,
                  photos=[dict(path=f'photos/approved-{i}.jpg', sha256=h) for i, h in enumerate((P1,P2), 1)])
    m = dict(schemaVersion=1, report=report, originals=[dict(path=f'originals/photo-{i}.jpg', sha256=str(i)*64) for i in (1,2)])
    r = dict(schemaVersion=1, noReplay=True, state=state, runId='synthetic-interrupted', manifest=m,
             photos=[dict(sha256=h, state=s) for h,s in zip((P1,P2),photos)])
    if state in {'created','attaching','complete'}:
        r.update(case=copy.deepcopy(CASE), municipalCreateAccepted=True, photosAttached=state=='complete')
    return dict(schemaVersion=3, noReplay=True, issue=dict(issueIdentity=ISSUE, manifestSha256=digest(m)), record=r)


class Effects:
    def __init__(self, fail_at=None): self.calls=[]; self.fail_at=fail_at
    def create(self,r):
        self.calls.append('create')
        if self.fail_at=='create': raise TimeoutError('unknown create')
        return copy.deepcopy(CASE)
    def attach(self,case,report,photo):
        assert case==CASE
        self.calls.append(photo['sha256'])
        if self.fail_at==photo['sha256']: raise TimeoutError('unknown attach')
        return True


class AttachOnly:
    def __init__(self, effects): self.attach=effects.attach


class Journal:
    def __init__(self, fail=None): self.rev=None; self.items=[]; self.fail=fail
    def save(self,issue,prior,obj):
        if issue!=ISSUE or prior!=self.rev: raise ValueError('stale CAS, already held')
        self.items.append(obj)
        self.rev=f'{len(self.items):040x}'
        return 'unverified' if obj['state']==self.fail else self.rev


class ContinuationTest(unittest.TestCase):
    def plan(self, rec, action='complete_reserved', inventory=None):
        return establish_plan(ISSUE, REVISION, rec, action=action, proved=PROOF, case_inventory=inventory)

    def execute(self, plan, rec, api, *, journal=None, inspect=None, verify=None):
        return execute(plan, rec, api=api, journal=Journal() if journal is None else journal,
                       verify=verify or (lambda p, phase: True),
                       current=inspect or (lambda issue: (REVISION, copy.deepcopy(rec))))

    def test_completes_reserved_without_changing_prior_claim(self):
        rec=claim(); old=copy.deepcopy(rec); api=Effects(); store=Journal()
        out=self.execute(self.plan(rec),rec,api,journal=store)
        self.assertEqual(old,rec); self.assertEqual(['create',P1,P2],api.calls)
        self.assertEqual(['opened','creating','created','attaching','attached','attaching','attached','complete'],
                         [x['state'] for x in store.items]); self.assertEqual('complete',out['state'])
        with self.assertRaisesRegex(ValueError,'already held'):
            self.execute(self.plan(rec),rec,api,journal=store)
        self.assertEqual(['create',P1,P2],api.calls)

    def test_missing_receipt_does_not_clear_creating(self):
        for action in ('complete_reserved','abort_reserved'):
            with self.subTest(action=action), self.assertRaisesRegex(ValueError,'possible create'):
                self.plan(claim('creating'),action)

    def test_known_case_and_exact_inventory_attach_missing_only(self):
        rec=claim('attaching',('attaching','pending')); api=Effects(); store=Journal()
        inv=dict(case=CASE,attached=[P1],proof='f'*64)
        out=self.execute(self.plan(rec,'attach_only',inv),rec,AttachOnly(api),journal=store)
        self.assertEqual([P2],api.calls); self.assertEqual([P1,P2],out['attached'])
        self.assertEqual('complete',out['state']); self.assertEqual(CASE,out['case'])

    def test_authoritative_inventory_proves_prior_uncertain_photo_absent(self):
        rec=claim('attaching',('attaching','pending')); api=Effects(); store=Journal(); phases=[]
        inv=dict(case=CASE,attached=[],proof='f'*64)
        plan=self.plan(rec,'attach_only',inv)
        self.assertEqual([P1],plan['priorUncertainProvedAbsent'])
        self.assertEqual([P1,P2],plan['missing'])
        def verifier(p, phase):
            self.assertEqual(inv,p['inventory'])
            self.assertEqual([P1],p['priorUncertainProvedAbsent'])
            phases.append(phase)
            return True
        self.execute(plan,rec,AttachOnly(api),journal=store,verify=verifier)
        self.assertEqual([P1,P2],api.calls)
        self.assertEqual(['before_reservation','before_attachment_proved_absent','before_attachment'],phases)
        self.assertEqual([P1],store.items[-1]['plan']['priorUncertainProvedAbsent'])

    def test_negative_inventory_no_longer_qualified_at_effect_leaves_photo_held(self):
        rec=claim('attaching',('attaching','pending')); api=Effects(); store=Journal()
        plan=self.plan(rec,'attach_only',dict(case=CASE,attached=[],proof='f'*64))
        with self.assertRaisesRegex(ValueError,'prerequisites unavailable'):
            self.execute(plan,rec,AttachOnly(api),journal=store,
                         verify=lambda p,phase:phase!='before_attachment_proved_absent')
        self.assertEqual([],api.calls)
        self.assertEqual('attaching',store.items[-1]['state'])
        self.assertEqual(P1,store.items[-1]['currentPhoto'])

    def test_complete_reserved_requires_explicit_effect_adapter(self):
        rec=claim(); store=Journal()
        with self.assertRaisesRegex(ValueError,'adapter incomplete'):
            self.execute(self.plan(rec),rec,None,journal=store)
        self.assertEqual([],store.items)

    def test_inventory_with_both_photos_records_completion_without_effect(self):
        rec=claim('attaching',('attached','attaching')); api=Effects(); store=Journal()
        inv=dict(case=CASE,attached=[P1,P2],proof='f'*64)
        out=self.execute(self.plan(rec,'attach_only',inv),rec,AttachOnly(api),journal=store)
        self.assertEqual([],api.calls); self.assertEqual('complete',out['state'])
        self.assertEqual(['opened','complete'],[x['state'] for x in store.items])

    def test_out_of_order_durable_photo_states_refused(self):
        rec=claim('attaching',('pending','attached'))
        with self.assertRaisesRegex(ValueError,'states out of order'):
            self.plan(rec,'attach_only',dict(case=CASE,attached=[P2],proof='f'*64))

    def test_missing_inventory_wrong_case_and_conflicting_inventory_stop(self):
        rec=claim('attaching',('attached','attaching'))
        for inv in (None, dict(case=CASE,attached=[],proof='f'*64),
                    dict(case=dict(CaseIdInCRM='another'),attached=[P1],proof='f'*64),
                    dict(case=CASE,attached=[P1,'0'*64],proof='f'*64)):
            with self.subTest(inv=inv), self.assertRaises(ValueError): self.plan(rec,'attach_only',inv)

    def test_attachment_worker_cannot_create_and_unknown_attach_holds(self):
        rec=claim('attaching',('attaching','pending')); api=Effects(fail_at=P1); store=Journal()
        plan=self.plan(rec,'attach_only',dict(case=CASE,attached=[],proof='f'*64))
        with self.assertRaisesRegex(ValueError,'must not expose create'): self.execute(plan,rec,api,journal=store)
        self.assertEqual([],store.items)
        with self.assertRaises(TimeoutError): self.execute(plan,rec,AttachOnly(api),journal=store)
        self.assertEqual('attaching',store.items[-1]['state']); self.assertEqual(P1,store.items[-1]['currentPhoto'])
        with self.assertRaisesRegex(ValueError,'already held'): self.execute(plan,rec,AttachOnly(api),journal=store)
        self.assertEqual([P1],api.calls)

    def test_no_create_when_evidence_or_cas_changes(self):
        rec=claim(); p=self.plan(rec); api=Effects(); store=Journal()
        with self.assertRaisesRegex(ValueError,'prerequisites unavailable'):
            self.execute(p,rec,api,journal=store,verify=lambda p,phase:phase!='before_create')
        self.assertEqual('creating',store.items[-1]['state']); self.assertEqual([],api.calls)
        with self.assertRaisesRegex(ValueError,'CAS not acknowledged'):
            self.execute(p,rec,api,journal=Journal(fail='creating'))
        self.assertEqual([],api.calls)
        with self.assertRaisesRegex(ValueError,'original claim moved'):
            self.execute(p,rec,api,inspect=lambda issue:('f'*40,rec))
        self.assertEqual([],api.calls)

    def test_abort_never_contacts_city_and_preserves_original(self):
        rec=claim(); old=copy.deepcopy(rec); p=self.plan(rec,'abort_reserved'); store=Journal()
        with self.assertRaisesRegex(ValueError,'must not expose municipal'): self.execute(p,rec,Effects(),journal=store)
        out=self.execute(p,rec,None,journal=store)
        self.assertEqual('aborted',out['state']); self.assertEqual(old,rec); self.assertIsNone(out['case'])

    def test_create_timeout_preserves_unknown_and_stops(self):
        rec=claim(); store=Journal(); api=Effects(fail_at='create')
        with self.assertRaises(TimeoutError): self.execute(self.plan(rec),rec,api,journal=store)
        self.assertEqual('creating',store.items[-1]['state']); self.assertEqual(['create'],api.calls)
        with self.assertRaisesRegex(ValueError,'already held'): self.execute(self.plan(rec),rec,api,journal=store)
        self.assertEqual(['create'],api.calls)

    def test_tampered_missing_set_is_not_accepted(self):
        rec=claim(); p=self.plan(rec); p['missing']=[P2]; api=Effects(); store=Journal()
        with self.assertRaisesRegex(ValueError,'plan changed'): self.execute(p,rec,api,journal=store)
        self.assertEqual([],api.calls); self.assertEqual([],store.items)
