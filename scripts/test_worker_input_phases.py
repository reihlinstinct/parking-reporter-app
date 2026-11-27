"""Synthetic worker execution only. No network, private fetch, bridge or dispatch."""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
import approved_batch_worker as w
import approved_report_batch as general
import fetch_live_batch
import live_batch_hybrid


class PhaseTest(unittest.TestCase):
    def execute(self, fail=None, confirm='FILE_APPROVED_REPORT_BATCH_ONCE'):
        canary='private-canary-path-token-body'
        error=ValueError(canary)
        with tempfile.TemporaryDirectory() as directory, contextlib.ExitStack() as stack:
            root=Path(directory)/'root';cp=Path(directory)/'classpath';cp.write_text('synthetic')
            def path(value):
                return root if str(value)=='/tmp/approved-case-batch' else cp if str(value)=='app/build/batch-bridge/classpath.txt' else Path(value)
            env={'APPROVED_BATCH_ROUTE_ENABLED':'APPROVED_BATCH_V1','BATCH_CONFIRM':confirm,
                 'TRIAL_DATA_KEY':'synthetic-key','GITHUB_RUN_ID':'synthetic-run','BATCH_PRIVATE_CONTENTS_TOKEN':'synthetic-token'}
            stack.enter_context(patch.dict(w.os.environ,env,clear=True));stack.enter_context(patch.object(w.sys,'argv',['worker']))
            stack.enter_context(patch.object(w,'Path',side_effect=path));stack.enter_context(patch.object(w.os,'umask'))
            calls={}
            for name in ['source_guard','take_bridge_identity','private_heads','history_snapshot','reconcile','encrypt_record','admission_guard','run_general_preserving_receipts','PrivateTrialClaim','run','validate','stage_photos']:
                calls[name]=stack.enter_context(patch.object(w,name))
            calls['take_bridge_identity'].return_value={};calls['private_heads'].return_value=['a','b'];calls['reconcile'].return_value={};calls['encrypt_record'].return_value=b'synthetic'
            calls['fetch']=stack.enter_context(patch.object(fetch_live_batch,'stage'))
            calls['decrypt']=stack.enter_context(patch.object(w.subprocess,'run'))
            calls['validate_general']=stack.enter_context(patch.object(general,'validate_batch_package',return_value=(['manifest'],{},['trial'],{},['group'])))
            calls['photos']=stack.enter_context(patch.object(general,'stage_photos'))
            calls['validate'].return_value=(['case'],['trial'],{},{} )
            calls['bridge']=stack.enter_context(patch.object(live_batch_hybrid,'BridgeAdapter'))
            if fail=='PRIVATE_ROOT':root.mkdir()
            elif fail:
                key={'ADMISSION':'source_guard','IDENTITY':'take_bridge_identity','FETCH':'fetch','DECRYPT':'decrypt','VALIDATE':'validate_general','PHOTOS':'photos','AFTER_PHOTOS':'private_heads'}[fail]
                calls[key].side_effect=error
            output=io.StringIO()
            with contextlib.redirect_stdout(output),contextlib.redirect_stderr(output):rc=w.main()
            self.assertNotIn(canary,output.getvalue())
            if fail:
                self.assertEqual(rc,1);self.assertIn('APPROVED_BATCH_STOPPED_PHASE '+fail,output.getvalue())
                for name in ['bridge','run','PrivateTrialClaim','run_general_preserving_receipts']:calls[name].assert_not_called()
                if fail!='AFTER_PHOTOS':calls['history_snapshot'].assert_not_called()
            else:
                self.assertEqual(rc,0);self.assertNotIn('STOPPED_PHASE',output.getvalue())
                if confirm=='FILE_APPROVED_REPORT_BATCH_ONCE':
                    calls['run_general_preserving_receipts'].assert_called_once()
                    self.assertEqual(calls['run_general_preserving_receipts'].call_args.kwargs,{'groups':['group']})
                    calls['run'].assert_not_called()
                else:calls['run'].assert_called_once();calls['run_general_preserving_receipts'].assert_not_called()
                calls['bridge'].return_value.close.assert_called_once()
            return output.getvalue()

    def test_each_prephoto_failure_stops_before_history_bridge_claim_city(self):
        for phase in ['ADMISSION','IDENTITY','PRIVATE_ROOT','FETCH','DECRYPT','VALIDATE','PHOTOS']:
            with self.subTest(phase=phase):self.execute(phase)

    def test_after_photos_does_not_claim_more_specific_downstream_cause(self):self.execute('AFTER_PHOTOS')
    def test_general_success_keeps_original_controller_and_receipt_route(self):self.execute()
    def test_car_success_keeps_original_controller_and_receipt_route(self):self.execute(confirm='FILE_APPROVED_BATCH_ONCE')

    def test_fixed_http_status_only_and_same_redirect_free_transport(self):
        for status in [401,403,404,429,500,502,503,504,418]:
            output=io.StringIO();error=HTTPError('https://private-canary',status,'private-canary',{},None)
            with patch.object(w.urllib.request,'build_opener') as op,contextlib.redirect_stdout(output):
                op.return_value.open.side_effect=error
                with self.assertRaises(HTTPError):w.InputReadOnly().open('synthetic-request',60)
                self.assertIsInstance(op.call_args.args[0],fetch_live_batch.NoRedirect)
                op.return_value.open.assert_called_once_with('synthetic-request',timeout=60)
            self.assertEqual(output.getvalue(),'APPROVED_BATCH_INPUT_HTTP status='+str(0 if status==418 else status)+'\n')

if __name__=='__main__':unittest.main()
