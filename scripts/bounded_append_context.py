"""Read-only pinned provenance and fenced create-only bounded append journal."""
import base64
import hashlib
import json
import re
import urllib.request

from approved_batch_worker import private_heads,private_trees
from live_batch_input import need
from supervised_api_trial import PrivateTrialClaim,NoRedirect,FIXED_REPOSITORY,encrypt_record


class Context:
    def __init__(self,plan,env):
        self.env=env
        self.heads=[plan['archiveCommit'],plan['ledgerCommit']]
        need(private_heads(env)==self.heads,'append history moved')
        self.trees=private_trees(env)
        need(private_heads(env)==self.heads,'append history moved during inventory')
        self.cache={}
        self.read_bytes=0

    def read(self,branch,path,blob):
        index=0 if branch=='archive' else 1
        expected=self.trees[index].get(path)
        need(expected is not None and (blob is None or expected==blob),'append evidence blob moved')
        if expected in self.cache:return self.cache[expected]
        need(isinstance(path,str) and re.fullmatch(r'[A-Za-z0-9_.\-/]+',path) and '..'not in path.split('/'),
             'append evidence path refused')
        request=urllib.request.Request('https://api.github.com/repos/'+FIXED_REPOSITORY+'/git/blobs/'+expected,
            headers={'Authorization':'Bearer '+self.env['BATCH_PRIVATE_CONTENTS_TOKEN'],
                     'Accept':'application/vnd.github.raw+json'})
        with urllib.request.build_opener(NoRedirect()).open(request,timeout=45)as response:
            raw=response.read(15*1024*1024+1)
        need(len(raw)<=15*1024*1024 and
             hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==expected,
             'append evidence integrity refused')
        self.read_bytes+=len(raw)
        need(self.read_bytes<=160*1024*1024,'append provenance read budget exceeded')
        # Large source images/bundles are read once. Do not retain an entire
        # twenty-photo history and all decrypted evidence in runner memory.
        if len(raw)<=1024*1024:self.cache[expected]=raw
        return raw

    def check(self):
        need(private_trees(self.env)==self.trees,'append private writer fence moved')

    def journal(self,plan,root):
        # Fixed single extension slot per case. Different plans cannot create a
        # fresh identity around an uncertain first twenty-photo extension.
        identity=hashlib.sha256(json.dumps(plan['case'],sort_keys=True).encode()).hexdigest()
        path='api-photo-append-continuations/'+identity+'.aesgcm'
        need(path not in self.trees[0],'bounded append already held')
        remote=PrivateTrialClaim(identity,self.env['BATCH_PRIVATE_CONTENTS_TOKEN'],self.env['TRIAL_DATA_KEY'].encode())
        remote.url='https://api.github.com/repos/'+FIXED_REPOSITORY+'/contents/'+path
        context=self
        class Journal:
            def save(self,record):
                context.check()
                previous=remote.revision
                remote.save(record)
                try:
                    need(context.trees[0].get(path)==previous,'append own fence revision changed')
                    context.trees[0][path]=remote.revision
                except BaseException:
                    remote.poisoned=True
                    raise
                (root/'result.json.enc').write_bytes(encrypt_record(record,remote.password))
        return Journal()
