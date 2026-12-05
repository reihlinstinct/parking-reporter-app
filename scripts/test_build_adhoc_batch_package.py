"""Synthetic fixtures only, no network or real reports."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
import zipfile

from test_approved_case_batch import cases, pack
from approved_batch_package import validate
from build_adhoc_batch_package import build, MAX_OUTGOING


def spec_files(root, n=2):
    """Write n synthetic cases to disk and return the builder spec."""
    entries = []
    for i, item in enumerate(cases(n)):
        trial = json.loads(item['trial'])
        original = ('synthetic original' + str(i)).encode()
        photo = b'\xff\xd8synthetic JPEG' + str(i).encode()
        trial['originalSha256'] = hashlib.sha256(original).hexdigest()
        trial['outgoingSha256'] = hashlib.sha256(photo).hexdigest()
        trial['report']['photos'][0]['sha256'] = trial['outgoingSha256']
        raw = pack(trial)['trial']
        (root / f'trial{i}.json').write_bytes(raw)
        (root / f'original{i}.jpg').write_bytes(original)
        (root / f'approved{i}.jpg').write_bytes(photo)
        entries.append(dict(trial=f'trial{i}.json', original=f'original{i}.jpg',
                            outgoing=f'approved{i}.jpg'))
    return dict(cases=entries)


class BuilderTest(unittest.TestCase):
    def test_round_trip_through_the_worker_validator(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            out = build(spec_files(root), root / 'input.zip', base=root)
            found, trials, photos, oids = validate(out)
            self.assertEqual(len(found), 2)
            for i, trial in enumerate(trials):
                self.assertEqual(photos[i], b'\xff\xd8synthetic JPEG' + str(i).encode())

    def test_hard_linked_output_cannot_truncate_an_input(self):
        """Two different resolved pathnames can share one inode. The output must be
        staged and atomically renamed so the input's bytes survive under its name."""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            spec = spec_files(root)
            before = (root / 'original0.jpg').read_bytes()
            os.link(root / 'original0.jpg', root / 'input.zip')
            out = build(spec, root / 'input.zip', base=root)
            self.assertEqual((root / 'original0.jpg').read_bytes(), before)
            validate(out)

    def test_fixed_order_no_directory_entries_deflated(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            out = build(spec_files(root, 3), root / 'input.zip', base=root)
            with zipfile.ZipFile(out) as archive:
                infos = archive.infolist()
                names = [e.filename for e in infos]
                expected = []
                for i in range(3):
                    expected += [f'cases/{i:03d}/trial.json', f'cases/{i:03d}/original.jpg',
                                 f'cases/{i:03d}/photos/approved.jpg']
                expected.append('manifest.json')
                self.assertEqual(names, expected)
                self.assertFalse(any(e.is_dir() for e in infos))
                self.assertTrue(all(e.compress_type == zipfile.ZIP_DEFLATED for e in infos))

    def test_bad_spec_changed_bytes_and_non_jpeg_refused(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            spec = spec_files(root)
            for bad in (dict(), dict(cases=[]), dict(cases=spec['cases'], extra=1),
                        dict(cases=[dict(spec['cases'][0], trial=1)]),
                        dict(cases=[{k: v for k, v in spec['cases'][0].items() if k != 'trial'}])):
                with self.assertRaises((ValueError, TypeError)):
                    build(bad, root / 'x.zip', base=root)
            # Outgoing bytes that do not match the trial's outgoingSha256.
            (root / 'approved1.jpg').write_bytes(b'\xff\xd8other')
            with self.assertRaises(ValueError):
                build(spec, root / 'x.zip', base=root)
            # Non-JPEG outgoing.
            (root / 'approved1.jpg').write_bytes(b'not a jpeg at all')
            with self.assertRaises(ValueError):
                build(spec, root / 'x.zip', base=root)
            # Oversized outgoing.
            (root / 'approved1.jpg').write_bytes(b'\xff\xd8' + b'x' * (MAX_OUTGOING + 1))
            with self.assertRaises(ValueError):
                build(spec, root / 'x.zip', base=root)

    def test_traversal_absolute_symlink_and_output_alias_refused(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            spec = spec_files(root)
            outside = root.parent / 'outside-secret.bin'
            outside.write_bytes(b'not for the batch')
            for bad_path in ('../outside-secret.bin', str(outside), '/etc/hostname'):
                with self.subTest(bad_path=bad_path):
                    bad = dict(cases=[dict(spec['cases'][0], trial=bad_path)])
                    with self.assertRaises(ValueError):
                        build(bad, root / 'x.zip', base=root)
            # A symlink inside base pointing outside it is refused.
            link = root / 'linked.json'
            link.symlink_to(outside)
            with self.assertRaises(ValueError):
                build(dict(cases=[dict(spec['cases'][0], trial='linked.json')]), root / 'x.zip', base=root)
            link.unlink()
            # The output may not alias an input.
            with self.assertRaises(ValueError):
                build(spec, root / 'trial0.json', base=root)

    def test_file_changed_between_pin_and_write_refused(self):
        import build_adhoc_batch_package as b
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            spec = spec_files(root)
            original_read = Path.read_bytes
            state = {'done': False}
            def swapped(self):
                data = original_read(self)
                if self.name == 'original0.jpg' and not state['done']:
                    state['done'] = True  # Only the second (write-time) read changes.
                    return data
                if self.name == 'original0.jpg' and state['done']:
                    return data + b'changed'
                return data
            try:
                Path.read_bytes = swapped
                with self.assertRaises(ValueError):
                    b.build(spec, root / 'x.zip', base=root)
            finally:
                Path.read_bytes = original_read

    def test_abort_signals_propagate_and_leave_no_temp_file(self):
        """SystemExit and KeyboardInterrupt raised while staging must reach the
        caller unchanged, and the staged temp file must be removed."""
        import build_adhoc_batch_package as b
        for signal in (SystemExit(3), KeyboardInterrupt()):
            with self.subTest(signal=type(signal).__name__):
                with tempfile.TemporaryDirectory() as d:
                    root = Path(d)
                    spec = spec_files(root)
                    original_validate = b.validate
                    def aborted(path):
                        raise signal
                    try:
                        b.validate = aborted
                        with self.assertRaises(type(signal)) as caught:
                            b.build(spec, root / 'x.zip', base=root)
                    finally:
                        b.validate = original_validate
                    self.assertIs(caught.exception, signal)
                    self.assertFalse((root / 'x.zip').exists())
                    self.assertEqual(sorted(p.name for p in root.glob('x.zip*')), [])


if __name__ == '__main__':
    unittest.main()
