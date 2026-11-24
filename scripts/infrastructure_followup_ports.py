"""Fixed private followup persistence and read-only authenticated parent retrieval."""
import base64
import hashlib
import json
import re
import urllib.request

from approved_batch_history import decrypt_claim
from live_batch_input import need, no_duplicates
from supervised_api_trial import PrivateTrialClaim, NoRedirect, MAX_RECORD, FIXED_REPOSITORY


class PrivateFollowupClaim(PrivateTrialClaim):
    def __init__(self, original_hash, token, password, opener=None):
        super().__init__(original_hash,token,password,opener)
        self.url='https://api.github.com/repos/'+FIXED_REPOSITORY+'/contents/infrastructure-followups/'+original_hash+'.aesgcm'


def parent_reader(original_hash, token, password, opener=None):
    need(isinstance(original_hash,str) and re.fullmatch('[0-9a-f]{64}',original_hash), 'parent identity refused')
    opener=opener or urllib.request.build_opener(NoRedirect())
    url='https://api.github.com/repos/'+FIXED_REPOSITORY+'/contents/api-trials/'+original_hash+'.aesgcm?ref=main'
    def read():
        request=urllib.request.Request(url,headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json',
                                                    'X-GitHub-Api-Version':'2022-11-28'})
        with opener.open(request,timeout=45) as response: raw=response.read(MAX_RECORD*2+1)
        need(len(raw)<=MAX_RECORD*2, 'parent response too large')
        obj=json.loads(raw,object_pairs_hook=no_duplicates)
        need(obj.get('type')=='file' and obj.get('encoding')=='base64', 'parent response refused')
        data=base64.b64decode(obj['content'],validate=False)
        revision=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\x00'+data).hexdigest()
        need(revision==obj.get('sha'), 'parent revision unauthenticated')
        record=json.loads(decrypt_claim(data,password),object_pairs_hook=no_duplicates)
        return record,revision
    return read
