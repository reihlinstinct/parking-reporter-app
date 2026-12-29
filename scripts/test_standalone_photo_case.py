"""Synthetic-only photo-bearing single-case contract; no workflow or connector."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from live_batch_input import InvalidBatch
from live_batch_journal import BatchJournal
from live_batch_persistence import DurableBatchJournal, seal
from standalone_photo_case import prepare_photo_case, run_photo_case


def sha(data):
    return hashlib.sha256(data).hexdigest()


class PhotoCaseContract(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.key = b'synthetic-only-journal-password'
        initial = self.root / 'initial.db'
        BatchJournal(initial).close()
        self.blob = seal(initial.read_bytes(), self.key)
        self.rev, self.saves = '0', 0
        # Original evidence and approved outbound are distinct digests on purpose:
        # the binding must keep immutable provenance separate from outbound bytes.
        self.original = b'\xff\xd8\xffsynthetic-immutable-original'
        self.selected = b'\xff\xd8\xffsynthetic-user-selected-crop'
        self.outbound = b'\xff\xd8\xffsynthetic-approved-outbound'
        self.text = 'Synthetic standalone infrastructure request near the marked synthetic point.'
        self.directory = json.dumps(dict(version=1,
            streets=[dict(StreetCode='100', StreetName='synthetic road')],
            addresses=[[31.0, 34.0, '10', 'synthetic road']])).encode()
        self.effects = []
        self.phases = []
        self.seen_modes = []

    def author(self, text=None, address=None, outbound=None):
        bytes_used = self.outbound if outbound is None else outbound
        return dict(schemaVersion=2, reports=[dict(
            text=self.text if text is None else text,
            address='synthetic road 10' if address is None else address,
            subjectCode='9000',
            photos=[dict(path='photos/outbound.jpg', sha256=sha(bytes_used))])])

    def pack(self, author, photo_bytes=None):
        path = self.root / ('synthetic-%d.zip' % len(list(self.root.glob('synthetic-*.zip'))))
        with zipfile.ZipFile(path, 'w') as z:
            z.writestr('manifest.json', json.dumps(author))
            z.writestr('addresses.json', self.directory)
            z.writestr('photos/outbound.jpg', self.outbound if photo_bytes is None else photo_bytes)
        return path, sha(path.read_bytes())

    def run_derivative(self, journal, derivative, author=None, **overrides):
        path, pin = self.pack(self.author(outbound=derivative) if author is None else author,
                              photo_bytes=derivative)
        kwargs = self.inputs(pin)
        kwargs['outbound_sha256'] = sha(derivative)
        kwargs.update(overrides)
        return run_photo_case(path, journal=journal, api=self,
                              verify_approval=self.verifier, **kwargs)

    def inputs(self, pin):
        return dict(source_commit='1'*40, private_commit='2'*40, provenance_ref='3'*40,
                    ciphertext_sha256='4'*64, zip_sha256=pin,
                    directory_sha256=sha(self.directory), category='9000',
                    topic_policy={'9000':dict(names=['synthetic'], plateRequired=False)},
                    original_sha256=sha(self.original), selected_sha256=sha(self.selected),
                    outbound_sha256=sha(self.outbound))

    def load(self):
        return self.rev, self.blob

    def save(self, expected_revision, blob):
        self.assertEqual(expected_revision, self.rev)
        self.saves += 1
        self.rev, self.blob = str(self.saves), blob
        return self.rev

    def journal(self, name):
        journal = DurableBatchJournal(self.root / name, self, self.key)
        self.addCleanup(journal.close)
        return journal

    def state(self, name, report_id):
        return self.journal(name).state(report_id)

    def verifier(self, exact, phase):
        self.phases.append(phase)
        self.seen_modes.append(exact.admission_mode)
        return exact.commitment()

    def run_case(self, journal, author=None, verifier=None, photo_bytes=None, **overrides):
        path, pin = self.pack(self.author() if author is None else author, photo_bytes)
        kwargs = self.inputs(pin)
        kwargs.update(overrides)
        return run_photo_case(path, journal=journal, api=self,
                              verify_approval=verifier or self.verifier, **kwargs)

    def preflight(self, reports):
        self.assertEqual(1, len(reports))

    def create(self, report):
        self.effects.append('create')
        return {'WebCaseIdInCRM':'synthetic-receipt'}

    def attach(self, case, report, photo):
        self.assertRegex(photo['sha256'], '^[0-9a-f]{64}$')
        self.attached_content = photo.get('content')
        self.effects.append('attach')
        return True

    def test_fresh_single_case_one_create_one_verified_attach(self):
        captured = {}
        def binding_check(exact, phase):
            captured.update(original=exact.original_sha256, selected=exact.selected_sha256,
                            outbound=exact.outbound_sha256, mode=exact.admission_mode)
            return self.verifier(exact, phase)
        self.assertEqual('complete', self.run_case(self.journal('first.db'), verifier=binding_check))
        self.assertEqual((sha(self.original), sha(self.selected), sha(self.outbound)),
                         (captured['original'], captured['selected'], captured['outbound']))
        self.assertEqual(3, len({captured['original'], captured['selected'], captured['outbound']}))
        self.assertEqual(['create','attach'], self.effects)
        self.assertEqual(['admission','before_create'], self.phases)
        self.assertEqual(['fresh','fresh'], self.seen_modes)
        with self.assertRaises(InvalidBatch):
            self.run_case(self.journal('fresh-replay.db'))
        self.assertEqual(['create','attach'], self.effects)

    def test_reuse_admission_for_distinct_issue_only_with_history(self):
        self.assertEqual('complete', self.run_case(self.journal('first.db')))
        distinct = self.author(text=self.text + ' Distinct synthetic issue.',
                               address='synthetic road 11')
        self.directory_bak = self.directory
        self.directory = json.dumps(dict(version=1,
            streets=[dict(StreetCode='100', StreetName='synthetic road')],
            addresses=[[31.0, 34.0, '10', 'synthetic road'], [31.0, 34.0001, '11', 'synthetic road']])).encode()
        try:
            self.assertEqual('complete', self.run_case(self.journal('second.db'), author=distinct))
        finally:
            self.directory = self.directory_bak
        self.assertEqual(['fresh','fresh','reuse','reuse'], self.seen_modes)
        self.assertEqual(['create','attach','create','attach'], self.effects)

    def test_same_logical_issue_no_replay_despite_new_report_identity_and_text(self):
        self.assertEqual('complete', self.run_case(self.journal('first.db')))
        incidental = self.author(text=self.text + ' Incidental rewording.')
        with self.assertRaisesRegex(InvalidBatch, 'logical issue already reserved'):
            self.run_case(self.journal('second.db'), author=incidental)
        self.assertEqual(['create','attach'], self.effects)

    def test_mutation_refusals_before_any_effect(self):
        # original/provenance digests live only inside the verifier-authenticated
        # commitment, so local refusal applies to package-checkable bindings.
        for i, overrides in enumerate((dict(outbound_sha256='5'*64), dict(zip_sha256='6'*64))):
            with self.subTest(overrides=overrides), self.assertRaises(InvalidBatch):
                self.run_case(self.journal('bad%d.db' % i), **overrides)
        # Outbound bytes not matching the approved digest are refused by intake.
        with self.assertRaises(InvalidBatch):
            self.run_case(self.journal('bad-bytes.db'), photo_bytes=self.original)
        self.assertEqual(([],0),(self.effects,self.saves))

    def test_topic_policy_accepts_the_shared_v2_rule_schema(self):
        # The V2 derive path reads photoOptional off the trusted rule (#1073);
        # this path must accept the same rule shape instead of refusing a
        # policy the rest of the pipeline considers valid.
        policy = {'9000': dict(names=['synthetic'], plateRequired=False, photoOptional=True)}
        self.assertEqual('complete',
                         self.run_case(self.journal('policy-ok.db'), topic_policy=policy))
        self.assertEqual(['create', 'attach'], self.effects)

    def test_topic_policy_refusals_before_any_effect(self):
        cases = (
            ('unknown rule key', dict(names=['synthetic'], plateRequired=False, photoNote=True)),
            ('photoOptional not bool', dict(names=['synthetic'], plateRequired=False, photoOptional='yes')),
            ('plate required', dict(names=['synthetic'], plateRequired=True)),
            ('names not a list', dict(names='synthetic', plateRequired=False)),
        )
        for i, (label, rule) in enumerate(cases):
            with self.subTest(label), self.assertRaises(InvalidBatch):
                self.run_case(self.journal('policy-bad%d.db' % i), topic_policy={'9000': rule})
        # A whole policy map is refused: this path takes one trusted topic only.
        with self.assertRaises(InvalidBatch):
            self.run_case(self.journal('policy-two.db'),
                          topic_policy={'9000': dict(names=['synthetic'], plateRequired=False),
                                        '9001': dict(names=['synthetic other'], plateRequired=False)})
        self.assertEqual(([], 0), (self.effects, self.saves))

    def test_connector_consumes_admission_verified_bytes_not_reopened_file(self):
        journal = self.journal('first.db')
        port = self
        captured = {}
        class Api:
            def preflight(self, reports): port.preflight(reports)
            def create(self, report):
                # Replacing the package file after admission must not change
                # what the connector attaches.
                path, _ = port.pack(port.author(), photo_bytes=b'\xff\xd8\xffswapped')
                import os
                os.replace(path, port._active_zip)
                return port.create(report)
            def attach(self, case, report, photo):
                return port.attach(case, report, photo)
        path, pin = self.pack(self.author())
        self._active_zip = path
        intake_bytes = Path(path).read_bytes()
        import io, zipfile
        with zipfile.ZipFile(io.BytesIO(intake_bytes)) as z:
            expected = z.read('photos/outbound.jpg')
        result = run_photo_case(path, journal=journal, api=Api(),
                                verify_approval=self.verifier, **self.inputs(pin))
        self.assertEqual('complete', result)
        # The receiving connector got the actual admission-verified payload
        # (identical object), not a descriptor it would resolve again.
        self.assertEqual(expected, self.attached_content)
        self.assertEqual(sha(expected), sha(self.attached_content))
        self.assertEqual(['create','attach'], self.effects)

    def test_precommitted_verifier_rejects_mutated_bindings(self):
        path, pin = self.pack(self.author())
        manifest, report, fixed = prepare_photo_case(path, **self.inputs(pin))
        from standalone_photo_case import ExactPhotoBinding
        good = ExactPhotoBinding(admission_mode='fresh', **fixed)
        expected_commitment = good.commitment()
        def precommitted(exact, phase):
            if exact.commitment() != expected_commitment:
                raise InvalidBatch('binding mismatch')
            return expected_commitment
        journal = self.journal('first.db')
        self.assertEqual('complete', run_photo_case(path, journal=journal, api=self,
                                                    verify_approval=precommitted, **self.inputs(pin)))
        # Any mutation of the signed binding is refused by the precommitted
        # verifier before any effect, at both check phases.
        for field in ('original_sha256','selected_sha256','outbound_sha256','provenance_ref',
                      'zip_sha256','logical_issue_sha256','text_sha256','policy_sha256'):
            mutated = dict(self.inputs(pin))
            key = field if field in mutated else None
            if key is None:
                continue
            mutated[key] = '7'*64 if field.endswith('sha256') else '7'*40
            with self.subTest(field=field), self.assertRaises(InvalidBatch):
                self.run_case(self.journal('mut-'+field+'.db'), verifier=precommitted, **{
                    k:v for k,v in mutated.items() if k not in ('zip_sha256',)})
        self.assertEqual(['create','attach'], self.effects)

    def test_two_approved_derivatives_same_original_same_issue_refused(self):
        derivative_b = b'\xff\xd8\xffsynthetic-second-approved-derivative'
        self.assertEqual('complete', self.run_derivative(self.journal('first.db'), self.outbound))
        self.assertEqual(['fresh','fresh'], self.seen_modes)
        # Same original, same place, different approved derivative bytes: the
        # logical issue is identical, so the second filing is refused.
        reworded = self.author(text=self.text + ' New wording.', outbound=derivative_b)
        with self.assertRaisesRegex(InvalidBatch, 'logical issue already reserved'):
            self.run_derivative(self.journal('second.db'), derivative_b, author=reworded)
        self.assertEqual(['create','attach'], self.effects)

    def test_distinct_issue_with_new_derivative_admitted_by_original(self):
        derivative_b = b'\xff\xd8\xffsynthetic-second-approved-derivative'
        self.assertEqual('complete', self.run_derivative(self.journal('first.db'), self.outbound))
        distinct = self.author(text=self.text + ' Distinct synthetic issue.',
                               address='synthetic road 11', outbound=derivative_b)
        keep = self.directory
        self.directory = json.dumps(dict(version=1,
            streets=[dict(StreetCode='100', StreetName='synthetic road')],
            addresses=[[31.0, 34.0, '10', 'synthetic road'], [31.0, 34.0001, '11', 'synthetic road']])).encode()
        try:
            # Admission rests on the original's completed provenance, not on the
            # never-before-seen derivative B bytes.
            self.assertEqual('complete', self.run_derivative(self.journal('second.db'), derivative_b, author=distinct))
        finally:
            self.directory = keep
        self.assertEqual(['fresh','fresh','reuse','reuse'], self.seen_modes)
        self.assertEqual(['create','attach','create','attach'], self.effects)

    def test_issue_identity_stable_across_directory_reexport(self):
        self.assertEqual('complete', self.run_case(self.journal('first.db')))
        # Same coordinates, differently serialized directory: new package and
        # directory digests, but the same logical issue must still refuse.
        reexported = json.dumps(json.loads(self.directory), sort_keys=True, separators=(', ', ': ')).encode()
        self.directory, keep = reexported, self.directory
        try:
            reworded = self.author(text=self.text + ' Incidental rewording after re-export.')
            with self.assertRaisesRegex(InvalidBatch, 'logical issue already reserved'):
                self.run_case(self.journal('second.db'), author=reworded)
        finally:
            self.directory = keep

    def test_pending_reuse_record_refuses_next_admission_atomically(self):
        derivative_b = b'\xff\xd8\xffsynthetic-second-approved-derivative'
        derivative_c = b'\xff\xd8\xffsynthetic-third-approved-derivative'
        self.assertEqual('complete', self.run_derivative(self.journal('first.db'), self.outbound))
        # Start a distinct-issue reuse with derivative B, fail its attachment:
        # a pending reuse_admissions row for the original now exists.
        journal = self.journal('second.db')
        port = self
        class Api:
            def preflight(self, reports): port.preflight(reports)
            def create(self, report): return port.create(report)
            def attach(self, case, report, photo): return False
        keep = self.directory
        self.directory = json.dumps(dict(version=1,
            streets=[dict(StreetCode='100', StreetName='synthetic road')],
            addresses=[[31.0, 34.0, '10', 'synthetic road'], [31.0, 34.0001, '11', 'synthetic road'],
                       [31.0, 34.0002, '12', 'synthetic road']])).encode()
        try:
            distinct = self.author(text=self.text + ' Distinct B.', address='synthetic road 11',
                                   outbound=derivative_b)
            path, pin = self.pack(distinct, photo_bytes=derivative_b)
            inputs = self.inputs(pin); inputs['outbound_sha256'] = sha(derivative_b)
            with self.assertRaises(InvalidBatch):
                run_photo_case(path, journal=journal, api=Api(),
                               verify_approval=self.verifier, **inputs)
            # A third distinct issue with derivative C is refused while the
            # original has that pending reuse record; no new external case.
            third = self.author(text=self.text + ' Distinct C.', address='synthetic road 12',
                                outbound=derivative_c)
            with self.assertRaisesRegex(InvalidBatch, 'in flight'):
                self.run_derivative(self.journal('third.db'), derivative_c, author=third)
        finally:
            self.directory = keep
        self.assertEqual(2, self.effects.count('create'))

    def test_pending_same_photo_case_refused_until_reconciled(self):
        journal = self.journal('first.db')
        port = self
        class Api:
            def preflight(self, reports): port.preflight(reports)
            def create(self, report): return port.create(report)
            def attach(self, case, report, photo): return False
        path, pin = self.pack(self.author())
        with self.assertRaises(InvalidBatch):
            run_photo_case(path, journal=journal, api=Api(),
                           verify_approval=self.verifier, **self.inputs(pin))
        with self.assertRaisesRegex(InvalidBatch, 'in flight'):
            self.run_case(self.journal('second.db'))
        self.assertEqual(1, self.effects.count('create'))

    def test_inactive_without_verifier(self):
        path, pin = self.pack(self.author())
        with self.assertRaisesRegex(InvalidBatch, 'inactive'):
            run_photo_case(path, journal=self.journal('inactive.db'), api=self, **self.inputs(pin))
        self.assertEqual(([],0),(self.effects,self.saves))

    def test_attachment_failure_holds_attaching_without_replay(self):
        journal = self.journal('first.db')
        port = self
        class Api:
            def preflight(self, reports): port.preflight(reports)
            def create(self, report): return port.create(report)
            def attach(self, case, report, photo): return False
        path, pin = self.pack(self.author())
        with self.assertRaises(InvalidBatch):
            run_photo_case(path, journal=journal, api=Api(),
                           verify_approval=self.verifier, **self.inputs(pin))
        manifest, report, _ = prepare_photo_case(path, **self.inputs(pin))
        self.assertEqual('attaching', self.state('reopen.db', report['reportId']))
        with self.assertRaises(InvalidBatch):
            self.run_case(self.journal('fresh-replay.db'))
        self.assertEqual(1, self.effects.count('create'))


if __name__ == '__main__':
    unittest.main()
