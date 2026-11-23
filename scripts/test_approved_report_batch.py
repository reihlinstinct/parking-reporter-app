import copy, hashlib, io, json, sys, tempfile, unittest, zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import approved_report_batch as b

H = lambda data: hashlib.sha256(data).hexdigest()


def case(index, category, photos, png_first=False):
    originals = [(b'\x89PNG\r\n\x1a\nraw-' if png_first and i == 0 else b'\xff\xd8orig-') + f'{index}-{i}'.encode()
                 for i in range(photos)]
    outgoing = [b'\xff\xd8out-' + f'{index}-{i}'.encode() for i in range(photos)]
    ext = lambda i: 'png' if png_first and i == 0 else 'jpg'
    report = dict(reportId=f'case{index}', text=f'Synthetic approved wording {index}.', subjectCode=category,
                  streetCode='', streetName='', houseNumber='', locationDescription=f'Synthetic place {index}',
                  coordinateX=220000 + index, coordinateY=630000, photos=[
                      dict(path=f'photos/approved-{i+1}.jpg', sha256=H(p)) for i, p in enumerate(outgoing)])
    manifest = dict(schemaVersion=1, report=report, originals=[
        dict(path=f'originals/photo-{i+1}.{ext(i)}', sha256=H(o)) for i, o in enumerate(originals)])
    raw = json.dumps(manifest).encode()
    entries = {'trial.json': raw}
    entries.update({m['path']: d for m, d in zip(manifest['originals'], originals)})
    entries.update({m['path']: d for m, d in zip(report['photos'], outgoing)})
    pin = dict(trialSha256=H(raw), originalSha256=H(originals[0]), outgoingSha256=H(outgoing[0]))
    return manifest, pin, entries


def package(cases, tamper=None, groups=None, version=None):
    entries = {}
    head = dict(schemaVersion=version if version is not None else (2 if groups is not None else 1),
                cases=[pin for _, pin, _ in cases])
    if groups is not None:
        head['sharedOriginals'] = groups
    entries['manifest.json'] = json.dumps(head).encode()
    for i, (_, _, files) in enumerate(cases):
        for name, data in files.items():
            entries[f'cases/{i:03d}/{name}'] = data
    if tamper: tamper(entries)
    directory = tempfile.mkdtemp(); path = Path(directory) / 'batch.zip'
    with zipfile.ZipFile(path, 'w') as archive:
        for name, data in entries.items(): archive.writestr(name, data)
    return path


def three():
    return [case(1, '1280', 2), case(2, '1072', 1, png_first=True), case(3, '5164', 3)]


class Ports:
    def __init__(self, fail_create_at=0, fail_attach_at=0, reconcile_fail=False):
        self.events, self.saved = [], {}
        self.creates = self.attaches = 0
        self.fail_create_at, self.fail_attach_at, self.reconcile_fail = fail_create_at, fail_attach_at, reconcile_fail

    def claim(self, identity):
        outer = self
        class Claim:
            def save(self, record):
                outer.events.append(('save', identity, record['state']))
                outer.saved.setdefault(identity, []).append(copy.deepcopy(record))
        return Claim()

    def reconcile(self, trials):
        self.events.append(('reconcile', len(trials)))
        if self.reconcile_fail: raise ValueError('history held')

    def guard(self):
        self.events.append(('guard',))

    def preflight(self, reports):
        self.events.append(('preflight', [r['reportId'] for r in reports]))

    def create(self, report):
        self.creates += 1
        self.events.append(('create', report['reportId'], report['subjectCode']))
        if self.creates == self.fail_create_at: raise ValueError('create uncertain')
        return dict(CaseIdInCRM='0' * 8 + f'-{self.creates}', WebCaseIdInCRM=f'web{self.creates}')

    def attach(self, case, report, photo):
        self.attaches += 1
        self.events.append(('attach', report['reportId'], photo['path'], case['WebCaseIdInCRM']))
        if self.attaches == self.fail_attach_at: raise ValueError('attach uncertain')
        return True


def manifests():
    return [c[0] for c in three()]


SHARED_ORIGINAL = b'\xff\xd8orig-SHARED-one-frame-two-vehicles'
SHARED_SHA = H(SHARED_ORIGINAL)
SHARED_OUTGOING = b'\xff\xd8out-SHARED-one-approved-sanitized-frame'
SHARED_OUT_SHA = H(SHARED_OUTGOING)


def shared_case(index, extra_photos=0, shared_outgoing=False):
    """A case whose LEADING original is the shared untouched photo; any extras are its own."""
    originals = [SHARED_ORIGINAL] + [b'\xff\xd8orig-own-%d-%d' % (index, i) for i in range(1, extra_photos + 1)]
    outgoing = ([SHARED_OUTGOING] if shared_outgoing else [b'\xff\xd8out-shared-%d-0' % index])
    outgoing += [b'\xff\xd8out-shared-%d-%d' % (index, i) for i in range(1, extra_photos + 1)]
    report = dict(reportId=f'shared{index}', text=f'Synthetic approved wording for vehicle {index}.',
                  subjectCode='1145', streetCode='', streetName='', houseNumber='',
                  locationDescription=f'Synthetic place {index}', coordinateX=220000 + index,
                  coordinateY=630000, plate=f'12-345-6{index}', plateClass='regular',
                  photos=[dict(path=f'photos/approved-{i+1}.jpg', sha256=H(p))
                          for i, p in enumerate(outgoing)])
    manifest = dict(schemaVersion=1, report=report,
                    originals=[dict(path=f'originals/photo-{i+1}.jpg', sha256=H(o))
                               for i, o in enumerate(originals)])
    raw = json.dumps(manifest).encode()
    entries = {'trial.json': raw}
    entries.update({m['path']: d for m, d in zip(manifest['originals'], originals)})
    entries.update({m['path']: d for m, d in zip(report['photos'], outgoing)})
    pin = dict(trialSha256=H(raw), originalSha256=H(originals[0]), outgoingSha256=H(outgoing[0]))
    return manifest, pin, entries


def shared_batch():
    """Two vehicles in one untouched frame (declared group) plus one ordinary unshared case."""
    return [shared_case(1), shared_case(2), case(3, '5164', 1)]


def shared_outgoing_batch():
    """The real user case: one approved sanitized JPEG of the shared frame, two vehicles."""
    return [shared_case(1, shared_outgoing=True), shared_case(2, shared_outgoing=True),
            case(3, '5164', 1)]


def shared_groups(outgoing=False):
    group = dict(originalSha256=SHARED_SHA, cases=[0, 1])
    if outgoing:
        group['outgoingSha256'] = SHARED_OUT_SHA
    return [group]


class BatchTests(unittest.TestCase):
    def run_batch(self, ports, items=None):
        results = []
        try:
            b.run_batch(items or manifests(), api=ports, claim_factory=ports.claim, reconcile=ports.reconcile,
                        guard=ports.guard, run_id='synthetic-run', results=results)
            error = None
        except ValueError as exc:
            error = exc
        return results, error

    def test_package_validates_mixed_categories_multiphoto_png_and_blank_house(self):
        loaded, outgoing, trials, oids, groups = b.validate_batch_package(package(three()))
        self.assertIsNone(groups)  # no declarations: the unchanged unshared batch
        self.assertEqual([m['report']['subjectCode'] for m in loaded], ['1280', '1072', '5164'])
        self.assertEqual(len(trials), 6)  # one identity pair per photo
        self.assertEqual(len(oids), 12)   # every original and every outgoing blob
        self.assertTrue(loaded[1]['originals'][0]['path'].endswith('.png'))

    def test_history_check_identity_contract_matches_the_existing_reconcile_inputs(self):
        _, _, trials, oids, _ = b.validate_batch_package(package(three()))
        wanted = {t[k] for t in trials for k in ('originalSha256', 'outgoingSha256')}
        self.assertEqual(set(oids), wanted)  # exactly what approved_batch_history.reconcile requires
        self.assertTrue(all(len(v) == 40 for v in oids.values()))

    def test_worker_accepts_only_the_two_exact_batch_confirmations(self):
        import approved_batch_worker as w
        from datetime import datetime, timezone, timedelta
        now = datetime(2026, 11, 21, 16, tzinfo=timezone.utc)
        env = dict(GITHUB_REPOSITORY=w.REPOSITORY, GITHUB_REPOSITORY_ID=w.REPOSITORY_ID, GITHUB_ACTOR_ID=w.OWNER_ID,
                   GITHUB_TRIGGERING_ACTOR='reihlinstinct', GITHUB_REF='refs/heads/main',
                   GITHUB_EVENT_NAME='workflow_dispatch', GITHUB_RUN_ATTEMPT='1', GITHUB_SHA='a' * 40,
                   TRIAL_OTHER_WRITERS_FENCED='CONFIRMED', SUBMISSION_EXPIRES_AT=(now + timedelta(hours=1)).isoformat(),
                   BATCH_PRIVATE_REF='b' * 40, BATCH_PRIVATE_PATH='batches/synthetic/input.zip.enc',
                   BATCH_APPROVED_OUTER_SHA256='c' * 64)
        for confirm in ('FILE_APPROVED_BATCH_ONCE', 'FILE_APPROVED_REPORT_BATCH_ONCE'):
            w.pin_inputs(dict(env, BATCH_CONFIRM=confirm), now)
        for confirm in ('', 'FILE_APPROVED_REPORT_ONCE', 'FILE_APPROVED_REPORT_BATCH_ONCE ', 'file_approved_report_batch_once'):
            with self.assertRaises(ValueError): w.pin_inputs(dict(env, BATCH_CONFIRM=confirm), now)

    def test_package_tampering_refuses(self):
        for tamper in [lambda e: e.update({'cases/000/extra.jpg': b'x'}),
                       lambda e: e.update({'cases/009/trial.json': b'x'}),
                       lambda e: e.update({'../x': b'x'}),
                       lambda e: e.update({'cases/002/photos/approved-1.jpg': b'\xff\xd8changed'}),
                       lambda e: e.pop('cases/001/originals/photo-1.png')]:
            with self.assertRaises(ValueError): b.validate_batch_package(package(three(), tamper))

    def test_duplicate_report_ids_or_photos_across_cases_refuse(self):
        dup_id = three(); m = dup_id[1][0]; m['report']['reportId'] = 'case1'
        with self.assertRaises(ValueError): b.check_batch([c[0] for c in dup_id])
        shared = [case(1, '1280', 1), case(1, '1280', 1)]
        shared[1][0]['report']['reportId'] = 'other'
        with self.assertRaises(ValueError): b.check_batch([c[0] for c in shared])
        unsafe = three(); unsafe[0][0]['report']['reportId'] = '../x'
        with self.assertRaises(ValueError): b.check_batch([c[0] for c in unsafe])

    def test_every_original_of_every_case_reserved_before_first_create(self):
        ports = Ports(); results, error = self.run_batch(ports)
        self.assertIsNone(error); self.assertEqual(len(results), 3)
        first_create = next(i for i, e in enumerate(ports.events) if e[0] == 'create')
        before = [e for e in ports.events[:first_create] if e[0] == 'save']
        self.assertEqual([e[2] for e in before][:6], ['reserved'] * 6)  # 2+1+3 claims reserved, no municipal effect yet
        self.assertEqual(len(before), 7)  # then only case1 'creating' intent precedes its create
        self.assertEqual(len(ports.saved), 6)
        self.assertEqual([e[0] for e in ports.events[:first_create] if e[0] != 'save'][:4],
                         ['guard', 'reconcile', 'guard', 'preflight'])
        creates = [e for e in ports.events if e[0] == 'create']
        self.assertEqual([c[1:] for c in creates], [('case1', '1280'), ('case2', '1072'), ('case3', '5164')])
        attaches = [e for e in ports.events if e[0] == 'attach']
        self.assertEqual([(a[1], a[2]) for a in attaches], [
            ('case1', 'photos/approved-1.jpg'), ('case1', 'photos/approved-2.jpg'), ('case2', 'photos/approved-1.jpg'),
            ('case3', 'photos/approved-1.jpg'), ('case3', 'photos/approved-2.jpg'), ('case3', 'photos/approved-3.jpg')])
        # each case's photos use the case reference created for THAT case
        self.assertEqual({(a[1], a[3]) for a in attaches}, {('case1', 'web1'), ('case2', 'web2'), ('case3', 'web3')})
        self.assertTrue(all(r['state'] == 'complete' for r in results))

    def test_history_hold_or_preflight_refusal_creates_nothing(self):
        ports = Ports(reconcile_fail=True); results, error = self.run_batch(ports)
        self.assertIsNotNone(error); self.assertEqual(results, [])
        self.assertFalse(any(e[0] in ('save', 'create', 'attach') for e in ports.events))

    def test_create_uncertainty_stops_whole_batch_keeping_completed_receipts(self):
        ports = Ports(fail_create_at=2); results, error = self.run_batch(ports)
        self.assertIsNotNone(error)
        self.assertEqual([r['report']['reportId'] if 'report' in r else r['manifest']['report']['reportId'] for r in results], ['case1'])
        self.assertEqual(ports.creates, 2)  # case3 is never contacted, case2 never repeated
        self.assertEqual(ports.attaches, 2)
        case2_primary = ports.saved[manifests()[1]['originals'][0]['sha256']]
        self.assertEqual(case2_primary[-1]['state'], 'creating')

    def test_attach_uncertainty_stops_without_retry_or_next_case(self):
        ports = Ports(fail_attach_at=2); results, error = self.run_batch(ports)
        self.assertIsNotNone(error); self.assertEqual(results, [])
        self.assertEqual(ports.creates, 1); self.assertEqual(ports.attaches, 2)
        primary = ports.saved[manifests()[0]['originals'][0]['sha256']][-1]
        self.assertEqual(primary['state'], 'attaching')
        self.assertTrue(primary['municipalCreateAccepted'])
        self.assertEqual(primary['photos'][0]['state'], 'attached')
        self.assertEqual(primary['photos'][1]['state'], 'attaching')

    def test_mutation_by_port_or_guard_is_refused(self):
        ports = Ports(); items = manifests()
        def mutate(reports): reports[0]['text'] = 'changed by port'
        ports.preflight = lambda reports: mutate(reports)
        results, error = self.run_batch(ports, items)  # copies protect the approved input
        self.assertIsNone(error)
        self.assertEqual([m['report']['text'] for m in items][0], 'Synthetic approved wording 1.')
        ports2 = Ports(); items2 = manifests()
        calls = []
        def refuse():
            calls.append(1)
            if len(calls) == 6: raise ValueError('route or source guard refused')
        ports2.guard = refuse
        results, error = self.run_batch(ports2, items2)
        self.assertIsNotNone(error); self.assertEqual(ports2.creates, 0)

    def test_stage_photos_uses_only_validated_ids_and_fixed_names(self):
        loaded, outgoing, _, _, _ = b.validate_batch_package(package(three()))
        root = Path(tempfile.mkdtemp()); root.chmod(0o700)
        b.stage_photos(root, loaded, outgoing)
        self.assertEqual(sorted(p.relative_to(root).as_posix() for p in root.rglob('*.jpg')), [
            'reports/case1/photos/approved-1.jpg', 'reports/case1/photos/approved-2.jpg',
            'reports/case2/photos/approved-1.jpg', 'reports/case3/photos/approved-1.jpg',
            'reports/case3/photos/approved-2.jpg', 'reports/case3/photos/approved-3.jpg'])
        with self.assertRaises(Exception): b.stage_photos(root, loaded, outgoing)  # never overwrite


class SharedOriginalTests(unittest.TestCase):
    """Distinct vehicles in ONE untouched original: one aggregate claim, each case independent."""

    def run_shared(self, ports, items=None, groups=None):
        results = []
        try:
            b.run_batch(items if items is not None else [c[0] for c in shared_batch()],
                        api=ports, claim_factory=ports.claim, reconcile=ports.reconcile,
                        guard=ports.guard, run_id='synthetic-run', results=results,
                        groups=shared_groups() if groups is None else groups)
            error = None
        except ValueError as exc:
            error = exc
        return results, error

    def test_package_round_trip_returns_validated_groups(self):
        loaded, _, trials, oids, groups = b.validate_batch_package(
            package(shared_batch(), groups=shared_groups()))
        self.assertEqual(groups, shared_groups())
        self.assertEqual([m['originals'][0]['sha256'] for m in loaded[:2]], [SHARED_SHA] * 2)
        # History contract: the shared original appears once per case pair, the identity SET
        # still matches the blob ids exactly, so the read-only reconcile needs no relaxation.
        shared_trials = [t for t in trials if t['originalSha256'] == SHARED_SHA]
        self.assertEqual(len(shared_trials), 2)
        self.assertNotEqual(shared_trials[0]['outgoingSha256'], shared_trials[1]['outgoingSha256'])
        wanted = {t[k] for t in trials for k in ('originalSha256', 'outgoingSha256')}
        self.assertEqual(set(oids), wanted)

    def test_undeclared_shared_original_is_still_refused_everywhere(self):
        with self.assertRaises(ValueError):  # package validator
            b.validate_batch_package(package(shared_batch()))
        with self.assertRaises(ValueError):  # direct rule, no groups
            b.check_batch([c[0] for c in shared_batch()])
        with self.assertRaises(ValueError):  # explicit empty declarations change nothing
            b.check_batch([c[0] for c in shared_batch()], [])
        ports = Ports()
        _, error = self.run_shared(ports, groups=[])
        self.assertIsNotNone(error)
        self.assertFalse(any(e[0] in ('save', 'create', 'attach') for e in ports.events))

    def test_group_declaration_misuse_refused(self):
        items = [c[0] for c in shared_batch()]
        bad_groups = [
            [dict(originalSha256=SHARED_SHA, cases=[0])],            # one case is not a group
            [dict(originalSha256=SHARED_SHA, cases=[0, 0])],         # duplicate index
            [dict(originalSha256=SHARED_SHA, cases=[1, 0])],         # unsorted
            [dict(originalSha256=SHARED_SHA, cases=[0, 3])],         # index out of range
            [dict(originalSha256=SHARED_SHA, cases=[0, 1, 2])],      # case 2 leads with its own
            [dict(originalSha256='0' * 64, cases=[0, 1])],           # not their leading original
            [dict(originalSha256=SHARED_SHA, cases=[0, 1]),          # one original, two groups
             dict(originalSha256=SHARED_SHA, cases=[2, 3])],
            [dict(originalSha256=SHARED_SHA, cases=[0, 1]),          # one case, two groups
             dict(originalSha256=H(b'\xff\xd8orig-own-3-1'), cases=[1, 2])],
            [dict(originalSha256=SHARED_SHA, cases=['0', 1])],       # non-integer index
            [dict(originalSha256=SHARED_SHA, cases=[0, 1],           # declared shared outgoing
                  outgoingSha256='f' * 64)],                         # that nobody carries
            [dict(originalSha256=SHARED_SHA, cases=[0, 1],           # shared outgoing carried by
                  outgoingSha256=H(b'\xff\xd8out-shared-1-0'))],     # only one member
        ]
        for groups in bad_groups:
            with self.subTest(groups=groups), self.assertRaises(ValueError):
                b.check_batch(items, groups)

    def test_shared_group_requires_distinct_nonempty_plates(self):
        items = [c[0] for c in shared_batch()]
        same = copy.deepcopy(items)
        same[1]['report']['plate'] = same[0]['report']['plate']  # same vehicle twice: refused
        with self.assertRaises(ValueError):
            b.check_batch(same, shared_groups())
        formatted = copy.deepcopy(items)  # separator formatting must not hide the duplicate
        formatted[1]['report']['plate'] = formatted[0]['report']['plate'].replace('-', '')
        with self.assertRaises(ValueError):
            b.check_batch(formatted, shared_groups())
        for missing in (None, ''):
            broken = copy.deepcopy(items)
            broken[1]['report']['plate'] = missing
            with self.assertRaises(ValueError):
                b.check_batch(broken, shared_groups())
        dropped = copy.deepcopy(items)
        del dropped[0]['report']['plate']
        with self.assertRaises(ValueError):
            b.check_batch(dropped, shared_groups())

    def test_shared_original_outside_the_declaration_refused(self):
        items = [c[0] for c in shared_batch()]
        # Undeclared third case also leading with the shared original.
        trespasser = shared_case(9)[0]
        with self.assertRaises(ValueError):
            b.check_batch(items + [trespasser], shared_groups())
        # Shared bytes as a NON-LEADING original of another case.
        sneaky = case(4, '1280', 2)[0]
        sneaky['originals'][1]['sha256'] = SHARED_SHA
        with self.assertRaises(ValueError):
            b.check_batch([items[0], items[1], sneaky], shared_groups())
        # Shared bytes as ANY outgoing photo.
        outgoing_sneaky = case(5, '1280', 1)[0]
        outgoing_sneaky['report']['photos'][0]['sha256'] = SHARED_SHA
        with self.assertRaises(ValueError):
            b.check_batch([items[0], items[1], outgoing_sneaky], shared_groups())
        # A grouped case whose OWN outgoing equals the shared original.
        own = shared_case(7)[0]
        own['report']['photos'][0]['sha256'] = SHARED_SHA
        with self.assertRaises(ValueError):
            b.check_batch([own, items[1]], shared_groups())

    def test_shared_outgoing_round_trip_and_run(self):
        loaded, _, trials, oids, groups = b.validate_batch_package(
            package(shared_outgoing_batch(), groups=shared_groups(outgoing=True)))
        self.assertEqual(groups, shared_groups(outgoing=True))
        self.assertEqual([m['report']['photos'][0]['sha256'] for m in loaded[:2]],
                         [SHARED_OUT_SHA] * 2)
        wanted = {t[k] for t in trials for k in ('originalSha256', 'outgoingSha256')}
        self.assertEqual(set(oids), wanted)  # history reconcile contract unchanged
        ports = Ports()
        results, error = self.run_shared(ports,
                                         [c[0] for c in shared_outgoing_batch()],
                                         groups=shared_groups(outgoing=True))
        self.assertIsNone(error)
        self.assertEqual(len(results), 3)
        # Each municipal case attaches the SAME approved image under its OWN case reference.
        attaches = [e for e in ports.events if e[0] == 'attach']
        self.assertEqual([(a[1], a[3]) for a in attaches],
                         [('shared1', 'web1'), ('shared2', 'web2'), ('case3', 'web3')])
        final = ports.saved[SHARED_SHA][-1]
        self.assertEqual(final['state'], 'complete')
        self.assertEqual(sorted(final['cases']), ['shared1', 'shared2'])
        self.assertTrue(all(slot['photosAttached'] for slot in final['cases'].values()))

    def test_shared_outgoing_without_declaration_or_misplaced_refused(self):
        items = [c[0] for c in shared_outgoing_batch()]
        # Identical leading outgoing across the group but NOT declared: historical rule wins.
        with self.assertRaises(ValueError):
            b.check_batch(items, shared_groups())
        with self.assertRaises(ValueError):
            b.validate_batch_package(package(shared_outgoing_batch(), groups=shared_groups()))
        # Declared shared outgoing carried by an undeclared case.
        trespasser = case(8, '1280', 1)[0]
        trespasser['report']['photos'][0]['sha256'] = SHARED_OUT_SHA
        with self.assertRaises(ValueError):
            b.check_batch(items + [trespasser], shared_groups(outgoing=True))
        # Declared shared outgoing as a NON-LEADING photo of a member.
        misplaced = [shared_case(1, extra_photos=1, shared_outgoing=True)[0],
                     shared_case(2, shared_outgoing=True)[0]]
        misplaced[0]['report']['photos'][1]['sha256'] = SHARED_OUT_SHA
        with self.assertRaises(ValueError):
            b.check_batch(misplaced, shared_groups(outgoing=True))
        # Shared outgoing colliding with ANY original stays refused.
        collision = [c[0] for c in shared_outgoing_batch()]
        collision[2]['originals'][0]['sha256'] = SHARED_OUT_SHA
        with self.assertRaises(ValueError):
            b.check_batch(collision, shared_groups(outgoing=True))

    def test_schema_version_compatibility_contract(self):
        # Version 1 is exactly the historical unshared shape, accepted as before.
        _, _, _, _, groups = b.validate_batch_package(package(three()))
        self.assertIsNone(groups)
        # Version 1 carrying the group extension is refused outright.
        with self.assertRaises(ValueError):
            b.validate_batch_package(package(shared_batch(), groups=shared_groups(), version=1))
        # Version 2 is the group-aware contract: extension optional.
        _, _, _, _, groups = b.validate_batch_package(package(three(), version=2))
        self.assertIsNone(groups)
        _, _, _, _, groups = b.validate_batch_package(
            package(shared_batch(), groups=shared_groups()))
        self.assertEqual(groups, shared_groups())
        # Unknown versions refuse.
        with self.assertRaises(ValueError):
            b.validate_batch_package(package(three(), version=3))

    def test_group_declarations_are_frozen_like_the_manifests(self):
        ports = Ports()
        groups = shared_groups()

        def mutate(reports):
            groups.append(dict(originalSha256='e' * 64, cases=[0, 1]))

        ports.preflight = mutate
        _, error = self.run_shared(ports, groups=groups)
        self.assertIsNotNone(error)
        self.assertEqual(ports.creates, 0)
        self.assertFalse(any(e[0] == 'save' for e in ports.events))

    def test_unshared_batch_is_byte_identical_in_behavior(self):
        ports = Ports()
        results, error = BatchTests.run_batch(self, ports)
        self.assertIsNone(error)
        self.assertEqual(len(results), 3)
        self.assertEqual(len(ports.saved), 6)  # six distinct single-case claims, as before
        ports = Ports()
        results, error = BatchTests.run_batch(self, ports)  # explicit empty declarations: identical
        results2 = []
        b.run_batch(manifests(), api=ports, claim_factory=ports.claim, reconcile=ports.reconcile,
                    guard=ports.guard, run_id='synthetic-run', results=results2, groups=[])
        self.assertEqual(len(results2), 3)
        self.assertEqual(len(ports.saved), 6)

    def test_group_batch_completes_with_one_aggregate_claim_and_independent_receipts(self):
        ports = Ports()
        results, error = self.run_shared(ports)
        self.assertIsNone(error)
        self.assertEqual(len(results), 3)
        # ONE claim at the shared identity, not one per case; case 3 has its own as before.
        self.assertEqual(sorted(ports.saved), sorted([SHARED_SHA] +
                             [o['sha256'] for o in shared_batch()[2][0]['originals']]))
        aggregate_saves = ports.saved[SHARED_SHA]
        # Create-only first save acknowledges BOTH approved manifests before any municipal write.
        first = aggregate_saves[0]
        self.assertEqual(first['state'], 'reserved')
        self.assertEqual(sorted(first['cases']), ['shared1', 'shared2'])
        self.assertTrue(all(slot['state'] == 'reserved' for slot in first['cases'].values()))
        self.assertEqual(first['sharedOriginalSha256'], SHARED_SHA)
        first_create = next(i for i, e in enumerate(ports.events) if e[0] == 'create')
        shared_saves_before = [e for e in ports.events[:first_create]
                               if e[0] == 'save' and e[1] == SHARED_SHA]
        # ONE create-only reservation of the whole group, then shared1's creating intent,
        # precedes the first municipal write - the same cadence as the single route.
        self.assertEqual([(e[2],) for e in shared_saves_before], [('reserved',), ('in-progress',)])
        # Each member's receipt is independent and the envelope completes only with both.
        final = aggregate_saves[-1]
        self.assertEqual(final['state'], 'complete')
        for rid, web in [('shared1', 'web1'), ('shared2', 'web2')]:
            self.assertEqual(final['cases'][rid]['state'], 'complete')
            self.assertEqual(final['cases'][rid]['case']['WebCaseIdInCRM'], web)
            self.assertTrue(final['cases'][rid]['municipalCreateAccepted'])
        # Municipal effects: one create and one attach per member, with that member's own case.
        creates = [e for e in ports.events if e[0] == 'create']
        self.assertEqual([c[1] for c in creates], ['shared1', 'shared2', 'case3'])
        attaches = [e for e in ports.events if e[0] == 'attach']
        self.assertEqual([(a[1], a[3]) for a in attaches],
                         [('shared1', 'web1'), ('shared2', 'web2'), ('case3', 'web3')])

    def test_grouped_case_with_extra_own_photos_keeps_plain_secondary_claims(self):
        items = [shared_case(1, extra_photos=1)[0], shared_case(2, extra_photos=1)[0]]
        ports = Ports()
        results, error = self.run_shared(ports, items)
        self.assertIsNone(error)
        self.assertEqual(len(results), 2)
        own = [o['sha256'] for m in items for o in m['originals'][1:]]
        self.assertEqual(sorted(ports.saved), sorted([SHARED_SHA] + own))
        for sha in own:  # pointer reserved first, full record finalized after completion
            self.assertEqual(ports.saved[sha][0]['state'], 'reserved')
            self.assertEqual(ports.saved[sha][0]['primaryOriginalSha256'], SHARED_SHA)
            self.assertEqual(ports.saved[sha][-1]['state'], 'complete')

    def test_uncertainty_inside_group_stops_batch_and_keeps_every_hold(self):
        ports = Ports(fail_create_at=2)  # shared1 completes; shared2's create is uncertain
        results, error = self.run_shared(ports)
        self.assertIsNotNone(error)
        self.assertEqual([r['manifest']['report']['reportId'] for r in results], ['shared1'])
        self.assertEqual(ports.creates, 2)  # case3 never contacted, shared2 never repeated
        final = ports.saved[SHARED_SHA][-1]
        self.assertEqual(final['cases']['shared1']['state'], 'complete')  # receipt kept
        self.assertEqual(final['cases']['shared1']['case']['WebCaseIdInCRM'], 'web1')
        self.assertEqual(final['cases']['shared2']['state'], 'creating')  # hold, no replay
        self.assertNotIn('case', final['cases']['shared2'])

    def test_history_hold_before_reservation_still_creates_nothing(self):
        ports = Ports(reconcile_fail=True)
        results, error = self.run_shared(ports)
        self.assertIsNotNone(error)
        self.assertEqual(results, [])
        self.assertFalse(any(e[0] in ('save', 'create', 'attach') for e in ports.events))

    def test_aggregate_claim_failure_poisons_the_group_without_replay(self):
        ports = Ports()
        original_claim = ports.claim
        attempts = []
        def flaky(identity):
            claim = original_claim(identity)
            if identity != SHARED_SHA:
                return claim
            def save(record, inner=claim):
                attempts.append(1)
                if len(attempts) == 3:  # mid-run persistence of the aggregate is uncertain
                    raise ValueError('claim persistence uncertain')
                inner.save(record)
            return type('FlakyClaim', (), {'save': staticmethod(save)})()
        ports.claim = flaky
        results, error = self.run_shared(ports)
        self.assertIsNotNone(error)
        self.assertEqual(results, [])
        self.assertEqual(len(attempts), 3)  # stopped at the first uncertainty, never retried


class SharedOriginalClaimTests(unittest.TestCase):
    """Unit contract of the aggregate reservation itself."""

    def make(self, fail_at=None):
        from shared_original_claim import SharedOriginalClaim
        saves = []

        class Underlying:
            def save(self, record):
                if fail_at is not None and len(saves) + 1 == fail_at:
                    raise ValueError('claim unavailable or already held')
                saves.append(copy.deepcopy(record))

        slots = {}
        for index, rid in enumerate(('va', 'vb'), 1):
            manifest = shared_case(index)[0]
            manifest['report']['reportId'] = rid
            slots[rid] = b.reserved_record(manifest, 'run-x')
        return SharedOriginalClaim(Underlying(), SHARED_SHA, 'run-x', slots), saves, slots

    def progress(self, record, state):
        record = copy.deepcopy(record)
        record['state'] = state
        return record

    def test_create_then_independent_slot_saves_persist_the_whole_aggregate(self):
        aggregate, saves, slots = self.make()
        view_a, view_b = aggregate.view('va'), aggregate.view('vb')
        with self.assertRaises(ValueError):
            view_a.save(self.progress(slots['va'], 'creating'))  # never before the group create
        aggregate.create()
        with self.assertRaises(ValueError):
            aggregate.create()  # create-only, never reopened
        self.assertEqual(len(saves), 1)
        self.assertEqual(saves[0]['state'], 'reserved')
        self.assertEqual(saves[0]['schemaVersion'], 2)  # aggregate envelope, not a v1 record
        self.assertEqual(saves[0]['cases']['va']['schemaVersion'], 1)  # slot: plain case record
        view_a.save(self.progress(slots['va'], 'creating'))
        view_b.save(self.progress(slots['vb'], 'complete'))
        view_a.save(self.progress(slots['va'], 'complete'))
        self.assertEqual([s['state'] for s in saves],
                         ['reserved', 'in-progress', 'in-progress', 'complete'])
        for saved in saves[1:]:  # every write carries BOTH cases: nothing is ever dropped
            self.assertEqual(sorted(saved['cases']), ['va', 'vb'])
        self.assertEqual(saves[1]['cases']['vb']['state'], 'reserved')  # untouched by va's write
        self.assertEqual(saves[-1]['cases']['va']['state'], 'complete')
        self.assertEqual(saves[-1]['cases']['va']['runId'], 'run-x')

    def test_foreign_or_mutated_slot_write_is_refused_and_poisons(self):
        aggregate, saves, slots = self.make()
        aggregate.create()
        view_a = aggregate.view('va')
        foreign = self.progress(slots['vb'], 'creating')
        with self.assertRaises(ValueError):
            view_a.save(foreign)  # vb's record through va's view
        with self.assertRaises(ValueError):
            view_a.save(self.progress(slots['va'], 'creating'))  # poisoned: batch must stop
        mutated = self.progress(slots['va'], 'creating')
        aggregate2, saves2, slots2 = self.make()
        aggregate2.create()
        mutated2 = self.progress(slots2['va'], 'creating')
        mutated2['manifest']['report']['text'] = 'changed after reservation'
        with self.assertRaises(ValueError):
            aggregate2.view('va').save(mutated2)
        with self.assertRaises(ValueError):
            aggregate2.view('va').save(self.progress(slots2['va'], 'creating'))
        self.assertEqual(len(saves2), 1)  # nothing beyond the original reservation persisted

    def test_underlying_create_refusal_leaves_no_orphan_and_poisons(self):
        aggregate, saves, slots = self.make(fail_at=1)
        with self.assertRaises(ValueError):
            aggregate.create()
        with self.assertRaises(ValueError):
            aggregate.view('va').save(self.progress(slots['va'], 'creating'))
        self.assertEqual(saves, [])

    def test_underlying_mid_run_failure_poisons_and_never_repeats(self):
        aggregate, saves, slots = self.make(fail_at=2)
        aggregate.create()
        with self.assertRaises(ValueError):
            aggregate.view('va').save(self.progress(slots['va'], 'creating'))
        with self.assertRaises(ValueError):
            aggregate.view('va').save(self.progress(slots['va'], 'creating'))  # no silent retry
        self.assertEqual(len(saves), 1)  # the uncertain write is not repeated automatically

    def test_group_of_one_or_wrong_run_is_refused(self):
        from shared_original_claim import SharedOriginalClaim
        _, _, slots = self.make()
        claim = type('C', (), {'save': lambda self, record: None})()
        with self.assertRaises(ValueError):
            SharedOriginalClaim(claim, SHARED_SHA, 'run-x', {'va': slots['va']})  # not a group
        with self.assertRaises(ValueError):
            SharedOriginalClaim(claim, SHARED_SHA, 'run-x', {})  # no cases at all
        with self.assertRaises(ValueError):
            SharedOriginalClaim(claim, SHARED_SHA, 'other-run', slots)  # run binding mismatch
        with self.assertRaises(ValueError):
            SharedOriginalClaim(claim, 'zz' + SHARED_SHA[2:], 'run-x', slots)  # identity shape
        with self.assertRaises(ValueError):
            SharedOriginalClaim(object(), SHARED_SHA, 'run-x', slots)  # no save port


if __name__ == '__main__': unittest.main()
