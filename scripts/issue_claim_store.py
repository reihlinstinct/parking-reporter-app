"""Inactive additive encrypted issue journal using the existing create-only CAS transport.

Never writes old api-trials original claims. Unknown persistence poisons the inherited
instance; no retry, resume, delete or overwrite of an existing issue is available.
"""
import copy
from supervised_api_trial import PrivateTrialClaim, FIXED_REPOSITORY
from live_batch_input import need

class IssueClaim:
    def __init__(self, identity, token, password, binding, opener=None, acknowledged=None):
        need(isinstance(binding,dict) and binding.get('issueIdentity')==identity,
             'issue journal binding refused')
        need(set(binding) <= {'issueIdentity','kind','manifestSha256','acknowledgment','stableIssueId','keyId','reuseWarning'} and
             binding.get('kind') in {'vehicle','nonvehicle'},'issue journal metadata refused')
        self.binding=copy.deepcopy(binding)
        self.acknowledged=acknowledged or (lambda *args: None)
        self.claim=PrivateTrialClaim(identity,token,password,opener=opener)
        self.claim.url='https://api.github.com/repos/'+FIXED_REPOSITORY+'/contents/api-issues/'+identity+'.aesgcm'
    def save(self,record):
        previous=self.claim.revision
        self.claim.save(dict(schemaVersion=3,noReplay=True,issue=self.binding,record=copy.deepcopy(record)))
        try:self.acknowledged(self.binding['issueIdentity'],previous,self.claim.revision)
        except BaseException:
            self.claim.poisoned=True
            raise ValueError('issue writer fence acknowledgment unavailable') from None
