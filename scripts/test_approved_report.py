"""Synthetic approved-data tests. Never load credentials or call a municipality."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

import approved_report as a


def fixture(count=2, category='7654321', png=()):
    originals = [(b'\x89PNG\r\n\x1a\nraw-' if i in png else b'\xff\xd8original-') + str(i).encode() for i in range(count)]
    ext = lambda i: 'png' if i in png else 'jpg'
    photos = [b'\xff\xd8outgoing-' + str(i).encode() for i in range(count)]
    hashed = lambda data: hashlib.sha256(data).hexdigest()
    report = dict(reportId='synthetic-case', text='Synthetic approved wording.', subjectCode=category,
        streetCode='', streetName='', houseNumber='', locationDescription='Synthetic opposite-side location',
        coordinateX=220000, coordinateY=630000,
        photos=[dict(path=f'photos/approved-{i+1}.jpg', sha256=hashed(p)) for i, p in enumerate(photos)])
    manifest = dict(schemaVersion=1, report=report,
        originals=[dict(path=f'originals/photo-{i+1}.{ext(i)}', sha256=hashed(p)) for i, p in enumerate(originals)])
    raw = json.dumps(manifest).encode()
    pin = dict(trialSha256=hashed(raw), originalSha256=hashed(originals[0]), outgoingSha256=hashed(photos[0]))
    entries = {'trial.json': raw}
    entries.update({item['path']: data for item, data in zip(manifest['originals'], originals)})
    entries.update({item['path']: data for item, data in zip(report['photos'], photos)})
    return manifest, pin, entries


class Ports:
    def __init__(self, fail_save=0, fail_attach=0, fail_create=False, fail_guard=0):
        self.events = []; self.saved = {}; self.saves = 0; self.attachments = 0; self.guards = 0
        self.fail_save, self.fail_attach, self.fail_create, self.fail_guard = fail_save, fail_attach, fail_create, fail_guard

    def claim(self, identity):
        outer = self
        class Claim:
            def save(self, record):
                outer.saves += 1
                outer.saved.setdefault(identity, []).append(copy.deepcopy(record))
                outer.events.append(('save', identity, record['state']))
                if outer.saves == outer.fail_save:
                    raise ValueError('synthetic persistence response lost')
        return Claim()

    def guard(self):
        self.guards += 1
        if self.guards == self.fail_guard:
            raise ValueError('synthetic guard refusal')

    def preflight(self, reports):
        self.events.append(('preflight',))
        reports[0]['text'] = 'Port mutation must not reach approved data'

    def create(self, report):
        self.events.append(('create', copy.deepcopy(report)))
        assert report['text'] == 'Synthetic approved wording.'
        if self.fail_create:
            raise ValueError('synthetic create response lost')
        return dict(CaseIdInCRM='00000000-0000-0000-0000-000000000000', WebCaseIdInCRM='synthetic-web')

    def attach(self, case, report, photo):
        self.attachments += 1
        self.events.append(('attach', photo['path']))
        latest = [rows[-1] for rows in list(self.saved.values())[:1]]
        assert all(r['state'] == 'attaching' and r['case'] == case for r in latest)
        index = self.attachments - 1
        assert all(r['photos'][index]['state'] == 'attaching' for r in latest)
        if self.attachments == self.fail_attach:
            raise ValueError('synthetic AddFile response lost')
        return True


class ApprovedReportTests(unittest.TestCase):
    def test_local_five_photo_cap(self):
        # User 2026-11-22: five photos per report including the primary, our
        # local cap to bound city load, not a verified municipal maximum.
        import io, zipfile, tempfile, os
        def package(count):
            manifest, pin, entries = fixture(count=count)
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, 'w') as z:
                for name, data in entries.items():
                    z.writestr(name, data)
            fd, path = tempfile.mkstemp(suffix='.zip')
            with os.fdopen(fd, 'wb') as f:
                f.write(buffer.getvalue())
            return manifest, pin, path
        manifest, pin, path = package(5)
        try:
            actual, photos = a.validate_package(path, pin)
            self.assertEqual(len(photos), 5)
        finally:
            os.unlink(path)
        _, pin, path = package(6)
        try:
            with self.assertRaises(ValueError):
                a.validate_package(path, pin)
        finally:
            os.unlink(path)

    def test_arbitrary_category_is_data_and_both_photos_bind(self):
        for category in ['1280', '1145', '7654321', '987654321012']:
            manifest, pin, entries = fixture(category=category)
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory)/'input.zip'
                with zipfile.ZipFile(path, 'w') as archive:
                    for name, data in entries.items(): archive.writestr(name, data)
                actual, photos = a.validate_package(path, pin)
                self.assertEqual(actual, manifest)
                self.assertEqual(len(photos), 2)
                self.assertEqual(actual['report']['subjectCode'], category)

    def test_no_fixed_one_or_two_photo_cap(self):
        manifest, _, _ = fixture(count=4)
        ports = Ports()
        result = a.execute(manifest, ports.claim, ports, ports.guard, 'synthetic-run')
        self.assertEqual(result['state'], 'complete')
        self.assertEqual(ports.attachments, 4)
        self.assertEqual(len(ports.saved), 4)

    def test_package_tampering_extra_duplicate_traversal_and_pin_changes_refuse(self):
        manifest, pin, entries = fixture()
        alterations = [dict(entries, **{'photos/approved-2.jpg': b'\xff\xd8changed'}),
                       dict(entries, **{'../outside': b'not permitted'}),
                       {k:v for k,v in entries.items() if k != 'originals/photo-2.jpg'}]
        for modified in alterations:
            with tempfile.TemporaryDirectory() as directory:
                path=Path(directory)/'bad.zip'
                with zipfile.ZipFile(path,'w') as archive:
                    for name,data in modified.items(): archive.writestr(name,data)
                with self.assertRaises(ValueError): a.validate_package(path,pin)
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'bound.zip'
            with zipfile.ZipFile(path,'w') as archive:
                for name,data in entries.items():archive.writestr(name,data)
            for key in pin:
                with self.assertRaises(ValueError):a.validate_package(path,dict(pin,**{key:'f'*64}))

    def write_zip(self, entries):
        directory = tempfile.mkdtemp(); path = Path(directory) / 'p.zip'
        with zipfile.ZipFile(path, 'w') as archive:
            for name, data in entries.items(): archive.writestr(name, data)
        return path

    def test_raw_png_original_keeps_its_hash_and_outgoing_stays_jpeg(self):
        manifest, pin, entries = fixture(png=(0,))
        self.assertEqual(manifest['originals'][0]['path'], 'originals/photo-1.png')
        self.assertEqual(pin['originalSha256'], hashlib.sha256(entries['originals/photo-1.png']).hexdigest())
        loaded, outgoing = a.validate_package(self.write_zip(entries), pin)
        self.assertEqual(loaded, manifest)
        self.assertTrue(all(d.startswith(b'\xff\xd8') for d in outgoing.values()))
        ports = Ports(); result = a.execute(manifest, ports.claim, ports, ports.guard, 'synthetic-run')
        self.assertEqual(result['state'], 'complete')
        self.assertIn(pin['originalSha256'], ports.saved)

    def test_original_format_and_extension_mismatches_refuse(self):
        manifest, pin, entries = fixture(png=(0,))
        # PNG bytes under a .jpg name, JPEG bytes under a .png name, unknown format, PNG outgoing.
        e = dict(entries); e['originals/photo-1.jpg'] = e.pop('originals/photo-1.png')
        manifest2, pin2, entries2 = fixture(png=())
        e2 = dict(entries2); data = e2.pop('originals/photo-1.jpg'); e2['originals/photo-1.png'] = data
        for mod, mpin in [(e, pin)]:
            with self.assertRaises(ValueError): a.validate_package(self.write_zip(mod), mpin)
        # Manifest renamed to match, but bytes do not match the signature.
        bad = copy.deepcopy(manifest2); bad['originals'][0]['path'] = 'originals/photo-1.png'
        raw = json.dumps(bad).encode()
        ent = dict(entries2); ent['trial.json'] = raw; ent['originals/photo-1.png'] = ent.pop('originals/photo-1.jpg')
        with self.assertRaises(ValueError):
            a.validate_package(self.write_zip(ent), dict(pin2, trialSha256=hashlib.sha256(raw).hexdigest()))
        # Unsupported original extension and PNG outgoing photo.
        weird = copy.deepcopy(manifest); weird['originals'][0]['path'] = 'originals/photo-1.gif'
        with self.assertRaises(ValueError): a.execute(weird, Ports().claim, Ports(), lambda: None, 'r')
        # PNG outgoing photo with a fully consistent manifest, pin and archive: only the
        # format admission can refuse it, never a hash mismatch.
        m3, p3, e3 = fixture()
        png = b'\x89PNG\r\n\x1a\noutgoing-0'
        m3['report']['photos'][0]['sha256'] = hashlib.sha256(png).hexdigest()
        raw3 = json.dumps(m3).encode()
        e3 = dict(e3); e3['trial.json'] = raw3; e3['photos/approved-1.jpg'] = png
        p3 = dict(p3, trialSha256=hashlib.sha256(raw3).hexdigest(), outgoingSha256=hashlib.sha256(png).hexdigest())
        control = dict(e3); control['photos/approved-1.jpg'] = b'\xff\xd8outgoing-0'
        m4 = copy.deepcopy(m3); m4['report']['photos'][0]['sha256'] = hashlib.sha256(control['photos/approved-1.jpg']).hexdigest()
        raw4 = json.dumps(m4).encode(); control['trial.json'] = raw4
        p4 = dict(p3, trialSha256=hashlib.sha256(raw4).hexdigest(), outgoingSha256=m4['report']['photos'][0]['sha256'])
        a.validate_package(self.write_zip(control), p4)  # same construction with JPEG bytes is admitted
        with self.assertRaises(ValueError) as refused: a.validate_package(self.write_zip(e3), p3)
        self.assertEqual(str(refused.exception), 'approved image bytes mismatch')

    def test_invalid_structures_refuse_without_category_inference(self):
        report = fixture()[0]['report']
        for change in [dict(subjectCode=''),dict(subjectCode='12x'),dict(subjectCode=1280),
                       dict(coordinateX=True),dict(coordinateX=220000.5),dict(text=' '),
                       dict(locationDescription=''),dict(photos=[]),dict(unapprovedExtra='value')]:
            with self.assertRaises(ValueError):a.validate_report(dict(report,**change))
        changed=copy.deepcopy(report);changed['photos'][1]['sha256']=changed['photos'][0]['sha256']
        with self.assertRaises(ValueError):a.validate_report(changed)

    def test_all_originals_reserved_and_creating_acknowledged_before_create(self):
        manifest,_,_=fixture();ports=Ports()
        result=a.execute(manifest,ports.claim,ports,ports.guard,'synthetic-run')
        create=next(i for i,e in enumerate(ports.events)if e[0]=='create')
        self.assertEqual([e[2]for e in ports.events[:create]if e[0]=='save'],['reserved','reserved','creating'])
        self.assertTrue(result['photosAttached'])
        self.assertTrue(all(p['state']=='attached'for p in result['photos']))
        self.assertEqual(len([e for e in ports.events if e[0]=='create']),1)
        self.assertEqual(len(ports.saved),2)
        self.assertTrue(all(r[-1]['state']=='complete'for r in ports.saved.values()))

    def test_write_count_is_linear_in_photo_count(self):
        counts=[]
        for n in [1,2,3,4,5]:  # local five-photo cap bounds the admitted range
            manifest,_,_=fixture(n);ports=Ports()
            a.execute(manifest,ports.claim,ports,ports.guard,'synthetic-run')
            counts.append(ports.saves)
            self.assertLessEqual(ports.saves,4*n+3)
        self.assertEqual(counts[0],6)

    def test_create_uncertainty_never_attaches_or_repeats_create(self):
        manifest,_,_=fixture();ports=Ports(fail_create=True)
        with self.assertRaises(ValueError):a.execute(manifest,ports.claim,ports,ports.guard,'synthetic-run')
        self.assertEqual(ports.attachments,0)
        self.assertEqual(len([e for e in ports.events if e[0]=='create']),1)
        self.assertEqual(list(ports.saved.values())[0][-1]['state'],'creating')
        self.assertTrue(all(rows[-1]['state']=='reserved'for rows in list(ports.saved.values())[1:]))

    def test_each_partial_attachment_preserves_receipt_and_its_inflight_marker(self):
        for failed in [1,2]:
            manifest,_,_=fixture();ports=Ports(fail_attach=failed)
            with self.assertRaises(ValueError):a.execute(manifest,ports.claim,ports,ports.guard,'synthetic-run')
            self.assertEqual(ports.attachments,failed)
            for rows in list(ports.saved.values())[:1]:
                self.assertEqual(rows[-1]['state'],'attaching')
                self.assertTrue(rows[-1]['municipalCreateAccepted'])
                self.assertEqual(rows[-1]['photos'][failed-1]['state'],'attaching')
                self.assertFalse(rows[-1]['photosAttached'])
                if failed==2:self.assertEqual(rows[-1]['photos'][0]['state'],'attached')

    def test_persistence_failure_stops_at_every_ack_boundary(self):
        manifest,_,_=fixture();success=Ports();a.execute(manifest,success.claim,success,success.guard,'synthetic-run')
        for failed in range(1,success.saves):  # last save is secondary finalization, reported not raised
            ports=Ports(fail_save=failed)
            with self.assertRaises(ValueError):a.execute(manifest,ports.claim,ports,ports.guard,'synthetic-run')
            self.assertEqual(ports.saves,failed)
            self.assertLessEqual(len([e for e in ports.events if e[0]=='create']),1)
            attached=[e[1]for e in ports.events if e[0]=='attach']
            self.assertEqual(len(attached),len(set(attached)))
            if failed<=3:self.assertFalse(any(e[0]in['create','attach']for e in ports.events))

    def test_secondary_finalization_failure_is_reported_after_complete_primary(self):
        manifest,_,_=fixture();success=Ports();a.execute(manifest,success.claim,success,success.guard,'synthetic-run')
        ports=Ports(fail_save=success.saves)
        result=a.execute(manifest,ports.claim,ports,ports.guard,'synthetic-run')
        self.assertEqual(result['secondaryFinalizationFailed'],[1])
        self.assertEqual(list(ports.saved.values())[0][-1]['state'],'complete')

    def test_source_or_route_guard_failure_never_continues_effects(self):
        manifest,_,_=fixture()
        for failed,expected_create,expected_attach in [(1,0,0),(2,0,0),(3,1,0),(4,1,1)]:
            ports=Ports(fail_guard=failed)
            with self.assertRaises(ValueError):a.execute(manifest,ports.claim,ports,ports.guard,'synthetic-run')
            self.assertEqual(len([e for e in ports.events if e[0]=='create']),expected_create)
            self.assertEqual(ports.attachments,expected_attach)


if __name__=='__main__':unittest.main()
