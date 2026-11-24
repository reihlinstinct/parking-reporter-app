"""Synthetic worker path with real package/claim controller and no external services."""
import copy
from datetime import datetime,timezone,timedelta
import io
import json
from pathlib import Path
import tempfile
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import unittest
from unittest.mock import patch

import approved_batch_worker as w
from test_infrastructure_followup import Ports
import test_approved_batch_worker as source_tests


class WorkerTests(unittest.TestCase):
    def test_dispatch_confirmation_retains_all_existing_source_constraints(self):
        s=source_tests.SourceTest();s.setUp();s.guard({'BATCH_CONFIRM':'FILE_APPROVED_BOLLARD_FOLLOWUP_ONCE'})
        with self.assertRaises(ValueError):s.guard({'BATCH_CONFIRM':'FILE_APPROVED_BOLLARD_FOLLOWUP_ONCE','GITHUB_RUN_ATTEMPT':'2'})
        with self.assertRaises(ValueError):s.guard({'BATCH_CONFIRM':'FILE_APPROVED_BOLLARD_FOLLOWUP_ONCE','TRIAL_OTHER_WRITERS_FENCED':'NO'})

    def test_worker_followup_does_not_construct_parent_write_port(self):
        import contextlib
        p=Ports();p.parent['municipalCreateAccepted']=True
        manifest=p.manifest
        trials=[dict(originalSha256=manifest['originals'][0]['sha256'],outgoingSha256=manifest['report']['photos'][0]['sha256'],report=dict(text=manifest['report']['text']))]
        pin=dict(parent=dict(originalSha256=manifest['originals'][0]['sha256']),link=p.link)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'worker'
            class Adapter:
                def __init__(self,*args):pass
                def preflight(self,reports):p.preflight(reports)
                def create(self,report):return p.create(report)
                def attach(self,*args):return p.attach(*args)
                def close(self):pass
            env=dict(BATCH_CONFIRM='FILE_APPROVED_BOLLARD_FOLLOWUP_ONCE',APPROVED_BATCH_ROUTE_ENABLED='APPROVED_BATCH_V1',
                     TRIAL_DATA_KEY='synthetic-password',BATCH_PRIVATE_CONTENTS_TOKEN='synthetic-token',GITHUB_RUN_ID='synthetic-run')
            real_path=Path
            def paths(value):
                if value=='/tmp/approved-case-batch':return root
                if value=='app/build/batch-bridge/classpath.txt':
                    x=Path(tmp)/'classpath.txt';x.write_text('synthetic-classpath');return x
                return real_path(value)
            import infrastructure_followup_package as package
            import infrastructure_followup_history as history
            import infrastructure_followup_ports as ports
            import fetch_live_batch
            import approved_report_batch as batch
            import live_batch_hybrid
            import trial.l2tp
            parent_write=[]
            class Forbidden:
                def __init__(self,*args):parent_write.append(True);raise AssertionError('parent claim cannot be opened for writing')
            with patch.object(w,'Path',side_effect=paths),patch.object(w,'source_guard'),patch.object(w,'take_bridge_identity',return_value={}),patch.object(w.sys,'argv',['worker']),patch.object(w.os,'environ',env),patch.object(fetch_live_batch,'stage'),patch.object(w.subprocess,'run'),patch.object(w,'private_heads',return_value=['a'*40,'b'*40]),patch.object(w,'history_snapshot',return_value=[]),patch.object(package,'validate_package',return_value=([manifest],[{}],trials,{},None,pin)),patch.object(batch,'stage_photos'),patch.object(history,'admit',return_value=(copy.deepcopy(p.parent),p.revision,{})),patch.object(ports,'parent_reader',return_value=p.read),patch.object(ports,'PrivateFollowupClaim',side_effect=lambda original,*args:p.factory(original)),patch.object(w,'PrivateTrialClaim',Forbidden),patch.object(live_batch_hybrid,'BridgeAdapter',Adapter),patch.object(trial.l2tp,'verify_municipal_routes'),contextlib.redirect_stdout(io.StringIO()):
                result=w.main()
            self.assertEqual(result,0);self.assertEqual(parent_write,[])
            self.assertEqual(p.events.count('create'),1);self.assertEqual(p.events.count('attach'),1)
            self.assertTrue((root/'result.json.enc').exists())

if __name__=='__main__':unittest.main()
