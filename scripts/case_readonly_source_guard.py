"""Require the exact reviewed branch bytes, no municipal calls."""
import os
import re
from case_readonly_20261123 import assert_read_day
from submission_branch import github_read

def verify(env, read=github_read, now=None):
    assert_read_day(now)
    sha=env.get('READ_SOURCE_SHA','')
    if not re.fullmatch('[0-9a-f]{40}',sha) or sha!=env.get('GITHUB_SHA'):
        raise ValueError('source SHA refused')
    result=read('/commits/'+sha+'/status?per_page=100',env)
    statuses=result.get('statuses',[])
    if result.get('total_count')!=len(statuses) or len(statuses)>100:
        raise ValueError('review inventory refused')
    gates=[s for s in statuses if s.get('context')=='Independent review gate']
    if len(gates)!=1 or gates[0].get('state')!='success':
        raise ValueError('exact source independent review required')

if __name__=='__main__':
    try:verify(os.environ)
    except Exception:raise SystemExit('READ_ONLY_SOURCE_REFUSED')from None
    print('READ_ONLY_EXACT_SOURCE_VERIFIED')
