"""Inactive version-3 package reader for exact approved issue envelopes.

Uses the existing byte/signature/EXIF checks for every actual original and outgoing image.
No default upgrade from a legacy batch, no fake plate or inferred acknowledgment.
"""
import json
import zipfile
from pathlib import Path
import os
import re
import hashlib
from approved_report_batch import MAX_BATCH,MAX_JSON,LIMIT,CASE_NAME,HEX,check_archive,validate_case,history_trials
from live_batch_input import need,no_duplicates


def validate(path, *, recovery=False):
    path=Path(path);need(0<path.stat().st_size<=MAX_BATCH,'issue package size refused')
    with zipfile.ZipFile(path) as archive:
        indexes=check_archive(archive,MAX_BATCH)
        need('manifest.json' in indexes and indexes['manifest.json'].file_size<=MAX_JSON,'issue package manifest unavailable')
        head=json.loads(archive.read('manifest.json'),object_pairs_hook=no_duplicates,
                        parse_constant=lambda _:(_ for _ in ()).throw(ValueError('invalid issue JSON')))
        need(isinstance(head,dict) and set(head)==({'schemaVersion','cases','issueApprovals','recovery'} if recovery else
                         {'schemaVersion','cases','issueApprovals'}) and
             type(head['schemaVersion']) is int and head['schemaVersion']==3 and
             isinstance(head['cases'],list) and 1<=len(head['cases'])<=LIMIT and
             isinstance(head['issueApprovals'],list) and len(head['issueApprovals'])==len(head['cases']),
             'explicit issue package schema required')
        count=len(head['cases'])
        if recovery:
            from held_issue_recovery import validate_recovery
            need(count == 1, 'single recovery report required')
            validate_recovery(head['recovery'])
        for name in indexes:
            need(name=='manifest.json' or (CASE_NAME.match(name) and int(CASE_NAME.match(name).group(1))<count),
                 'unexpected issue package content')
        manifests=[];outgoing=[];object_ids={};seen=set();report_ids=set()
        for i,(pin,approval) in enumerate(zip(head['cases'],head['issueApprovals'])):
            need(isinstance(pin,dict) and set(pin)=={'trialSha256','originalSha256','outgoingSha256'} and
                 all(isinstance(v,str) and HEX.fullmatch(v) for v in pin.values()),'issue package pin refused')
            manifest,photos=validate_case(archive,indexes,pin,f'cases/{i:03d}/',object_ids)
            report_id=manifest['report']['reportId']
            need(isinstance(report_id,str) and re.fullmatch('[A-Za-z0-9_-]{1,80}',report_id) and
                 report_id not in report_ids,'duplicate or invalid report id')
            report_ids.add(report_id)
            need(isinstance(approval,dict) and set(approval)=={'kind','stableIssueId','admission'} and
                 approval['kind'] in {'vehicle','nonvehicle'} and
                 ((approval['kind']=='vehicle' and approval['stableIssueId'] is None) or
                  (approval['kind']=='nonvehicle' and isinstance(approval['stableIssueId'],str))) and
                 isinstance(approval['admission'],dict),'explicit issue approval required')
            identity=approval['admission'].get('issueIdentity')
            need(isinstance(identity,str) and HEX.fullmatch(identity) and identity not in seen,
                 'duplicate or invalid issue identity')
            seen.add(identity);manifests.append(manifest);outgoing.append(photos)
    result = manifests,outgoing,history_trials(manifests),object_ids,head['issueApprovals']
    return (*result, head['recovery']) if recovery else result


def stage_photos(root,manifests,outgoing):
    """Stage exact derivatives; shared evidence is permitted only by explicit issue mode.

    Unlike legacy vehicle group declarations, issue identity uniqueness is enforced by the
    version-3 reader/controller. Every file still gets a distinct owned report directory.
    """
    root=Path(root)
    need(root.is_dir() and not root.is_symlink() and root.resolve()==root.absolute() and
         not root.stat().st_mode & 0o077,'private issue staging required')
    need(len(manifests)==len(outgoing),'issue photo inventory refused')
    ids=set()
    for m,photos in zip(manifests,outgoing):
        report=m['report'];rid=report['reportId']
        need(re.fullmatch('[A-Za-z0-9_-]{1,80}',rid) and rid not in ids,'issue report id refused')
        ids.add(rid)
        need(set(photos)=={p['path'] for p in report['photos']} and
             all(hashlib.sha256(photos[p['path']]).hexdigest()==p['sha256'] for p in report['photos']),
             'issue staged photo changed')
    for m,photos in zip(manifests,outgoing):
        base=root/'reports'/m['report']['reportId']
        need(all(not p.is_symlink() for p in (base,*base.parents)),'issue staging link refused')
        (base/'photos').mkdir(mode=0o700,parents=True,exist_ok=False)
        for name,data in photos.items():
            fd=os.open(base/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
            with os.fdopen(fd,'wb') as stream:
                stream.write(data);stream.flush();os.fsync(stream.fileno())
