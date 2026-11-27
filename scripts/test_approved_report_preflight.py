import copy
import json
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
            with self.assertRaises(ValueError):build.build(spec,out,root,preflight=refuse)
            self.assertEqual(len(seen),2);self.assertFalse(out.exists())
    def test_missing_and_unreadable_classpath_are_constant_and_never_run(self):
        import contextlib
        import io
        from unittest.mock import Mock
        for error in (FileNotFoundError('/private/synthetic/classpath'), PermissionError('/private/synthetic/classpath')):
            runner = Mock()
            output = io.StringIO()
            with patch.object(Path, 'read_text', side_effect=error), contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
                with self.assertRaisesRegex(ValueError, '^offline production preflight unavailable$') as caught:
                    validate_reports([], runner=runner)
            self.assertNotIn('/private/', str(caught.exception))
            self.assertEqual(output.getvalue(), '')
            runner.assert_not_called()

    def test_default_builder_real_jvm_shared_round_trip_and_refusals(self):
        from test_build_report_batch_package import PackageTests
        from approved_report_batch import validate_batch_package
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            helper = PackageTests(); helper.root = root
            spec = helper.shared_spec(shared_outgoing=True)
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

    def test_actual_jvm_regular_police_cd_cc_use_shared_semantics(self):
        cp=Path(__file__).resolve().parents[1]/'app/build/batch-bridge/classpath.txt'
        self.assertTrue(cp.exists(),'compile strict production bridge before this test')
        base=dict(reportId='synthetic',text='',subjectCode='1145',streetCode='',streetName='',houseNumber='',locationDescription='Synthetic place',coordinateX=220000,coordinateY=630000,photos=[dict(path='photos/approved-1.jpg',sha256='a'*64)])
        for plate,kind,text in [('1234567','regular','Vehicle 1234567.'),('11-222','police','Vehicle 11-222 מ.'),('123','cd','Vehicle CD 123.'),('456','cc','Vehicle CC 456.')]:
            r=dict(base,plate=plate,plateClass=kind,text=text);validate_reports([r])
        for plate,kind,text in [('11-222-מ','police','Vehicle 11-222-מ.'),('11-222','regular','Vehicle 11-222.'),('11-222','police','Vehicle 11-222-מ.'),('1234567','regular','Vehicle 912345678.')]:
            with self.assertRaises(ValueError):validate_reports([dict(base,plate=plate,plateClass=kind,text=text)])

if __name__=='__main__':unittest.main()
