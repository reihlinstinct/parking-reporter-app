"""Bounded second attachment plan. No create, deletion or reopening an old journal."""
import copy
import hashlib
import io
import json
import re
import subprocess
import tarfile
import tempfile
from pathlib import Path

from PIL import Image,ImageOps,ImageChops,ImageStat
from approved_batch_history import decrypt_claim
from live_batch_input import need,no_duplicates


def sha(raw):return hashlib.sha256(raw).hexdigest()
def gitblob(raw):return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()


def read_json(raw):
    need(len(raw)<=1024*1024,'append provenance JSON too large')
    return json.loads(raw,object_pairs_hook=no_duplicates)


def derivative(raw):
    need(3<=len(raw)<=10*1024*1024,'append source size refused')
    with Image.open(io.BytesIO(raw)) as source:
        need(source.width*source.height<=40_000_000,'append image dimensions refused')
        im=ImageOps.exif_transpose(source).convert('RGB');im.thumbnail((1600,1600))
        output=io.BytesIO();im.save(output,'JPEG',quality=83,optimize=True)
        return output.getvalue()


def validate(plan,photos,read,*,password):
    """read(branch,path,blob) returns exact immutable bytes, never mutable content."""
    need(isinstance(plan,dict) and set(plan)=={'schemaVersion','targetOriginal','case','photos',
         'previousJournalBlob','archiveCommit','ledgerCommit'} and plan['schemaVersion']==2,
         'explicit bounded append plan required')
    need(len(plan['photos'])==20 and len(photos)==20,'exact twenty additional required')
    for k in ['previousJournalBlob','archiveCommit','ledgerCommit']:
        need(re.fullmatch('[0-9a-f]{40}',plan[k]),'append immutable pin refused')
    identity=sha(json.dumps(plan['case'],sort_keys=True).encode())
    journal_path='api-photo-appends/'+identity+'.aesgcm'
    previous=read_json(decrypt_claim(read('archive',journal_path,plan['previousJournalBlob']),password))
    need(previous.get('state')=='complete' and previous.get('noReplay')is True and
         previous.get('plan',{}).get('case')==plan['case'] and
         previous['plan'].get('targetOriginal')==plan['targetOriginal'] and
         len(previous.get('photos',[]))==4 and
         all(x.get('state')=='attached'for x in previous['photos']),
         'previous completed four-photo journal required')
    # Target remains the accepted original case, never another case from an alias.
    need(len({x.get('sha256')for x in previous['photos']})==4 and
         {x.get('sha256')for x in previous['photos']}=={x.get('sha256')for x in previous['plan']['photos']},
         'previous photo receipt binding changed')
    target=read_json(decrypt_claim(read('archive','api-trials/'+plan['targetOriginal']+'.aesgcm',None),password))
    need(target.get('state')=='complete' and target.get('photosAttached')is True and
         target.get('case')==plan['case'] and len(target['manifest']['report']['photos'])==1 and
         target['manifest']['originals'][0]['sha256']==plan['targetOriginal'],
         'accepted original target changed')
    existing={plan['targetOriginal']}|{x['sha256']for x in target['manifest']['report']['photos']}
    existing|={x['sourceOriginal']for x in previous['plan']['photos']}
    existing|={x['sha256']for x in previous['plan']['photos']}
    seen=set();paths=set();total=0
    for n,p in enumerate(plan['photos'],1):
        need(isinstance(p,dict) and set(p)=={'path','sha256','sourceOriginal','reportPath','reportBlob',
             'originalPath','originalBlob','provenance'},'append photo binding refused')
        need(p['path']=='photos/'+str(n)+'.jpg' and
             all(re.fullmatch('[0-9a-f]{64}',p[k])for k in ['sha256','sourceOriginal']) and
             p['sha256']not in existing|seen and p['sourceOriginal']not in existing|seen,
             'duplicate or invalid append photo')
        seen|={p['sha256'],p['sourceOriginal']};paths.add(p['path'])
        need(re.fullmatch(r'reports/[A-Za-z0-9_.-]+/report.json',p['reportPath']) and
             p['originalPath']==p['reportPath'].removesuffix('report.json')+'original.jpg',
             'source archive path refused')
        report=read_json(read('archive',p['reportPath'],p['reportBlob']))
        street=report.get('address',{}).get('street','')
        normalized=re.sub('[^א-ת]','',street)
        need(normalized=='חרלפ' and (report.get('original_sha256')or report.get('photo_sha256'))==p['sourceOriginal'],
             'source is not exact Harlap original')
        raw=read('archive',p['originalPath'],p['originalBlob']);total+=len(raw)
        need(total<=100*1024*1024 and sha(raw)==p['sourceOriginal'],'source original integrity refused')
        outgoing=photos[p['path']]
        need(3<=len(outgoing)<=1024*1024 and outgoing[:3]==b'\xff\xd8\xff' and sha(outgoing)==p['sha256'],
             'approved derivative integrity refused')
        # JPEG encoders differ across pinned Pillow versions. Compare decoded
        # full-frame RGB pixels and dimensions, not encoder byte identity.
        with Image.open(io.BytesIO(derivative(raw)))as expected, Image.open(io.BytesIO(outgoing))as actual:
            need(actual.size==expected.size and
                 max(ImageStat.Stat(ImageChops.difference(expected.convert('RGB'),actual.convert('RGB'))).mean)<=2,
                 'full-frame derivative changed')
        verify_source(p['provenance'],report,p['sourceOriginal'],read,password)
    need(set(photos)==paths,'extra append file refused')
    return copy.deepcopy(plan)


def verify_source(provenance,report,original,read,password):
    need(isinstance(provenance,dict) and provenance.get('kind')in {'api','app','ledger'},
         'source provenance kind refused')
    expected=report.get('submission',{}).get('case',{}).get('WebCaseIdInCRM')
    need(isinstance(expected,str) and bool(expected),'source accepted case missing')
    kind=provenance['kind']
    if kind=='api':
        need(set(provenance)=={'kind','blob'},'API source pin refused')
        claim=read_json(decrypt_claim(read('archive','api-trials/'+original+'.aesgcm',provenance['blob']),password))
        need(claim.get('state')=='complete' and
             (claim.get('photosAttached')is True or claim.get('photoAttached')is True) and
             claim.get('case',{}).get('WebCaseIdInCRM')==expected and
             (claim.get('originalHash')==original or
              any(x['sha256']==original for x in claim.get('manifest',{}).get('originals',[]))),
             'API source not accepted with photo')
    elif kind=='ledger':
        need(set(provenance)=={'kind','blob','key','digest'},'ledger source pin refused')
        ledger=read_json(read('ledger','ledger.json',provenance['blob']))
        entry=ledger['reports'][provenance['key']]
        need(entry['photo_sha256']==original and entry['digest']==provenance['digest'] and
             entry['state']['status']=='complete' and
             entry['state']['case']['WebCaseIdInCRM']==expected,'ledger source incomplete')
    else:
        need(set(provenance)=={'kind','reservationBlob','bundleBlob'},'app source pins refused')
        rid=report['id'];need(re.fullmatch('[A-Za-z0-9_.-]+',rid),'app source identity refused')
        reservation=read_json(read('archive','app-reservations/'+rid+'.json',provenance['reservationBlob']))
        need(reservation.get('no_refile')is True and reservation.get('photo_sha256')==original and
             reservation.get('case',{}).get('WebCaseIdInCRM')==expected,'app reservation changed')
        cipher=read('archive','evidence/'+rid+'-app/live-e2e-private-bundle.tgz.enc',provenance['bundleBlob'])
        need(len(cipher)<=15*1024*1024,'app evidence too large')
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'in').write_bytes(cipher)
            import os
            child=dict(os.environ,TRIAL_DATA_KEY=password.decode())
            subprocess.run(['openssl','enc','-d','-aes-256-cbc','-pbkdf2','-md','sha256','-iter','200000',
                '-in',str(root/'in'),'-out',str(root/'out'),'-pass','env:TRIAL_DATA_KEY'],
                env=child,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
            with tarfile.open(root/'out','r:gz')as archive:
                need(sum(m.size for m in archive.getmembers())<=100*1024*1024,'app archive too large')
                state=read_json(archive.extractfile('live-e2e-submission-state.json').read())
                responses=[read_json(x)for x in archive.extractfile('live-e2e-response-log.jsonl').read(1024*1024+1).splitlines()]
        need(state.get('status')=='complete' and state.get('case',{}).get('WebCaseIdInCRM')==expected,
             'app durable receipt incomplete')
        for endpoint in ['CreateCase','AddFileToCase']:
            matches=[x for x in responses if x.get('endpoint')==endpoint]
            need(len(matches)==1 and matches[0].get('status')==200 and
                 read_json(matches[0]['body'].encode()).get('Success')is True,'app server receipt missing')
