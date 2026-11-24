"""Read-only admission for a fixed parent evidence subtree. No broad hash allowlist."""
import hashlib
import json
import re

from approved_batch_history import decrypt_claim, reconcile
from infrastructure_followup import validate
from live_batch_input import need, no_duplicates
from audit_legacy_history import Snapshot

PARENT_FILES = {'report.json', 'receipt.json', 'reconciliation-summary.json', 'registry-evidence.json',
                'filed-text.txt', 'original.jpg', 'approved.jpg', 'numeric-acknowledgment.json',
                'summary-email.json', 'summary-email.txt', 'summary-email.html'}


class FilteredSnapshot(Snapshot):
    def __init__(self, source, excluded, replacements):
        self.source, self.repo, self.commit = source, source.repo, source.commit
        self.entries = {p: row for p, row in source.entries.items() if p not in excluded}
        self.replacements = replacements
        for path, raw in replacements.items():
            if path in self.entries:
                mode, kind, oid, size = self.entries[path]
                # Synthetic read-only view gets a distinct identity so identical raw bytes at
                # an unrelated historical path cannot disappear through reconcile's seen set.
                self.entries[path] = (mode, kind, hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\x00'+raw).hexdigest(),len(raw))
    def read(self, path, limit=4*1024*1024):
        return self.replacements[path] if path in self.replacements else self.source.read(path, limit)


def admit(snapshots, trials, password, photo_oids, parent_pin, manifest, link):
    """Strict pins come from the encrypted approved package, not an external instruction.

    Remove only the authenticated parent claim and its consistent archived subtree from the
    ordinary conservative check. Every other alias still holds. This returns authenticated
    parent data, never mutates snapshots or any remote claim. It needs separate integration
    review with the worker integration.
    """
    need(len(snapshots) == 2 and all(isinstance(s, Snapshot) for s in snapshots), 'snapshots required')
    need(isinstance(parent_pin, dict) and set(parent_pin) == {'originalSha256', 'claimRevision', 'archiveFolder'},
         'parent pin refused')
    sha, revision, folder = (parent_pin[k] for k in ('originalSha256', 'claimRevision', 'archiveFolder'))
    need(isinstance(sha,str) and re.fullmatch('[a-f0-9]{64}',sha), 'original pin refused')
    need(isinstance(folder,str) and re.fullmatch('reports/[A-Za-z0-9_-]{1,100}',folder), 'parent folder refused')
    claim_path = 'api-trials/'+sha+'.aesgcm'
    slot_path = 'infrastructure-followups/'+sha+'.aesgcm'
    need(all(slot_path not in s.entries for s in snapshots), 'followup already held')
    source = snapshots[0]
    need(claim_path in source.entries and source.entries[claim_path][2] == revision,
         'parent claim revision mismatch')
    raw = source.read(claim_path)
    parent = json.loads(decrypt_claim(raw,password), object_pairs_hook=no_duplicates)
    approved, _, original_sha = validate(parent,revision,manifest,link)
    need(original_sha == sha, 'parent original mismatch')
    # Authenticate the archive root by equality with the authoritative decrypted receipt.
    receipt_path=folder+'/receipt.json'
    need(json.loads(source.read(receipt_path), object_pairs_hook=no_duplicates) == parent, 'parent archive receipt mismatch')
    report=json.loads(source.read(folder+'/report.json'), object_pairs_hook=no_duplicates)
    need(report.get('original_sha256') == sha and
         report.get('submission',{}).get('case') == parent['case'] and
         report.get('approved_description') == parent['manifest']['report']['text'],
         'parent archive metadata mismatch')
    need(hashlib.sha256(source.read(folder+'/original.jpg',25*1024*1024)).hexdigest()==sha,
         'parent original bytes mismatch')
    outgoing=parent['manifest']['report']['photos'][0]['sha256']
    need(hashlib.sha256(source.read(folder+'/approved.jpg',25*1024*1024)).hexdigest()==outgoing,
         'parent approved photo bytes mismatch')
    # Remove only exact parent claim, matching receipt and verified photo bytes. Other
    # parent documents remain scanned, with only known parent-photo provenance fields redacted.
    excluded={claim_path,receipt_path,folder+'/original.jpg',folder+'/approved.jpg'}
    replacements={}
    for path in source.entries:
        if not path.startswith(folder+'/'): continue
        suffix=path[len(folder)+1:]
        need(suffix in PARENT_FILES, 'unknown parent archive member')
        if suffix not in {'report.json','summary-email.json'}: continue
        doc=json.loads(source.read(path), object_pairs_hook=no_duplicates)
        if suffix=='report.json':
            need(doc.get('original_sha256')==sha, 'parent report identity changed')
            doc['original_sha256']='verified-parent-evidence'
            if 'summary_email' in doc:
                need(doc['summary_email'].get('original_sha256')==sha, 'parent summary mismatch')
                doc['summary_email']['original_sha256']='verified-parent-evidence'
        else:
            need(doc.get('original_sha256')==sha, 'parent summary identity changed')
            doc['original_sha256']='verified-parent-evidence'
        replacements[path]=json.dumps(doc,sort_keys=True).encode()
    filtered=[]
    for snapshot in snapshots:
        for path in excluded | set(replacements):
            if path in snapshot.entries:
                need(snapshot.entries[path] == source.entries[path], 'conflicting parent archive copy')
        # An existing extension for any identity is scanned by ordinary history in integration.
        filtered.append(FilteredSnapshot(snapshot,excluded,replacements))
    # Keep archive sentinel presence when the parent was the only report in synthetic history.
    need(any(p.startswith('reports/') for p in filtered[0].entries), 'additional archive history required')
    result=reconcile(filtered,trials,password,photo_oids)
    return parent, revision, result
