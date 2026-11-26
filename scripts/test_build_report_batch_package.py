"""Synthetic only: package builder round-trip and end-to-end history check over a real Git snapshot."""
import hashlib, json, subprocess, tempfile, unittest
from pathlib import Path

import approved_report_batch as b
import build_report_batch_package as build
from approved_batch_history import reconcile
from audit_legacy_history import Snapshot

PASSWORD = b'synthetic-test-password'


def files(root):
    def w(name, data): (root / name).write_bytes(data); return name
    spec = dict(cases=[
        dict(report=dict(reportId='one', text='Synthetic wording one.', subjectCode='1280', streetCode='', streetName='',
                         houseNumber='', locationDescription='Synthetic place one', coordinateX=220001, coordinateY=630000),
             originals=[w('o1a.jpg', b'\xff\xd8orig-1a'), w('o1b.jpg', b'\xff\xd8orig-1b')],
             outgoing=[w('p1a.jpg', b'\xff\xd8out-1a'), w('p1b.jpg', b'\xff\xd8out-1b')]),
        dict(report=dict(reportId='two', text='Synthetic wording two.', subjectCode='5164', streetCode='', streetName='',
                         houseNumber='', locationDescription='Synthetic place two', coordinateX=220002, coordinateY=630000),
             originals=[w('o2.png', b'\x89PNG\r\n\x1a\nraw-2')], outgoing=[w('p2.jpg', b'\xff\xd8out-2')])])
    return spec


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.root = Path(self.temp.name)
        self.spec = files(self.root)

    def tearDown(self): self.temp.cleanup()

    def make(self, spec=None):
        out = self.root / f'package-{len(list(self.root.glob("package-*")))}.zip'
        return build.build(spec or self.spec, out, self.root, preflight=lambda reports: None)

    def test_round_trip_through_the_worker_validator(self):
        result = self.make()
        manifests, outgoing, trials, oids, groups = b.validate_batch_package(result['path'])
        self.assertIsNone(groups)
        self.assertEqual([m['report']['reportId'] for m in manifests], ['one', 'two'])
        self.assertEqual(manifests[1]['originals'][0]['path'], 'originals/photo-1.png')
        self.assertEqual(len(trials), 3)

    def test_refusals_leave_no_package(self):
        bad = json.loads(json.dumps(self.spec)); bad['cases'][0]['report']['subjectCode'] = '12x'
        with self.assertRaises(ValueError): self.make(bad)
        self.assertEqual(list(self.root.glob('package-*')), [])
        bad = json.loads(json.dumps(self.spec)); bad['cases'][1]['originals'] = ['p2.jpg']  # same hash as outgoing
        (self.root / 'gif.bin').write_bytes(b'GIF89a')
        bad['cases'][0]['originals'][0] = 'gif.bin'
        with self.assertRaises(ValueError): self.make(bad)
        bad = json.loads(json.dumps(self.spec)); bad['cases'][0]['outgoing'] = ['o2.png', 'p1b.jpg']
        with self.assertRaises(ValueError): self.make(bad)
        bad = json.loads(json.dumps(self.spec)); bad['cases'][0]['report']['photos'] = []
        with self.assertRaises(ValueError): self.make(bad)
        out = self.root / 'exists.zip'; out.write_bytes(b'x')
        with self.assertRaises(ValueError): build.build(self.spec, out, self.root, preflight=lambda reports: None)
        self.assertEqual(out.read_bytes(), b'x')

    def snapshot_scan(self, history_files, spec=None):
        _, _, trials, oids, _ = b.validate_batch_package(self.make(spec)['path'])
        repo = Path(tempfile.mkdtemp(dir=self.root, prefix='history-'))
        git = lambda *a: subprocess.check_output(['git', '-C', str(repo), *a], stderr=subprocess.DEVNULL).decode().strip()
        git('init', '-q'); git('config', 'user.name', 'S'); git('config', 'user.email', 's@example.invalid')
        for name, data in {'reports/old/report.json': b'{"text":"old synthetic"}', 'ledger.json': b'{"version":1}',
                           **history_files}.items():
            path = repo / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(data)
        git('add', '.'); git('-c', 'commit.gpgsign=false', 'commit', '-qm', 's')
        snapshot = Snapshot(repo, git('rev-parse', 'HEAD'))
        return reconcile([snapshot, snapshot], trials, PASSWORD, oids)

    def test_unrelated_history_passes_for_a_general_package(self):
        self.assertGreater(self.snapshot_scan({})['checkedObjects'], 0)

    def test_history_holds_every_original_and_outgoing_of_every_case(self):
        for name, data in [('reports/old/a.jpg', b'\xff\xd8orig-1b'),   # non-leading original of case 1
                           ('requests/old/b.png', b'\x89PNG\r\n\x1a\nraw-2'),  # PNG original of case 2
                           ('reports/old/c.jpg', b'\xff\xd8out-1b'),    # non-leading outgoing
                           ('reports/old/d.jpg', b'\xff\xd8out-2')]:
            with self.assertRaises(ValueError): self.snapshot_scan({name: data})

    def test_history_holds_case_wording_and_photo_hash_aliases(self):
        for doc in [{'text': 'Synthetic wording two.'}, {'sha': hashlib.sha256(b'\xff\xd8orig-1a').hexdigest()}]:
            with self.assertRaises(ValueError): self.snapshot_scan({'reports/old/r.json': json.dumps(doc).encode()})

    SHARED = b'\xff\xd8orig-SHARED-one-frame-two-vehicles'
    SHARED_OUT = b'\xff\xd8out-SHARED-one-approved-sanitized-frame'

    def shared_spec(self, declare=True, shared_outgoing=False):
        def w(name, data): (self.root / name).write_bytes(data); return name
        def report(rid, plate, x, text):
            return dict(reportId=rid, text=text, subjectCode='1145', streetCode='', streetName='',
                        houseNumber='', locationDescription='Synthetic place ' + rid,
                        coordinateX=x, coordinateY=630000, plate=plate, plateClass='regular')
        spec = dict(cases=[
            dict(report=report('veh1', '1234567', 220011, 'Synthetic vehicle 1234567.'),
                 originals=[w('shared-frame.jpg', self.SHARED)],
                 outgoing=[w('shared-out.jpg', self.SHARED_OUT)] if shared_outgoing
                          else [w('vo1.jpg', b'\xff\xd8out-v1')]),
            dict(report=report('veh2', '2345678', 220012, 'Synthetic vehicle 2345678.'),
                 originals=['shared-frame.jpg'],
                 outgoing=['shared-out.jpg'] if shared_outgoing else [w('vo2.jpg', b'\xff\xd8out-v2')])])
        if declare:
            group = dict(originalSha256=hashlib.sha256(self.SHARED).hexdigest(), cases=[0, 1])
            if shared_outgoing:
                group['outgoingSha256'] = hashlib.sha256(self.SHARED_OUT).hexdigest()
            spec['sharedOriginals'] = [group]
        return spec

    def test_shared_original_package_round_trip_and_history(self):
        result = self.make(self.shared_spec())
        _, _, trials, _, groups = b.validate_batch_package(result['path'])
        self.assertEqual(groups, self.shared_spec()['sharedOriginals'])
        self.assertEqual(len([t for t in trials
                              if t['originalSha256'] == groups[0]['originalSha256']]), 2)
        self.assertGreater(self.snapshot_scan({}, self.shared_spec())['checkedObjects'], 0)
        # The shared original stays held by history with no relaxation: prior photo bytes,
        # and an existing claim at the SAME single-route identity, both refuse a new batch.
        with self.assertRaises(ValueError):
            self.snapshot_scan({'reports/old/shared.jpg': self.SHARED}, self.shared_spec())
        claim = 'api-trials/%s.aesgcm' % groups[0]['originalSha256']
        with self.assertRaises(ValueError):
            self.snapshot_scan({claim: b'not-even-encrypted-yet'}, self.shared_spec())

    def test_shared_original_builder_refusals_leave_no_package(self):
        with self.assertRaises(ValueError):  # same original, NOT declared: historical rule
            self.make(self.shared_spec(declare=False))
        bad = self.shared_spec()
        bad['sharedOriginals'] = [dict(originalSha256='0' * 64, cases=[0, 1])]  # not their original
        with self.assertRaises(ValueError):
            self.make(bad)
        bad = self.shared_spec()
        bad['sharedOriginals'] = [dict(originalSha256=hashlib.sha256(self.SHARED).hexdigest(),
                                       cases=[0])]  # a group of one is not a group
        with self.assertRaises(ValueError):
            self.make(bad)
        bad = self.shared_spec()
        for case, plate in zip(bad['cases'], ('11-222', '11222')):
            case['report'].update(plate=plate, plateClass='police', text='Synthetic police 11-222 מ.')
        with self.assertRaises(ValueError):
            self.make(bad)
        self.assertEqual(list(self.root.glob('package-*')), [])

    def test_shared_outgoing_package_and_version_contract(self):
        import zipfile
        with zipfile.ZipFile(self.make()['path']) as z:  # ordinary spec: historical version 1
            self.assertEqual(json.loads(z.read('manifest.json'))['schemaVersion'], 1)
        with zipfile.ZipFile(self.make(self.shared_spec())['path']) as z:
            self.assertEqual(json.loads(z.read('manifest.json'))['schemaVersion'], 2)
        result = self.make(self.shared_spec(shared_outgoing=True))
        _, _, trials, _, groups = b.validate_batch_package(result['path'])
        self.assertEqual(groups[0]['outgoingSha256'], hashlib.sha256(self.SHARED_OUT).hexdigest())
        pairs = {(t['originalSha256'], t['outgoingSha256']) for t in trials}
        # Both cases bind the SAME shared original to the SAME shared outgoing: one pair, two
        # trial entries, and the history reconcile's set semantics need no relaxation.
        self.assertEqual(pairs, {(groups[0]['originalSha256'], groups[0]['outgoingSha256'])})
        self.assertEqual(len(trials), 2)
        self.assertGreater(self.snapshot_scan({}, self.shared_spec(shared_outgoing=True))
                           ['checkedObjects'], 0)
        with self.assertRaises(ValueError):  # history holds the shared outgoing image too
            self.snapshot_scan({'reports/old/out.jpg': self.SHARED_OUT},
                               self.shared_spec(shared_outgoing=True))
        with self.assertRaises(ValueError):  # same outgoing image WITHOUT the declaration
            self.make(dict(self.shared_spec(shared_outgoing=True),
                           sharedOriginals=[dict(originalSha256=hashlib.sha256(self.SHARED).hexdigest(),
                                                 cases=[0, 1])]))


if __name__ == '__main__': unittest.main()
