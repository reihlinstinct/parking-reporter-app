"""One explicit encrypted append plan. Never creates cases or edits original claims."""
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import zipfile
import urllib.request
from datetime import datetime, timezone
from approved_batch_history import decrypt_claim
from approved_batch_worker import source_guard as batch_source_guard

def source_guard(env):
    def read(path, values):
        from submission_branch import github_read
        result=github_read(path,values)
        if path.startswith('/commits/') and 'check-runs'in path:
            need(result.get('total_count')==len(result.get('check_runs',[])), 'source inventory incomplete')
            result['check_runs']=[r for r in result['check_runs']if r.get('name')not in {'append-source','append-photos'}]
            result['total_count']=len(result['check_runs'])
        return result
    batch_source_guard(env,read=read)
    if env.get('PHOTO_APPEND_CONFIRM')=='APPEND_TWENTY_MORE_ONCE':
        from submission_branch import github_read
        status=github_read('/commits/'+env['GITHUB_SHA']+'/status?per_page=100',env)
        need(status.get('total_count')==len(status.get('statuses',[])) and
             bool(status['statuses']) and status.get('state')=='success' and
             all(x.get('state')=='success'for x in status['statuses']),
             'bounded append legacy review status not green')
from fetch_live_batch import stage, NoRedirect
from live_batch_hybrid import BridgeAdapter
from live_batch_input import need, no_duplicates
from supervised_api_trial import PrivateTrialClaim, encrypt_record, attachable_receipt


PHASES = frozenset({'source_guard','download','decrypt','archive','claim_validation',
    'photo_staging','journal_setup','route_import','bridge_setup','journal_reserve','guard','login','journal_intent',
    'attach','journal_ack','journal_complete','complete'})

class PreparationEvidence:
    """Encrypted fixed-vocabulary checkpoints, never exception text or private values."""
    def __init__(self, root, password):
        self.path=Path(root)/'diagnostic.json.enc';self.password=password;self.phase='source_guard'
    def checkpoint(self, phase):
        need(phase in PHASES,'diagnostic phase refused')
        self.phase=phase;self._save('entered','none')
    def _save(self, state, error):
        raw=encrypt_record(dict(schemaVersion=1,phase=self.phase,state=state,error=error),self.password)
        temp=self.path.with_suffix('.tmp')
        with temp.open('wb') as out:
            out.write(raw);out.flush();os.fsync(out.fileno())
        os.replace(temp,self.path)
    def failed(self, error):
        # Class names and exception attributes can be attacker controlled. Emit only constants.
        import urllib.error
        code=('http' if isinstance(error,urllib.error.HTTPError) else
              'timeout' if isinstance(error,TimeoutError) else
              'input' if isinstance(error,(ValueError,KeyError,TypeError)) else
              'process' if isinstance(error,subprocess.SubprocessError) else
              'os' if isinstance(error,OSError) else 'unexpected')
        self._save('stopped',code)

def read_claim(original, env):
    need(re.fullmatch('[0-9a-f]{64}', original) is not None, 'original refused')
    request = urllib.request.Request('https://api.github.com/repos/reihlinstinct/parking-reports/contents/api-trials/'+original+'.aesgcm?ref=main', headers={'Authorization':'Bearer '+env['BATCH_PRIVATE_CONTENTS_TOKEN'], 'Accept':'application/vnd.github.raw+json'})
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=45) as response:
        raw = response.read(1024*1024+1)
    need(len(raw)<=1024*1024, 'claim too large')
    return json.loads(decrypt_claim(raw, env['TRIAL_DATA_KEY'].encode()), object_pairs_hook=no_duplicates)


def validate(plan, photos, claim_read):
    need(isinstance(plan,dict) and set(plan)=={'schemaVersion','targetOriginal','case','photos'}, 'plan refused')
    need(plan['schemaVersion']==1 and attachable_receipt(plan['case']), 'case refused')
    target=claim_read(plan['targetOriginal'])
    need(any(x['sha256']==plan['targetOriginal']for x in target['manifest']['originals']), 'target original refused')
    need(target.get('state')=='complete' and target.get('photosAttached') is True and target.get('case')==plan['case'], 'accepted target receipt required')
    items=plan['photos'];need(isinstance(items,list) and 1<=len(items)<=4, 'photo count refused')
    need(len(target['manifest']['report']['photos'])+len(items)<=5, 'five total cap exceeded')
    seen=set();paths=set()
    existing={p['sha256'] for p in target['manifest']['report']['photos']}
    for index,p in enumerate(items,1):
        need(isinstance(p,dict) and set(p)=={'path','sha256','sourceOriginal'}, 'photo shape refused')
        need(p['path']=='photos/'+str(index)+'.jpg' and re.fullmatch('[0-9a-f]{64}',p['sha256']) is not None,'photo pin refused')
        need(p['sha256'] not in seen|existing and p['sourceOriginal']!=plan['targetOriginal'],'duplicate append refused')
        seen.add(p['sha256']);paths.add(p['path']);data=photos[p['path']]
        need(3<=len(data)<=10*1024*1024 and data[:3]==b'\xff\xd8\xff' and hashlib.sha256(data).hexdigest()==p['sha256'],'photo content refused')
        claim=claim_read(p['sourceOriginal'])
        need(claim.get('state')=='complete' and claim.get('photosAttached') is True and any(x['sha256']==p['sourceOriginal']for x in claim['manifest']['originals']) and any(x['sha256']==p['sha256']for x in claim['manifest']['report']['photos']), 'source evidence refused')
    need(set(photos)==paths,'extra photos refused')
    return copy.deepcopy(plan)


def execute(plan, api, journal, guard, now=lambda:datetime.now(timezone.utc).isoformat(), checkpoint=lambda phase:None):
    frozen=json.dumps(plan,sort_keys=True,allow_nan=False)
    original_guard=guard
    def guard():
        need(json.dumps(plan,sort_keys=True,allow_nan=False)==frozen,'append plan changed')
        original_guard()
    guard()
    record=dict(schemaVersion=1,plan=copy.deepcopy(plan),state='reserved',noReplay=True,photos=[dict(sha256=p['sha256'],state='pending')for p in plan['photos']])
    checkpoint('journal_reserve');journal.save(copy.deepcopy(record));checkpoint('guard');guard();checkpoint('login');api.request('login')
    for i,p in enumerate(plan['photos']):
        checkpoint('guard');guard();record['state']='attaching';record['photos'][i]['state']='attaching';record['photos'][i]['attemptedAt']=now();checkpoint('journal_intent');journal.save(copy.deepcopy(record))
        checkpoint('attach')
        guard()  # Last potentially slow diagnostic write precedes the final guard.
        api.request('attach',case=plan['case'],photo=dict(path=p['path'],sha256=p['sha256']))
        record['photos'][i].update(state='attached',acceptedAt=now());checkpoint('journal_ack');journal.save(copy.deepcopy(record))
    record['state']='complete';checkpoint('journal_complete');journal.save(copy.deepcopy(record));return record


def main():
    env=os.environ;root=Path('/tmp/approved-photo-append');adapter=None;evidence=None
    try:
        bounded=env.get('PHOTO_APPEND_CONFIRM')=='APPEND_TWENTY_MORE_ONCE'
        need(bounded or env.get('PHOTO_APPEND_CONFIRM')=='APPEND_APPROVED_PHOTOS_ONCE','approval refused')
        os.umask(0o077);root.mkdir(mode=0o700,exist_ok=False)
        evidence=PreparationEvidence(root,env['TRIAL_DATA_KEY'].encode())
        evidence.checkpoint('source_guard');source_guard(env)
        evidence.checkpoint('download')
        stage(root/'input.zip.enc',env=env)
        evidence.checkpoint('decrypt')
        subprocess.run(['openssl','enc','-d','-aes-256-cbc','-pbkdf2','-md','sha256','-iter','200000','-in',str(root/'input.zip.enc'),'-out',str(root/'input.zip'),'-pass','env:TRIAL_DATA_KEY'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        evidence.checkpoint('archive')
        with zipfile.ZipFile(root/'input.zip')as z:
            names=z.namelist();need(len(names)==len(set(names)) and 2<=len(names)<=(21 if bounded else 5) and sum(x.file_size for x in z.infolist())<=41*1024*1024,'archive refused')
            need('plan.json'in names and all(n=='plan.json'or re.fullmatch(r'photos/(?:[1-9]|1[0-9]|20)\.jpg' if bounded else r'photos/[1-4]\.jpg',n)for n in names),'archive paths refused')
            plan=json.loads(z.read('plan.json'),object_pairs_hook=no_duplicates);photos={n:z.read(n)for n in names if n!='plan.json'}
        evidence.checkpoint('claim_validation')
        context=None
        if bounded:
            from bounded_append_context import Context
            from bounded_photo_append import validate as validate_bounded
            context=Context(plan,env)
            plan=validate_bounded(plan,photos,context.read,password=env['TRIAL_DATA_KEY'].encode())
            context.cache.clear()
        else:
            plan=validate(plan,photos,lambda sha:read_claim(sha,env))
        evidence.checkpoint('photo_staging')
        for path,data in photos.items():
            p=root/path;p.parent.mkdir(mode=0o700,exist_ok=True);p.write_bytes(data)
        # One durable slot per target case: another plan cannot silently bypass an uncertain append.
        evidence.checkpoint('journal_setup')
        identity=hashlib.sha256(json.dumps(plan['case'],sort_keys=True).encode()).hexdigest()
        remote=PrivateTrialClaim(identity,env['BATCH_PRIVATE_CONTENTS_TOKEN'],env['TRIAL_DATA_KEY'].encode());remote.url='https://api.github.com/repos/reihlinstinct/parking-reports/contents/api-photo-appends/'+identity+'.aesgcm'
        class EvidenceJournal:
            def save(self, record):
                remote.save(record)
                (root/'result.json.enc').write_bytes(encrypt_record(record,env['TRIAL_DATA_KEY'].encode()))
        journal=context.journal(plan,root) if bounded else EvidenceJournal()
        evidence.checkpoint('route_import')
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from trial.l2tp import verify_municipal_routes
        def guard():
            source_guard(env);verify_municipal_routes()
            if context is not None:context.check()
        evidence.checkpoint('bridge_setup')
        cp=Path('app/build/batch-bridge/classpath.txt').read_text().strip()
        child={k:env[k]for k in ['PATH','JAVA_HOME','J106_SUBSCRIPTION_KEY','J106_APP_USERNAME','J106_APP_PASSWORD']if k in env};child.update(PHOTO_APPEND_AUTHORIZED=env['PHOTO_APPEND_CONFIRM'],BATCH_PRIVATE_ROOT=str(root))
        with (root/'bridge-private.stderr').open('wb')as error:
            adapter=BridgeAdapter(['java','-cp',cp,'io.github.reihlinstinct.reporter.municipal.ApprovedPhotoAppendBridge'],child,error)
            result=execute(plan,adapter,journal,guard,checkpoint=evidence.checkpoint)
        evidence.checkpoint('complete')
        (root/'result.json.enc').write_bytes(encrypt_record(result,env['TRIAL_DATA_KEY'].encode()));print('APPROVED_PHOTO_APPEND_COMPLETE')
        return 0
    except BaseException as error:
        if evidence is not None:
            try:evidence.failed(error)
            except BaseException:pass  # Preserve original refusal; last atomic checkpoint remains.
        print('APPROVED_PHOTO_APPEND_STOPPED_RECONCILE_NO_REPLAY');return 1
    finally:
        if adapter:adapter.close()

if __name__=='__main__':raise SystemExit(main())
