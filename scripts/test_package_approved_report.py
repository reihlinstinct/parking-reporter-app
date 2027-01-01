"""Synthetic only: approved-report packaging lane round-trip, refusals and source guard."""
import datetime
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import build_report_batch_package as builder
import package_approved_report as lane

PASSWORD = 'synthetic-package-password'


def approved_spec(root):
    (root / 'original.jpg').write_bytes(b'\xff\xd8original-bytes')
    (root / 'outgoing.jpg').write_bytes(b'\xff\xd8outgoing-bytes')
    return dict(cases=[dict(
        report=dict(reportId='one', text='Synthetic wording one.', subjectCode='1280', streetCode='',
                    streetName='', houseNumber='', locationDescription='Synthetic place one',
                    coordinateX=220001, coordinateY=630000),
        originals=['original.jpg'], outgoing=['outgoing.jpg'])])


def run_guard(runs, sha='a' * 40, total=None, pages=None):
    payload = {'check_runs': runs, 'total_count': len(runs) if total is None else total}
    if pages is not None:
        return lane.verify_source(sha, 'token', 'reihlinstinct/parking-reporter-app',
                                  fetch=lambda path, token: pages[int(path.rsplit('page=', 1)[1]) - 1])
    return lane.verify_source(sha, 'token', 'reihlinstinct/parking-reporter-app',
                              fetch=lambda path, token: payload)


class PackageLaneTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.spec = approved_spec(self.root)
        self.spec_path = self.root / 'spec.json'
        self.spec_path.write_text(json.dumps(self.spec), encoding='utf-8')
        self.out = self.root / 'out'
        self.out.mkdir()
        self.patch = [patch.object(builder, 'validate_reports'), patch.object(builder, 'check_bridge_limits')]
        for entry in self.patch:
            entry.start()

    def tearDown(self):
        for entry in self.patch:
            entry.stop()
        self.temp.cleanup()

    def package(self, hours=lane.MAX_HOURS):
        return lane.package(self.spec_path, self.out, hours, key=PASSWORD)

    def test_pins_describe_the_files_that_were_produced(self):
        result = self.package()
        pins = json.loads((self.out / 'dispatch-pins.json').read_text(encoding='utf-8'))
        self.assertEqual(pins, result['pins'])
        self.assertEqual(pins['outerSha256'], lane.sha256_file(self.out / 'approved-report-package.zip.enc'))
        self.assertEqual(pins['packageSha256'], lane.sha256_file(self.out / 'approved-report-package.zip'))
        self.assertEqual(pins['cases'], 1)
        self.assertEqual(pins['batchOuterSha256'], lane.sha256_file(self.out / 'approved-report-batch.zip.enc'))
        for field in ('jsonSha256', 'originalSha256', 'outgoingSha256', 'packageSha256',
                      'batchSha256', 'batchOuterSha256', 'outerSha256'):
            self.assertRegex(pins[field], r'^[0-9a-f]{64}$')
        self.assertRegex(pins['expiresAt'][-6:], r'^[+-]\d\d:\d\d$')

    def test_encrypted_package_decrypts_with_the_filing_lane_envelope(self):
        self.package()
        plain = self.out / 'decrypted.zip'
        subprocess.run(('openssl', 'enc', '-d', '-aes-256-cbc', '-pbkdf2', '-md', 'sha256',
                        '-iter', '200000', '-in', str(self.out / 'approved-report-package.zip.enc'),
                        '-out', str(plain), '-pass', 'env:TRIAL_DATA_KEY'),
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       env={'PATH': '/usr/bin:/bin', 'TRIAL_DATA_KEY': PASSWORD}, timeout=120)
        self.assertEqual(plain.read_bytes(), (self.out / 'approved-report-package.zip').read_bytes())

    def test_batch_envelope_decrypts_to_the_layout_its_pin_names(self):
        pins = self.package()['pins']
        plain = self.out / 'decrypted-batch.zip'
        subprocess.run(('openssl', 'enc', '-d', '-aes-256-cbc', '-pbkdf2', '-md', 'sha256',
                        '-iter', '200000', '-in', str(self.out / 'approved-report-batch.zip.enc'),
                        '-out', str(plain), '-pass', 'env:TRIAL_DATA_KEY'),
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       env={'PATH': '/usr/bin:/bin', 'TRIAL_DATA_KEY': PASSWORD}, timeout=120)
        # The batch lane decrypts this file to input.zip and checks it against
        # BATCH_APPROVED_BATCH_SHA256 before its reader opens it. The two layouts are
        # different files, which is why the flat envelope could never satisfy that pin.
        self.assertEqual(lane.sha256_file(plain), pins['batchSha256'])
        self.assertNotEqual(pins['batchSha256'], pins['packageSha256'])
        self.assertEqual(lane.sha256_file(self.out / 'approved-report-batch.zip.enc'),
                         pins['batchOuterSha256'])

    def test_expiry_is_bounded_and_recorded(self):
        pins = self.package(hours=2)['pins']
        self.assertIn('T', pins['expiresAt'])
        for hours in (0, 7):
            with self.subTest(hours=hours), self.assertRaises(ValueError):
                lane.package(self.spec_path, self.out, hours, key=PASSWORD)

    def test_one_case_only(self):
        spec = json.loads(self.spec_path.read_text(encoding='utf-8'))
        spec['cases'].append(json.loads(json.dumps(spec['cases'][0])))
        self.spec_path.write_text(json.dumps(spec), encoding='utf-8')
        with self.assertRaises(ValueError):
            self.package()

    def test_refuses_without_a_key_and_into_a_used_directory(self):
        # Patch the ambient key explicitly: the refusal must not depend on what
        # the machine running the tests happens to have exported.
        with patch.dict(lane.os.environ, {'TRIAL_DATA_KEY': ''}):
            with self.assertRaises(ValueError):
                lane.package(self.spec_path, self.out, lane.MAX_HOURS, key=None)
        (self.out / 'leftover').write_text('x', encoding='utf-8')
        with self.assertRaises(ValueError):
            self.package()

    def test_package_is_the_flat_single_case_layout_the_filing_lane_reads(self):
        # The builder emits the batch layout; the filing lane's reader wants trial.json at
        # the root. The lane must emit what the filer can actually read.
        import zipfile
        from approved_report import validate_package
        result = self.package()
        names = sorted(zipfile.ZipFile(self.out / 'approved-report-package.zip').namelist())
        self.assertEqual(names, ['originals/photo-1.jpg', 'photos/approved-1.jpg', 'trial.json'])
        pins = result['pins']
        reader_pin = dict(trialSha256=pins['jsonSha256'], originalSha256=pins['originalSha256'],
                          outgoingSha256=pins['outgoingSha256'])
        manifest, photos = validate_package(self.out / 'approved-report-package.zip', reader_pin)
        self.assertEqual(manifest['report']['reportId'], 'one')
        self.assertEqual(sorted(photos), ['photos/approved-1.jpg'])
        # The batch lane reads the multi-case layout, so it is published beside the flat one
        # and pinned: a batch dispatch then has a valid input without touching the filer's.
        batch_names = sorted(zipfile.ZipFile(self.out / 'approved-report-batch.zip').namelist())
        self.assertIn('manifest.json', batch_names)
        self.assertTrue(any(name.startswith('cases/') for name in batch_names))
        self.assertEqual(pins['batchSha256'],
                         lane.sha256_file(self.out / 'approved-report-batch.zip'))
        # The batch lane's own reader has its own tests; here the guarantee is that the
        # multi-case layout survives packaging and is pinned, not deleted.

    def test_lifter_refuses_more_than_one_case_and_cleans_up(self):
        import zipfile
        result = self.package()
        pins = result['pins']
        reader_pin = dict(trialSha256=pins['jsonSha256'], originalSha256=pins['originalSha256'],
                          outgoingSha256=pins['outgoingSha256'])
        two = self.root / 'two.zip'
        with zipfile.ZipFile(two, 'x') as archive:
            for prefix in ('cases/000/', 'cases/001/'):
                archive.writestr(prefix + 'trial.json', b'{}')
        target = self.root / 'lifted.zip'
        with self.assertRaisesRegex(ValueError, 'exactly one case'):
            lane._single_case_package(two, target, reader_pin)
        self.assertFalse(target.exists())
        # The guard refuses before the batch zip is consumed, so the input survives.
        self.assertTrue(two.exists())

    def test_lifter_leaves_a_pre_existing_target_alone(self):
        import zipfile
        result = self.package()
        pins = result['pins']
        reader_pin = dict(trialSha256=pins['jsonSha256'], originalSha256=pins['originalSha256'],
                          outgoingSha256=pins['outgoingSha256'])
        two = self.root / 'two.zip'
        with zipfile.ZipFile(two, 'x') as archive:
            for prefix in ('cases/000/', 'cases/001/'):
                archive.writestr(prefix + 'trial.json', b'{}')
        target = self.root / 'occupied.zip'
        target.write_bytes(b'not ours')
        with self.assertRaisesRegex(ValueError, 'exactly one case'):
            lane._single_case_package(two, target, reader_pin)
        self.assertEqual(target.read_bytes(), b'not ours')

    def test_cli_refuses_a_non_numeric_expiry_without_a_traceback(self):
        # The lane's refusals are one-line ValueError messages; a bare int() here
        # used to escape as a Python traceback instead.
        for value in ('six', '', '6.5', '-1', '6x'):
            with self.subTest(value=value), self.assertRaises(ValueError) as caught:
                lane.main([str(self.spec_path), str(self.out), value])
            self.assertEqual(str(caught.exception), 'approval expiry refused')
        with self.assertRaises(ValueError):
            lane.main([str(self.spec_path)])
        with self.assertRaises(ValueError):
            lane.main([str(self.spec_path), str(self.out), '6', 'extra'])

    def test_expiry_offset_is_recorded_whatever_its_sign(self):
        # A negative UTC offset must not look like a failure: the assertion pins
        # the shape of the offset, not its sign.
        zone = datetime.timezone(datetime.timedelta(hours=-5))
        pins = lane.package(self.spec_path, self.out, 2, key=PASSWORD,
                            now=datetime.datetime(2026, 12, 31, 9, 0, tzinfo=zone))['pins']
        self.assertRegex(pins['expiresAt'], r'^2026-12-31T11:00:00-05:00$')

    def test_source_guard_accepts_only_green_completed_checks(self):
        self.assertEqual(run_guard([{'name': 'build', 'status': 'completed', 'conclusion': 'success'},
                                    {'name': 'Scorecard analysis', 'status': 'completed', 'conclusion': 'skipped',
                                     'check_suite': {'id': 7}},
                                    {'name': 'scan-weekly', 'status': 'completed', 'conclusion': 'neutral'},
                                    {'name': 'Run summary', 'status': 'completed', 'conclusion': 'skipped',
                                     'check_suite': {'id': 7}}]), 4)
        for runs in ([{'name': 'build', 'status': 'completed', 'conclusion': 'failure'}],
                     [{'name': 'build', 'status': 'in_progress', 'conclusion': None}],
                     [{'name': 'build', 'status': 'completed', 'conclusion': 'cancelled'}],
                     []):
            with self.subTest(runs=runs), self.assertRaises(ValueError):
                run_guard(runs)
        with self.assertRaises(ValueError):
            run_guard([{'name': 'build', 'status': 'completed', 'conclusion': 'success'}], sha='a' * 39)

    def test_source_guard_refuses_the_dispatch_head_as_its_own_source(self):
        # A workflow dispatch writes a check row on the dispatched ref's head. Reading that head
        # as the source makes the lane refuse itself and leaves a failed row behind (#1220).
        green = [{'name': 'build', 'status': 'completed', 'conclusion': 'success'}]
        payload = {'check_runs': green, 'total_count': len(green)}
        def refuse_to_read(path, token):
            raise AssertionError('the dispatch-head refusal must happen before any check read')
        with self.assertRaisesRegex(ValueError, 'packaging source is the dispatch head'):
            lane.verify_source('a' * 40, 'token', 'reihlinstinct/parking-reporter-app',
                               fetch=refuse_to_read, dispatch_sha='a' * 40)
        for bad in ('', 'main', 'a' * 39, 'g' * 40):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, 'dispatch head refused'):
                lane.verify_source('a' * 40, 'token', 'reihlinstinct/parking-reporter-app',
                                   fetch=refuse_to_read, dispatch_sha=bad)
        self.assertEqual(lane.verify_source('a' * 40, 'token', 'reihlinstinct/parking-reporter-app',
                                            fetch=lambda path, token: payload, dispatch_sha='b' * 40), 1)

    def test_source_guard_refuses_a_skipped_required_check(self):
        # A skipped required build or test says nothing about the source. Only the
        # checks that are skipped on purpose on this path stay green when skipped.
        for name in ('build', 'test (3.11)', 'emulator (29)', 'Python tooling smoke test'):
            for conclusion in ('skipped', 'neutral'):
                with self.subTest(name=name, conclusion=conclusion), \
                        self.assertRaisesRegex(ValueError, 'required source check was skipped'):
                    run_guard([{'name': name, 'status': 'completed', 'conclusion': conclusion}])
        with self.assertRaises(ValueError):
            run_guard([{'name': 'build', 'status': 'completed', 'conclusion': 'success'},
                       {'name': 'emulator (29)', 'status': 'completed', 'conclusion': 'skipped'}])

    def test_a_skipped_summary_is_only_optional_inside_the_scorecard_suite(self):
        # 'Run summary' is used by several workflows. Only the summary in the suite that
        # carries the skipped Scorecard analysis may be skipped; the same name in another
        # suite is a required gate that did not run.
        with self.assertRaisesRegex(ValueError, 'required source check was skipped: Run summary'):
            run_guard([{'name': 'build', 'status': 'completed', 'conclusion': 'success'},
                       {'name': 'Run summary', 'status': 'completed', 'conclusion': 'skipped'}])
        self.assertEqual(run_guard([{'name': 'build', 'status': 'completed', 'conclusion': 'success'},
                                    {'name': 'Scorecard analysis', 'status': 'completed', 'conclusion': 'skipped',
                                     'check_suite': {'id': 11}},
                                    {'name': 'Run summary', 'status': 'completed', 'conclusion': 'skipped',
                                     'check_suite': {'id': 11}}]), 3)
        # Same name, different suite: still refused, even though scorecard was skipped.
        with self.assertRaisesRegex(ValueError, 'required source check was skipped: Run summary'):
            run_guard([{'name': 'build', 'status': 'completed', 'conclusion': 'success'},
                       {'name': 'Scorecard analysis', 'status': 'completed', 'conclusion': 'skipped',
                        'check_suite': {'id': 11}},
                       {'name': 'Run summary', 'status': 'completed', 'conclusion': 'skipped',
                        'check_suite': {'id': 12}}])

    def test_source_guard_needs_at_least_one_green_required_check(self):
        # Optional skips alone say nothing about the source.
        with self.assertRaisesRegex(ValueError, 'source has no green required check'):
            run_guard([{'name': 'Scorecard analysis', 'status': 'completed', 'conclusion': 'skipped',
                        'check_suite': {'id': 7}},
                       {'name': 'scan-weekly', 'status': 'completed', 'conclusion': 'skipped'}])
        with self.assertRaises(ValueError):
            run_guard([{'name': 'package', 'status': 'completed', 'conclusion': 'failure'}])

    def test_source_guard_excludes_only_this_lane_own_check_run(self):
        # The lane's own run is necessarily in flight, or stale from an earlier
        # attempt, on the commit it verifies. It is evidence about the package,
        # never about the source, so it is ignored exactly as the filing lane
        # ignores its own two checks.
        for own in ({'name': 'package', 'status': 'in_progress', 'conclusion': None},
                    {'name': 'package', 'status': 'completed', 'conclusion': 'failure'},
                    {'name': 'package', 'status': 'completed', 'conclusion': 'success'}):
            with self.subTest(own=own):
                self.assertEqual(run_guard([{'name': 'build', 'status': 'completed',
                                             'conclusion': 'success'}, own]), 1)
        # A real source check stays decisive even beside an excluded own row.
        with self.assertRaises(ValueError):
            run_guard([{'name': 'build', 'status': 'completed', 'conclusion': 'failure'},
                       {'name': 'package', 'status': 'completed', 'conclusion': 'success'}])
        # An own row alone is no evidence that the source is green.
        with self.assertRaises(ValueError):
            run_guard([{'name': 'package', 'status': 'completed', 'conclusion': 'success'}])

    def test_source_guard_evaluates_names_that_merely_resemble_its_own(self):
        # Only the exact own name is excluded; a neighbouring job name is a
        # source check like any other and a failure there still refuses.
        for name in ('package-detail', 'Packages', 'package '):
            with self.subTest(name=name), self.assertRaises(ValueError):
                run_guard([{'name': 'build', 'status': 'completed', 'conclusion': 'success'},
                           {'name': name, 'status': 'completed', 'conclusion': 'failure'}])

    def test_source_guard_reads_every_page_or_refuses(self):
        green = {'name': 'build', 'status': 'completed', 'conclusion': 'success'}
        red = {'name': 'scan', 'status': 'completed', 'conclusion': 'failure'}
        # A failed row on page two is found, not hidden behind page one.
        pages = [{'check_runs': [green] * 100, 'total_count': 101},
                 {'check_runs': [red], 'total_count': 101}]
        with self.assertRaises(ValueError):
            run_guard([], pages=pages)
        # A total that claims more rows than are served refuses as incomplete.
        pages = [{'check_runs': [green], 'total_count': 2}, {'check_runs': [], 'total_count': 2}]
        with self.assertRaises(ValueError):
            run_guard([], pages=pages)
        # A total that shifts between pages refuses as incomplete.
        pages = [{'check_runs': [green], 'total_count': 2},
                 {'check_runs': [green], 'total_count': 3}]
        with self.assertRaises(ValueError):
            run_guard([], pages=pages)

    def test_source_guard_refuses_an_inventory_beyond_the_page_cap(self):
        green = {'name': 'build', 'status': 'completed', 'conclusion': 'success'}
        # Exactly ten full pages is read in full and accepted.
        ten = [{'check_runs': [green] * 100, 'total_count': 1000} for _ in range(10)]
        self.assertEqual(run_guard([], pages=ten), 1000)
        # An eleventh page exists, so the inventory cannot be read within the cap.
        eleven = [{'check_runs': [green] * 100, 'total_count': 1100} for _ in range(10)]
        with self.assertRaisesRegex(ValueError, 'source check evidence incomplete'):
            run_guard([], pages=eleven)


class EnvelopeRefusalTest(unittest.TestCase):
    """Each sealed envelope names itself when it is the one that failed (#1251).

    Both layouts are sealed in one loop, and the refusal used to read
    "encrypted package missing" for either: a failed batch envelope sent the
    reader to the flat package, which was present.
    """

    def seal(self, name, label, sealed_exists):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            plain = base / 'approved-report.zip'
            plain.write_bytes(b'synthetic-plain')
            sealed = base / name
            if sealed_exists:
                sealed.write_bytes(b'synthetic-ciphertext')
            with patch.object(lane.subprocess, 'run') as run:
                lane.seal_envelope(plain, sealed, {}, label)
            self.assertEqual(run.call_count, 1)

    def test_batch_envelope_names_the_batch(self):
        with self.assertRaises(Exception) as caught:
            self.seal('approved-report-batch.zip.enc', 'batch package', False)
        self.assertEqual(str(caught.exception), 'encrypted batch package missing')

    def test_flat_envelope_keeps_its_original_wording(self):
        with self.assertRaises(Exception) as caught:
            self.seal('approved-report-package.zip.enc', 'package', False)
        self.assertEqual(str(caught.exception), 'encrypted package missing')

    def test_a_sealed_envelope_passes(self):
        self.seal('approved-report-batch.zip.enc', 'batch package', True)

    def test_encryption_failure_names_the_envelope_file(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            plain = base / 'approved-report.zip'
            plain.write_bytes(b'synthetic-plain')
            sealed = base / 'approved-report-batch.zip.enc'
            with patch.object(lane.subprocess, 'run', side_effect=OSError('no openssl')):
                with self.assertRaises(Exception) as caught:
                    lane.seal_envelope(plain, sealed, {}, 'batch package')
        self.assertEqual(str(caught.exception),
                         'package encryption failed: approved-report-batch.zip.enc')


if __name__ == '__main__':
    unittest.main()
