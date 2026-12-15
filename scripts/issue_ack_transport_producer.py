"""Offline producer for a consciously acknowledged single nonvehicle upload.

The caller establishes owner authority, trusted immutable snapshots, and the
full live writer/job fence. No archive I/O, ref change or dispatch is exposed.
"""
from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile

from issue_ack_builder import acknowledged_approvals
from issue_batch_package import validate
from approved_report_batch import MAX_BATCH
from issue_transport_lineage import PATH, ArchiveRevision, LedgerRevision, reuse_coordinates
from live_batch_input import need


@dataclass(frozen=True)
class PreparedUpload:
    archive_base: str
    ledger_base: str
    transport_path: str
    ciphertext: bytes = field(repr=False)
    ciphertext_sha256: str
    blob_oid: str

    def verify_readback(self, *, archive_parent, ledger_parent, child, ledger_now, ciphertext):
        need(archive_parent.commit == self.archive_base and ledger_parent.commit == self.ledger_base,
             'acknowledged upload base changed')
        need(ciphertext == self.ciphertext and hashlib.sha256(ciphertext).hexdigest() == self.ciphertext_sha256,
             'pinned upload readback differs')
        return reuse_coordinates(approved_archive=archive_parent, approved_ledger=ledger_parent,
            live_archive=child, live_ledger=ledger_now, transport_path=self.transport_path,
            pinned_blob_oid=self.blob_oid)


def prepare_upload(package, *, archive_snapshot, ledger_snapshot, transport_path, key_id, seed, password):
    need(isinstance(transport_path, str) and PATH.fullmatch(transport_path)
         and transport_path not in archive_snapshot.entries, 'preselected unused transport path required')
    need(isinstance(password, bytes) and password and b'\0' not in password and b'\n' not in password,
         'transport secret unavailable')
    with Path(package).open('rb') as stream:
        source = stream.read(MAX_BATCH+1)
    need(0<len(source)<=MAX_BATCH, 'source package size refused')
    # Freeze the caller's ZIP once, and avoid writing plaintext outside private temporary storage.
    with tempfile.TemporaryDirectory(prefix='issue-ack-transport-') as temp:
        tmp = Path(temp)
        src, out = tmp/'source.zip', tmp/'approved.zip'
        src.write_bytes(source)
        manifests, photos, _, oids, approvals = validate(src)
        need(len(manifests) == 1 and approvals[0]['kind'] == 'nonvehicle', 'one nonvehicle issue required')
        acked = acknowledged_approvals(manifests, approvals, archive_snapshot=archive_snapshot,
            ledger_snapshot=ledger_snapshot, transport_path=transport_path, photo_oids=oids,
            key_id=key_id, seed=seed, password=password)
        need('acknowledgment' in acked[0]['admission'], 'verified reuse acknowledgment required')
        with zipfile.ZipFile(src) as old, zipfile.ZipFile(out, 'x', zipfile.ZIP_DEFLATED) as new:
            for item in old.infolist():
                data = old.read(item)
                if item.filename == 'manifest.json':
                    head = json.loads(data)
                    head['issueApprovals'] = acked
                    data = json.dumps(head, sort_keys=True).encode()
                new.writestr(item.filename, data)
        mm, pp, _, oo, aa = validate(out)
        need((mm, pp, oo, aa) == (manifests, photos, oids, acked), 'approved payload changed in packaging')
        # Same cipher/KDF as the existing worker. Passphrase travels through stdin, not argv/logs.
        proc = subprocess.run(['openssl','enc','-aes-256-cbc','-pbkdf2','-md','sha256','-iter','200000',
                               '-salt','-in',str(out),'-pass','stdin'], input=password+b'\n',
                              capture_output=True, timeout=45, env={'PATH':os.defpath})
        need(proc.returncode == 0 and proc.stdout.startswith(b'Salted__'), 'transport encryption failed')
        ciphertext = proc.stdout
    oid = hashlib.sha1(f'blob {len(ciphertext)}\0'.encode()+ciphertext, usedforsecurity=False).hexdigest()
    return PreparedUpload(archive_snapshot.commit, ledger_snapshot.commit, transport_path, ciphertext,
                          hashlib.sha256(ciphertext).hexdigest(), oid)
