"""Synthetic only, no credentials, filesystem claims or municipal calls."""
import copy
import unittest

import infrastructure_followup as f
from test_approved_report import fixture


class Ports:
    def __init__(self):
        manifest, _, _ = fixture(count=1, category='1145')
        manifest['report']['plate'] = '1234567'
        self.parent = dict(schemaVersion=1, state='complete', municipalCreateAccepted=True,
                           photosAttached=True, noReplay=True, manifest=manifest,
                           case=dict(CaseIdInCRM='00000000-0000-0000-0000-000000000000',
                                     WebCaseIdInCRM='synthetic-parent'))
        self.revision = 'a' * 40
        self.manifest = copy.deepcopy(manifest)
        self.manifest['report'].update(reportId='synthetic-bollards', subjectCode='1280',
                                       text='Synthetic infrastructure wording.')
        del self.manifest['report']['plate']
        self.link = dict(parentRevision=self.revision, parentWebCase='synthetic-parent',
                         purpose='install_bollards', authorityReference='synthetic-authenticated-message')
        self.events, self.records, self.slots = [], [], set()
        self.saves, self.fail_save, self.fail_create, self.fail_attach = 0, 0, False, False
        self.reads, self.change_read = 0, 0

    def read(self):
        self.reads += 1
        if self.reads == self.change_read: self.revision = 'b' * 40
        return copy.deepcopy(self.parent), self.revision

    def factory(self, sha):
        outer = self
        class Claim:
            created = False
            def save(self, record):
                if not self.created:
                    if sha in outer.slots: raise ValueError('held')
                    outer.slots.add(sha); self.created = True
                outer.saves += 1
                outer.events.append('save:' + record['state'])
                outer.records.append(copy.deepcopy(record))
                if outer.saves == outer.fail_save: raise ValueError('uncertain')
        return Claim()

    def guard(self): self.events.append('guard')
    def preflight(self, reports):
        self.events.append('preflight'); reports[0]['text'] = 'mutated copy'
    def create(self, report):
        self.events.append('create')
        if self.fail_create: raise ValueError('uncertain')
        return dict(CaseIdInCRM='00000000-0000-0000-0000-000000000000', WebCaseIdInCRM='synthetic-new')
    def attach(self, case, report, photo):
        self.events.append('attach')
        if self.fail_attach: raise ValueError('uncertain')
        return True
    def execute(self):
        return f.execute(self.read, self.manifest, self.link, self.factory, self, self.guard, 'synthetic-run')


class FollowupTests(unittest.TestCase):
    def test_once_without_changing_parent(self):
        p = Ports(); before = copy.deepcopy(p.parent); result = p.execute()
        self.assertEqual(p.parent, before)
        self.assertEqual(result['state'], 'complete')
        self.assertTrue(result['photosAttached'])
        self.assertLess(p.events.index('save:reserved'), p.events.index('create'))
        self.assertLess(p.events.index('save:creating'), p.events.index('create'))
        self.assertLess(p.events.index('save:attaching'), p.events.index('attach'))
        self.assertEqual(len(p.slots), 1)
        for record in p.records:
            self.assertEqual(record['kind'], 'bollard-followup')
            self.assertEqual(record['binding'], p.records[0]['binding'])
        with self.assertRaises(ValueError): p.execute()
        self.assertEqual(p.events.count('create'), 1)

    def test_each_persistence_failure_holds_no_replay(self):
        for position in range(1, 7):
            with self.subTest(position=position):
                p = Ports(); p.fail_save = position
                with self.assertRaises(ValueError): p.execute()
                count = p.events.count('create')
                p.fail_save = 0
                with self.assertRaises(ValueError): p.execute()
                self.assertEqual(p.events.count('create'), count)
                if position <= 2: self.assertEqual(count, 0)

    def test_city_uncertainty_holds(self):
        for field in ['fail_create', 'fail_attach']:
            p = Ports(); setattr(p, field, True)
            with self.assertRaises(ValueError): p.execute()
            count = p.events.count('create'); setattr(p, field, False)
            with self.assertRaises(ValueError): p.execute()
            self.assertEqual(p.events.count('create'), count)

    def test_parent_revision_change_at_every_boundary(self):
        for position in range(2, 7):
            p = Ports(); p.change_read = position
            with self.assertRaises(ValueError): p.execute()
            self.assertEqual(p.events.count('create'), 0 if position <= 5 else 1)
            self.assertNotIn('attach', p.events)

    def test_refuses_unsafe_mutations(self):
        mutations = [lambda p: p.parent.update(state='creating'),
                     lambda p: p.parent.update(photosAttached=False),
                     lambda p: p.parent.update(municipalCreateAccepted=False),
                     lambda p: p.parent.update(noReplay=False),
                     lambda p: p.parent.update(schemaVersion=2),
                     lambda p: p.parent.update(secondaryFinalizationFailed=[1]),
                     lambda p: p.link.update(purpose='enforcement'),
                     lambda p: p.link.update(parentRevision='b'*40),
                     lambda p: p.link.update(parentWebCase='other'),
                     lambda p: p.link.update(authorityReference=''),
                     lambda p: p.manifest['report'].update(plate='1234567'),
                     lambda p: p.manifest['report'].update(subjectCode='1145'),
                     lambda p: p.manifest['report'].update(coordinateX=220001),
                     lambda p: p.manifest['report'].update(houseNumber='2'),
                     lambda p: p.manifest['originals'][0].update(sha256='b'*64),
                     lambda p: p.manifest['report']['photos'][0].update(sha256='b'*64)]
        for index, mutate in enumerate(mutations):
            p = Ports(); mutate(p)
            with self.subTest(index=index):
                with self.assertRaises(ValueError): p.execute()
                self.assertNotIn('preflight', p.events)
                self.assertFalse(p.slots)

    def test_new_text_and_report_id_cannot_evade_slot(self):
        p = Ports(); p.execute(); p.manifest['report'].update(reportId='other', text='Other bollards wording')
        with self.assertRaises(ValueError): p.execute()
        self.assertEqual(p.events.count('create'), 1)

    def test_port_poison_after_uncertain_save(self):
        class Port:
            calls = 0
            def save(self, record):
                self.calls += 1; raise ValueError('uncertain')
        p = Ports(); port = Port(); c = f.FollowupClaim(port, 'b'*64, p.revision, p.parent, p.link, p.manifest)
        for _ in range(2):
            with self.assertRaises(ValueError): c.save(dict(manifest=p.manifest, state='reserved'))
        self.assertEqual(port.calls, 1)


if __name__ == '__main__': unittest.main()
