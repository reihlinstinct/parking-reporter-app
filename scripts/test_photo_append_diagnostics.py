import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

import approved_photo_append as app
from approved_batch_history import decrypt_claim

class DiagnosticTests(unittest.TestCase):
    def test_all_phases_encrypt_fixed_values(self):
        password=b'synthetic-password-only'
        with tempfile.TemporaryDirectory() as d:
            evidence=app.PreparationEvidence(d,password)
            for phase in app.PHASES:
                evidence.checkpoint(phase)
                evidence.failed(ValueError('private-token https://private.invalid case-value'))
                raw=(Path(d)/'diagnostic.json.enc').read_bytes()
                self.assertNotIn(b'private-token',raw)
                record=json.loads(decrypt_claim(raw,password))
                self.assertEqual(record,dict(schemaVersion=1,phase=phase,state='stopped',error='input'))
                self.assertFalse((Path(d)/'diagnostic.json.tmp').exists())
    def test_unknown_phase_refuses(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):app.PreparationEvidence(d,b'x'*20).checkpoint('secret-value')
    def test_atomic_failure_retains_previous(self):
        with tempfile.TemporaryDirectory() as d:
            e=app.PreparationEvidence(d,b'x'*20);e.checkpoint('download');before=e.path.read_bytes()
            with patch.object(app.os,'replace',side_effect=OSError('private')):
                with self.assertRaises(OSError):e.checkpoint('decrypt')
            self.assertEqual(e.path.read_bytes(),before)
    def test_checkpoint_failure_prevents_effect(self):
        calls=[]
        class Journal:
            def save(self,r):calls.append('save')
        class Api:
            def request(self,*a,**k):calls.append('traffic')
        def checkpoint(phase):raise OSError('disk')
        with self.assertRaises(OSError):app.execute(dict(photos=[]),Api(),Journal(),lambda:None,checkpoint=checkpoint)
        self.assertEqual(calls,[])
    def test_final_guard_follows_attach_checkpoint(self):
        calls=[]
        class Journal:
            def save(self,r):calls.append('save')
        class Api:
            def request(self,operation,**k):calls.append(operation)
        plan=dict(case={},photos=[dict(path='photos/1.jpg',sha256='a'*64)])
        app.execute(plan,Api(),Journal(),lambda:calls.append('guard'),checkpoint=lambda p:calls.append('checkpoint:'+p))
        at=calls.index('attach');self.assertEqual(calls[at-2:at],['checkpoint:attach','guard'])
    def test_main_prebridge_failures_have_encrypted_evidence(self):
        for phase in ['source_guard','download','decrypt','archive','claim_validation','photo_staging','journal_setup','route_import','bridge_setup']:
            with self.subTest(phase=phase), tempfile.TemporaryDirectory() as d:
                root=Path(d)/'work';password=b'synthetic-password-only'
                original=app.PreparationEvidence.checkpoint
                def checkpoint(e,p):
                    original(e,p)
                    if p==phase:raise ValueError('private-value')
                def local_path(value):
                    return root if value=='/tmp/approved-photo-append' else Path(value)
                def stage(destination,**kw):Path(destination).write_bytes(b'cipher')
                def decrypt(*args,**kw):
                    import zipfile
                    with zipfile.ZipFile(root/'input.zip','w') as z:
                        z.writestr('plan.json','{}');z.writestr('photos/1.jpg',b'photo')
                with patch.dict(app.os.environ,dict(PHOTO_APPEND_CONFIRM='APPEND_APPROVED_PHOTOS_ONCE',TRIAL_DATA_KEY=password.decode(),BATCH_PRIVATE_CONTENTS_TOKEN='synthetic')),  patch.object(app,'Path',side_effect=local_path), patch.object(app.PreparationEvidence,'checkpoint',checkpoint), patch.object(app,'source_guard'), patch.object(app,'stage',side_effect=stage), patch.object(app.subprocess,'run',side_effect=decrypt), patch.object(app,'validate',return_value=dict(case={},photos=[])):
                    self.assertEqual(app.main(),1)
                record=json.loads(decrypt_claim((root/'diagnostic.json.enc').read_bytes(),password))
                self.assertEqual(record['phase'],phase);self.assertEqual(record['state'],'stopped')
    def test_archive_keeps_encrypted_diagnostic(self):
        script=Path(__file__).with_name('archive_photo_append_evidence.sh').read_text()
        self.assertIn('for name in diagnostic.json.enc result.json.enc',script)
        subprocess.run(['bash','-n',str(Path(__file__).with_name('archive_photo_append_evidence.sh'))],check=True)

if __name__=='__main__':unittest.main()
