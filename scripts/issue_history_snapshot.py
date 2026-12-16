"""Inactive fail-closed snapshot adapter prototype, never a submission permission.

Every target-photo occurrence must be correlated to authenticated canonical manifests.
Unrecognized aliases refuse. Caller still verifies both live refs and fences writers.
"""
import hashlib
import json
from pathlib import PurePosixPath
from approved_batch_history import decrypt_claim, collect_releases, release_identity, PHOTOS, SCOPES, MAX_TOTAL
from audit_legacy_history import Snapshot
from live_batch_input import need, no_duplicates
from issue_claim_history import inspect
from issue_archive_alias import correlate, correlate_accepted_archive
from bound_issue_input import bind


def contains(value, wanted):
    if isinstance(value, str): return value in wanted
    if isinstance(value, dict): return any(contains(k,wanted) or contains(v,wanted) for k,v in value.items())
    if isinstance(value, list): return any(contains(v,wanted) for v in value)
    return False


def scan(snapshots, original_sha, outgoing_sha, current_identity, password, *, key_id, seed, photo_oids, allow_unclaimed=False, stable_issue_id=None, current_kind=None, transport_path=None):
    need(len(snapshots)==2 and all(isinstance(s,Snapshot) for s in snapshots), 'both immutable snapshots required')
    need('ledger.json' in snapshots[1].entries, 'legacy ledger missing')
    need(type(allow_unclaimed) is bool, 'fresh evidence mode refused')
    stable_held=False
    # Authenticated owner releases in this journal scope lift only the named claim's
    # hold; the claim record stays untouched and remains evidence. Fail closed otherwise.
    released=collect_releases(snapshots, password, prefix='api-issues/')
    wanted={original_sha,outgoing_sha};rows=[];total=0;claim_results=[];relevant=[];authenticated=[];sibling_claims=[];streetlight_claims=[]
    need(set(photo_oids)==wanted and all(isinstance(x,str) and len(x)==40 and
         all(c in '0123456789abcdef' for c in x) for x in photo_oids.values()),
         'validated photo object ids required')
    for snapshot in snapshots:
        _,ledger=snapshot.document('ledger.json') if 'ledger.json' in snapshot.entries else (None,None)
        if ledger is not None:
            need(ledger.get('version')==1 and isinstance(ledger.get('reports'),dict) and
                 isinstance(ledger.get('photos'),dict),'legacy ledger schema unavailable')
    for index,snapshot in enumerate(snapshots):
        for path,(mode,kind,oid,size) in sorted(snapshot.entries.items()):
            if release_identity(path, prefix='api-issues/') is not None:
                continue  # Validated in collect_releases; never indexed as evidence.
            scope=path.startswith(SCOPES)
            claim=path.startswith('api-trials/') and path.endswith('.aesgcm')
            issue=path.startswith('api-issues/') and path.endswith('.aesgcm')
            document=path.endswith('.json') and (scope or '/' not in path) and path!='addresses.json'
            # New identity journals need a dedicated authenticated reader before activation.
            need(not path.startswith('api-issues/') or issue, 'issue journal path unavailable')
            need(path!='journal/live-batch.sqlite.aesgcm','live journal unresolved')
            photo=scope and path.lower().endswith(PHOTOS) and oid in set(photo_oids.values())
            if photo:
                need(mode in ('100644','100755') and kind=='blob','historical photo refused')
                need(hashlib.sha256(snapshot.read(path,25*1024*1024)).hexdigest() in wanted,
                     'historical photo object mismatch')
                # Require its folder's canonical pair, even if the JSON omitted the hash.
                relevant.append((index,path,None));rows.append([index,path,oid]);continue
            if not(claim or issue or document): continue
            need(mode in ('100644','100755') and kind=='blob' and 0<=size<=1024*1024,'history object refused')
            total+=size;need(total<=MAX_TOTAL,'history capacity refused')
            raw=snapshot.read(path,1024*1024)
            decoded=decrypt_claim(raw,password) if claim or issue else raw
            value=json.loads(decoded,object_pairs_hook=no_duplicates,
                             parse_constant=lambda _:(_ for _ in ()).throw(ValueError('invalid history')))
            hit=contains(value,wanted) or (claim and PurePosixPath(path).stem in wanted)
            rows.append([index,path,oid])
            if issue:
                need(isinstance(value,dict) and value.get('schemaVersion')==3 and value.get('noReplay') is True and
                     isinstance(value.get('issue'),dict) and isinstance(value.get('record'),dict),
                     'issue journal schema unavailable')
                binding=value['issue'];record=value['record']
                need(record.get('schemaVersion')==1 and record.get('noReplay') is True and
                     record.get('state') in {'reserved','creating','created','attaching','complete'},
                     'issue journal state unavailable')
                need(binding.get('issueIdentity')==PurePosixPath(path).stem,'issue journal identity mismatch')
                need(binding.get('keyId')==key_id,'historical identity key version unavailable')
                expected=bind(record['manifest'],key_id=key_id,seed=seed,kind=binding.get('kind'),
                              stable_issue_id=binding.get('stableIssueId'))
                need(all(binding.get(k)==v for k,v in expected.items()),'historical issue binding mismatch')
                released_claim = PurePosixPath(path).stem in released
                if not released_claim and stable_issue_id is not None and binding.get('kind') == 'nonvehicle' and binding.get('stableIssueId') == stable_issue_id:
                    stable_held=True
                same_original=any(x['sha256']==original_sha for x in record['manifest']['originals'])
                need(not hit or same_original,'authenticated original claim missing: unmatched issue evidence alias')
                if same_original:
                    authenticated.append(record)
                    claim_results.append(dict(sameIssueHeld=(not released_claim) and PurePosixPath(path).stem==current_identity))
                # Different verified issue: evidence-only reuse. The immutable snapshot digest
                # still binds the full encrypted object, including any uncertain state.
                continue
            if not hit: continue
            if claim and PurePosixPath(path).stem==original_sha:
                result=inspect(raw,password,original_sha,current_identity,key_id=key_id,seed=seed,current_kind=current_kind)
                claim_results.append(result)
                if current_kind == 'vehicle' and result.get('completedStreetlight') is True:
                    streetlight_claims.append(value)
            elif claim and current_kind == 'vehicle':
                sibling_claims.append((PurePosixPath(path).stem,value))
            else:
                # Until exact report/receipt/ledger alias correlation is implemented, refuse
                # rather than treating a known hash or matching folder as harmless evidence.
                relevant.append((index,path,value))
    # Multi-photo completion is persisted to every original's raw claim. Only
    # an exact copy of the already authenticated complete record at a declared
    # sibling original is an alias; a different or uncertain record stays held.
    for identity,value in sibling_claims:
        need(any(value == record and any(p['sha256'] == identity for p in record['manifest']['originals'])
                 for record in streetlight_claims), 'historical sibling claim unresolved')
    # Resolve only exact archived complete records against authenticated slots. Unknown
    # aliases, app journals and ledger pointers still refuse rather than infer equivalence.
    for snapshot in snapshots:
        path='api-trials/'+original_sha+'.aesgcm'
        if path not in snapshot.entries: continue
        value=json.loads(decrypt_claim(snapshot.read(path,1024*1024),password),object_pairs_hook=no_duplicates)
        authenticated.extend(value['cases'].values() if value.get('schemaVersion')==2 else [value])
    verified_streetlight_archives = []
    for index,path,value in relevant:
        parts=PurePosixPath(path).parts
        parent=PurePosixPath(*parts[:2])
        need(len(parts)>=3 and parts[0]=='reports' and len(parent.parts)==2,
             'legacy archive aliases unresolved')
        snapshot=snapshots[index]
        report_path=str(parent/'report.json')
        candidates=[str(parent/name) for name in ('receipt.json','accepted-claim.json')
                    if str(parent/name) in snapshot.entries]
        need(report_path in snapshot.entries and len(candidates)==1,
             'archive canonical pair missing or ambiguous')
        receipt_path=candidates[0]
        report=json.loads(snapshot.read(report_path),object_pairs_hook=no_duplicates)
        receipt=json.loads(snapshot.read(receipt_path),object_pairs_hook=no_duplicates)
        matching=[r for r in authenticated if r==receipt]
        need(len(matching)>=1,'archive receipt not authenticated')
        accepted=PurePosixPath(receipt_path).name=='accepted-claim.json'
        binding=(correlate_accepted_archive if accepted else correlate)(
            report,receipt,matching[0],original_sha)
        streetlight = any(receipt == record for record in streetlight_claims)
        if accepted:
            photo_path=str(parent/report['photo']) if isinstance(report.get('photo'),str) else ''
            permitted={'original.png','original.jpg','original.jpeg'}
            if report.get('status')=='filed_photos_attached':
                permitted={receipt['manifest']['originals'][0]['path']}
                # Legacy scalar photo anchors the first original; authenticate the
                # currently scanned pair against its own exact nested path.
                matching_originals=[o for o in receipt['manifest']['originals'] if o['sha256']==original_sha]
                need(len(matching_originals)==1,'accepted archive original ambiguous')
                photo_path=str(parent/matching_originals[0]['path'])
            need(report.get('photo') in permitted and
                 photo_path in snapshot.entries and
                 hashlib.sha256(snapshot.read(photo_path,25*1024*1024)).hexdigest()==original_sha,
                 'accepted archive original photo binding differs')
        if path not in {report_path,receipt_path} and value is not None:
            need(PurePosixPath(path).name=='summary-email.json' and
                 value.get('original_sha256')==original_sha and
                 value.get('canonical_webcase')==binding['webCase'],
                 'ancillary archive alias unresolved')
        # Every tracked photo in that folder must match authenticated evidence. Never
        # assume an unrelated image under an accepted report is harmless.
        originals={x['sha256'] for x in receipt['manifest']['originals']}
        outgoing={x['sha256'] for x in receipt['manifest']['report']['photos']}
        for photo_path,entry in snapshot.entries.items():
            if not PurePosixPath(photo_path).is_relative_to(parent) or not photo_path.lower().endswith(PHOTOS): continue
            if accepted and report.get('status')=='filed_photos_attached':
                relative=str(PurePosixPath(photo_path).relative_to(parent))
                expected={p['path']:p['sha256'] for p in receipt['manifest']['originals']+receipt['manifest']['report']['photos']}
                need(relative in expected and hashlib.sha256(snapshot.read(photo_path,25*1024*1024)).hexdigest()==expected[relative],
                     'nested archive photo not authenticated')
            need(hashlib.sha256(snapshot.read(photo_path,25*1024*1024)).hexdigest() in originals|outgoing,
                 'archive photo not authenticated')
        if streetlight:
            # A completed claim does not prove its evidence exists in the archive.
            # Multi-photo archives must retain every declared original and attachment
            # at the exact authenticated path, not just any photo that triggered a hit.
            need(accepted, 'canonical streetlight archive receipt missing')
            if report.get('status') == 'filed_photos_attached':
                for evidence in receipt['manifest']['originals'] + receipt['manifest']['report']['photos']:
                    evidence_path = str(parent/evidence['path'])
                    need(evidence_path in snapshot.entries and
                         hashlib.sha256(snapshot.read(evidence_path,25*1024*1024)).hexdigest() == evidence['sha256'],
                         'canonical streetlight archive photo binding differs')
            verified_streetlight_archives.append((receipt, parent))
    for record in streetlight_claims:
        # The same folder may appear on both immutable snapshot refs. Two different
        # qualifying folders for one claim are ambiguous, even if their data matches.
        need(len({parent for receipt,parent in verified_streetlight_archives if receipt == record}) == 1,
             'canonical streetlight archive missing or ambiguous')
    need(type(allow_unclaimed) is bool,'fresh issue mode refused')
    need(bool(claim_results) or (allow_unclaimed and not relevant),
         'authenticated original claim missing')
    archive, ledger = snapshots
    digest=hashlib.sha256(json.dumps(dict(version=3,archiveCommit=archive.commit,
        ledgerCommit=ledger.commit,transportPath=transport_path,rows=rows),
        sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return dict(snapshot=digest,reused=bool(claim_results),sameIssueHeld=stable_held or any(r['sameIssueHeld'] for r in claim_results))
