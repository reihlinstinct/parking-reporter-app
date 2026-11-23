"""Real synthetic archive inventory and production shell cleanup failures."""
from pathlib import Path
import io
import os
import subprocess
import tarfile
import tempfile
import unittest
ROOT = Path(__file__).resolve().parents[1]

class EvidenceArchiveTest(unittest.TestCase):
    def run_archive(self, mode):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp); stage = base/'stage'; stage.mkdir()
            (stage/'history.git/objects').mkdir(parents=True)
            (stage/'history.git/objects/private-history').write_text('excluded canary')
            for name in ('input.zip', 'input.zip.enc', 'input.zip.leftover'):
                (stage/name).write_text('excluded input canary')
            (stage/'reports/synthetic/photos').mkdir(parents=True)
            (stage/'reports/synthetic/photos/approved.jpg').write_bytes(b'synthetic-photo')
            for name in ('history-check.json.enc', 'result.json.enc', 'bridge-private.stderr'):
                (stage/name).write_text('needed synthetic evidence')
            if mode == 'vpn-config': (stage/'ipsec.secrets').write_text('synthetic-private-config')
            if mode == 'credential-content': (stage/'response.json').write_text('synthetic-current-vpn-secret')
            plain = base/'evidence.tgz'; cipher = base/'evidence.tgz.enc'
            # A stale prior artifact must not escape a later failed attempt.
            cipher.write_bytes(b'stale ciphertext')
            tools = base/'bin'; tools.mkdir()
            enc = tools/'openssl'; enc.write_text('''#!/usr/bin/env python3
import os,sys,shutil
args=sys.argv
src=args[args.index('-in')+1]; dst=args[args.index('-out')+1]
mode=os.environ['SYNTHETIC_MODE']
if mode == 'encrypt-fails':
 open(dst,'wb').write(b'partial');sys.exit(1)
if mode == 'empty-ciphertext':open(dst,'wb').close()
else:shutil.copyfile(src,dst)
''');enc.chmod(0o700)
            shred = tools/'shred';shred.write_text('#!/bin/sh\nrm -f "$2"\n');shred.chmod(0o700)
            if mode == 'tar-fails':
                tar = tools/'tar';tar.write_text('#!/bin/sh\ntouch "$2"\nexit 1\n');tar.chmod(0o700)
            script = (ROOT/'scripts/archive_approved_batch_evidence.sh').read_text()
            script = script.replace('/tmp/approved-case-batch-evidence.tgz',str(plain)).replace('/tmp/approved-case-batch',str(stage))
            result = subprocess.run(['bash','-c',script],env=dict(os.environ,PATH=str(tools)+':'+os.environ['PATH'],SYNTHETIC_MODE=mode,TRIAL_DATA_KEY='fixture-crypto-key-not-in-evidence',VPN_L2TP_PASSWORD='synthetic-current-vpn-secret'),capture_output=True)
            self.assertFalse(plain.exists(),result.stderr)
            self.assertEqual(mode=='success',result.returncode==0,result.stderr)
            if mode!='success':self.assertFalse(cipher.exists());return
            with tarfile.open(fileobj=io.BytesIO(cipher.read_bytes()),mode='r:gz') as archive:
                names=set(archive.getnames())
            self.assertTrue({'./history-check.json.enc','./result.json.enc','./bridge-private.stderr','./reports/synthetic/photos/approved.jpg'} <= names)
            self.assertFalse(any(n.startswith('./history.git') or n.startswith('./input.zip') for n in names),names)

    def test_real_inventory_excludes_history_and_all_input_package_variants(self):self.run_archive('success')
    def test_plaintext_partial_cipher_and_stale_cipher_removed_on_each_failure(self):
        for mode in ('tar-fails','encrypt-fails','empty-ciphertext'):
            with self.subTest(mode=mode):self.run_archive(mode)
    def test_credential_and_vpn_config_refusal_removes_stale_cipher(self):
        for mode in ('vpn-config', 'credential-content'):
            with self.subTest(mode=mode): self.run_archive(mode)

    def test_workflow_calls_production_script_and_only_uploads_ciphertext(self):
        text=(ROOT/'.github/workflows/approved-case-batch.yml').read_text()
        self.assertIn('run: bash scripts/archive_approved_batch_evidence.sh',text)
        self.assertIn('path: /tmp/approved-case-batch-evidence.tgz.enc',text)
        ci=(ROOT/'.github/workflows/repository-checks.yml').read_text()
        self.assertIn("python3 -m unittest discover -s tests -p 'test_approved_batch_evidence_archive.py' -v",ci)
