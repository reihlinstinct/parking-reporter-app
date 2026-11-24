"""Explicit existing-issue CAS and new encrypted continuation-attempt journal."""
import re

from live_batch_input import need
from supervised_api_trial import PrivateTrialClaim, FIXED_REPOSITORY


class ContinuationStore:
    def __init__(self, identity, token, password, fence, *, revision=None, attempt=False, opener=None):
        need(re.fullmatch('[0-9a-f]{64}', identity or ''), 'continuation identity refused')
        need((attempt and revision is None) or
             (not attempt and isinstance(revision,str) and re.fullmatch('[0-9a-f]{40}',revision)),
             'continuation revision refused')
        self.path=('api-continuations/' if attempt else 'api-issues/')+identity+'.aesgcm'
        self.fence=fence
        self.backend=PrivateTrialClaim(identity,token,password,opener=opener)
        self.backend.url='https://api.github.com/repos/'+FIXED_REPOSITORY+'/contents/'+self.path
        self.backend.revision=revision

    @property
    def revision(self):
        return self.backend.revision

    def save(self, value):
        previous=self.revision
        self.backend.save(value)
        try:
            need(self.fence.archive.get(self.path)==previous,'continuation fence revision changed')
            need(re.fullmatch('[0-9a-f]{40}',self.revision or ''),'continuation write unacknowledged')
            self.fence.archive[self.path]=self.revision
        except BaseException:
            self.backend.poisoned=True
            raise ValueError('continuation fence acknowledgment unavailable') from None
