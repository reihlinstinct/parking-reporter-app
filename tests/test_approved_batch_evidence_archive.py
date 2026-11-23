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
            # GNU tar excludes these names only at the root, not recursively.
            for name in ('nested/history.git/ordinary', 'nested/input.zip.enc',
                         'nested/input.zip/ordinary', 'nested/input.zip.leftover'):
                target = stage / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(b'ordinary nested evidence')
            if mode.startswith('nested:'):
                target = stage / mode.split(':', 1)[1]
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(b'github' + b'_pat_' + b'SYNTHETIC_ONLY_' + b'x' * 68)
            if mode == 'nested-vpn':
                (stage/'nested/history.git/cleanup-key').write_bytes(b'synthetic')
            if mode == 'special': os.mkfifo(stage/'pipe')
            if mode == 'symlink': (stage/'link').symlink_to(stage/'result.json.enc')
            if mode == 'missing-root':
                import shutil
                shutil.rmtree(stage)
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
            self.assertEqual(mode in ('success', 'missing-root'),result.returncode==0,result.stderr)
            if mode!='success':self.assertFalse(cipher.exists());return
            with tarfile.open(fileobj=io.BytesIO(cipher.read_bytes()),mode='r:gz') as archive:
                names=set(archive.getnames())
            self.assertTrue({'./nested/history.git/ordinary', './nested/input.zip.enc',
                             './nested/input.zip/ordinary', './nested/input.zip.leftover'} <= names)
            self.assertTrue({'./history-check.json.enc','./result.json.enc','./bridge-private.stderr','./reports/synthetic/photos/approved.jpg'} <= names)
            self.assertFalse(any(n.startswith('./history.git') or n.startswith('./input.zip') for n in names),names)

    def test_real_inventory_excludes_history_and_all_input_package_variants(self):self.run_archive('success')
    def test_plaintext_partial_cipher_and_stale_cipher_removed_on_each_failure(self):
        for mode in ('tar-fails','encrypt-fails','empty-ciphertext'):
            with self.subTest(mode=mode):self.run_archive(mode)
    def test_credential_and_vpn_config_refusal_removes_stale_cipher(self):
        for mode in ('vpn-config', 'credential-content'):
            with self.subTest(mode=mode): self.run_archive(mode)

    def test_nested_sentinels_and_vpn_config_refuse_stale_cipher(self):
        for mode in ('nested:nested/history.git/response', 'nested:nested/input.zip.enc',
                     'nested:nested/input.zip/response', 'nested:nested/input.zip.leftover',
                     'nested-vpn', 'special', 'symlink', 'missing-root'):
            with self.subTest(mode=mode): self.run_archive(mode)

    def test_workflow_literal_block_runs_both_commands_and_propagates_failures(self):
        lines=(ROOT/'.github/workflows/repository-checks.yml').read_text().splitlines()
        start=next(i for i, line in enumerate(lines) if line.strip() ==
                   '- name: Approved batch archive inventory and failure cleanup (synthetic only)')
        # A plain/folded YAML scalar joins the commands into one shell command.
        self.assertEqual(lines[start+1], '        run: |')
        body=[]
        for line in lines[start+2:]:
            if not line.startswith('          '): break
            body.append(line[10:])
        expected=[['-m', 'unittest', 'discover', '-s', 'tests', '-p', name, '-v']
                  for name in ('test_approved_batch_evidence_archive.py',
                               'test_evidence_credential_guard.py')]
        with tempfile.TemporaryDirectory() as directory:
            base=Path(directory)
            python=base/'python3'
            python.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$CALLS"\n'
                              'case "$*" in *"$FAIL_PATTERN"*) exit 23;; esac\n')
            python.chmod(0o700)
            for failed, count in (('no-match', 2), (expected[0][-2], 1), (expected[1][-2], 2)):
                calls=base/'calls'; calls.unlink(missing_ok=True)
                result=subprocess.run(['bash', '-e', '-c', '\n'.join(body)],
                    env=dict(os.environ, PATH=str(base)+':'+os.environ['PATH'],
                             CALLS=str(calls), FAIL_PATTERN=failed), capture_output=True)
                self.assertEqual(calls.read_text().splitlines(), [' '.join(x) for x in expected[:count]])
                self.assertEqual(result.returncode, 0 if failed == 'no-match' else 23)

    def test_workflow_calls_production_script_and_only_uploads_ciphertext(self):
        text=(ROOT/'.github/workflows/approved-case-batch.yml').read_text()
        self.assertIn('run: bash scripts/archive_approved_batch_evidence.sh',text)
        self.assertIn('path: /tmp/approved-case-batch-evidence.tgz.enc',text)
        ci=(ROOT/'.github/workflows/repository-checks.yml').read_text()
        self.assertIn("python3 -m unittest discover -s tests -p 'test_approved_batch_evidence_archive.py' -v",ci)
