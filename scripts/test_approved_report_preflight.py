import copy
import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from approved_report_preflight import validate_reports
import build_report_batch_package as build

class Preflight(unittest.TestCase):
    def test_content_free_fixed_result_and_credential_free_environment(self):
        def run(command, **kwargs):
            self.assertIn('ApprovedReportPreflight', command[-1])
            self.assertNotIn('J106_APP_PASSWORD', kwargs['env'])
            self.assertNotIn('GITHUB_TOKEN', kwargs['env'])
            return subprocess.CompletedProcess(command, 0, b'APPROVED_REPORT_PREFLIGHT_PASS\n', b'')
        validate_reports([{}], classpath='synthetic', runner=run)
    def test_refused_unavailable_and_unexpected_output_fail_closed(self):
        for code, stdout in [(1,b'APPROVED_REPORT_PREFLIGHT_REFUSED\n'),(0,b'private-data'),(0,b'')]:
            with self.assertRaises(ValueError):
                validate_reports([{}],classpath='synthetic',runner=lambda *a,**k:subprocess.CompletedProcess(a,code,stdout,b'private stderr'))
        with self.assertRaises(ValueError):
            validate_reports([{}],classpath='synthetic',runner=lambda *a,**k:(_ for _ in ()).throw(subprocess.TimeoutExpired('synthetic',30)))
    def test_builder_uses_one_shared_preflight_and_refusal_leaves_no_package(self):
        from test_build_report_batch_package import files
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);spec=files(root);out=root/'package.zip';seen=[]
            def refuse(reports):
                seen.extend(reports);raise ValueError('synthetic refusal')
            with patch.object(build, 'validate_reports', side_effect=refuse), patch.object(build, 'check_bridge_limits'):
                with self.assertRaises(ValueError): build.build(spec, out, root)
            self.assertEqual(len(seen),2);self.assertFalse(out.exists())
    def test_missing_and_unreadable_classpath_are_constant_and_never_run(self):
        import contextlib
        import io
        from unittest.mock import Mock
        for error in (FileNotFoundError('/private/synthetic/classpath'),
                      PermissionError('/private/synthetic/classpath'),
                      UnicodeDecodeError('utf-8', b'synthetic\xff', 9, 10, 'invalid start byte')):
            runner = Mock()
            output = io.StringIO()
            with patch.object(Path, 'read_text', side_effect=error), contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
                with self.assertRaisesRegex(ValueError, '^offline production preflight unavailable$') as caught:
                    validate_reports([], runner=runner)
            self.assertNotIn('/private/', str(caught.exception))
            self.assertTrue(caught.exception.__suppress_context__)
            self.assertEqual(output.getvalue(), '')
            runner.assert_not_called()

    def test_default_builder_real_jvm_shared_round_trip_and_refusals(self):
        from test_build_report_batch_package import PackageTests, jpeg
        from approved_report_batch import validate_batch_package
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            helper = PackageTests(); helper.root = root
            spec = helper.shared_spec(shared_outgoing=True)
            shared_file = root / 'shared-out.jpg'
            shared_file.write_bytes(jpeg(10, 10))
            spec['sharedOriginals'][0]['outgoingSha256'] = hashlib.sha256(shared_file.read_bytes()).hexdigest()
            out = root / 'real-shared.zip'
            result = build.build(spec, out, root)
            manifests, _, _, _, groups = validate_batch_package(result['path'])
            self.assertEqual(len(manifests), 2)
            self.assertEqual(groups, spec['sharedOriginals'])
            for index, changes in enumerate((dict(plate='11-111-11'), dict(text='Missing vehicle identity.'))):
                bad = copy.deepcopy(spec)
                bad['cases'][0]['report'].update(changes)
                refused = root / ('refused-%s.zip' % index)
                with self.assertRaises(ValueError):
                    build.build(bad, refused, root)
                self.assertFalse(refused.exists())

    def test_builder_normalizes_only_matching_regular_plates_before_jvm_and_pins(self):
        from test_build_report_batch_package import PackageTests, jpeg
        from approved_report_batch import validate_batch_package
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            helper = PackageTests(); helper.root = root
            spec = helper.shared_spec()
            reports = [case['report'] for case in spec['cases']]
            reports[0].pop('plateClass')  # missing class is REGULAR
            reports[0]['text'] = 'רכב: 12-345-67, ליד 99-999-99.'
            reports[1].update(plate='02345678', text='רכב: 023-45-678.')
            (root / 'vo1.jpg').write_bytes(jpeg(10, 10))
            (root / 'vo2.jpg').write_bytes(jpeg(11, 10))
            out = root / 'canonical.zip'
            build.build(spec, out, root)
            manifests, _, _, _, _ = validate_batch_package(out)
            self.assertEqual([m['report']['text'] for m in manifests],
                             ['רכב: 1234567, ליד 99-999-99.', 'רכב: 02345678.'])
            self.assertEqual(reports[0]['text'], 'רכב: 12-345-67, ליד 99-999-99.')
            for value in ('12-345-68', '912-345-67', '12-345-678', '9-12-345-67',
                          '12-345-67-9', '9–12-345-67', 'A12-345-67Z', '12-34-567',
                          'רכב12-345-67', '12-345-67רכב', 'ر12-345-67', '12-345-67Ж',
                          '٣12-345-67', '12-345-67４', 'ב\u05b012-345-67', '12-345-67\u0301'):
                with self.subTest(value=value):
                    bad = copy.deepcopy(spec)
                    bad['cases'][0]['report']['text'] = 'Synthetic ' + value + '.'
                    refused = root / 'refused.zip'
                    with self.assertRaisesRegex(ValueError, 'offline production preflight refused'):
                        build.build(bad, refused, root)
                    self.assertFalse(refused.exists())

    def test_builder_keeps_special_plate_and_nonvehicle_text_exact(self):
        from test_build_report_batch_package import files, jpeg
        from approved_report_batch import validate_batch_package
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); spec = files(root)
            for index, path in enumerate(('p1a.jpg', 'p1b.jpg', 'p2.jpg'), 10):
                (root / path).write_bytes(jpeg(index, 10))
            first = 'Synthetic police 12-345-67 מ.'
            second = 'Synthetic nonvehicle note 12-345-67.'
            spec['cases'][0]['report'].update(plate='12-345-67', plateClass='police', text=first)
            spec['cases'][1]['report']['text'] = second
            out = root / 'exact.zip'
            build.build(spec, out, root)
            manifests, _, _, _, _ = validate_batch_package(out)
            self.assertEqual([m['report']['text'] for m in manifests], [first, second])

    def test_production_builder_has_no_preflight_override(self):
        from test_build_report_batch_package import files, jpeg
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); spec = files(root); out = root / 'refused.zip'
            for index, path in enumerate(('p1a.jpg', 'p1b.jpg', 'p2.jpg'), 10):
                (root / path).write_bytes(jpeg(index, 10))
            with self.assertRaises(TypeError):
                build.build(spec, out, root, preflight=lambda reports: None)
            with patch.object(Path, 'read_text', side_effect=FileNotFoundError('synthetic classpath unavailable')):
                with self.assertRaisesRegex(ValueError, 'offline production preflight unavailable'):
                    build.build(spec, out, root)
            self.assertFalse(out.exists())

    def test_actual_jvm_regular_police_cd_cc_use_shared_semantics(self):
        cp=Path(__file__).resolve().parents[1]/'app/build/batch-bridge/classpath.txt'
        self.assertTrue(cp.exists(),'compile strict production bridge before this test')
        base=dict(reportId='synthetic',text='',subjectCode='1145',streetCode='',streetName='',houseNumber='',locationDescription='Synthetic place',coordinateX=220000,coordinateY=630000,photos=[dict(path='photos/approved-1.jpg',sha256='a'*64)])
        for plate,kind,text in [('1234567','regular','Vehicle 1234567.'),('11-222','police','Vehicle 11-222 מ.'),('123','cd','Vehicle CD 123.'),('456','cc','Vehicle CC 456.')]:
            r=dict(base,plate=plate,plateClass=kind,text=text);validate_reports([r])
        for plate,kind,text in [('11-222-מ','police','Vehicle 11-222-מ.'),('11-222','regular','Vehicle 11-222.'),('11-222','police','Vehicle 11-222-מ.'),('1234567','regular','Vehicle 912345678.')]:
            with self.assertRaises(ValueError):validate_reports([dict(base,plate=plate,plateClass=kind,text=text)])

if __name__=='__main__':unittest.main()
