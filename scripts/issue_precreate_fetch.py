"""Fixed-repository historical evidence retrieval for explicit issue continuation."""
import base64
import json
import re
import urllib.error
import urllib.parse
import urllib.request

from live_batch_input import need
from submission_branch import NoRedirect, github_read


def download(path, env, *, limit):
    request = urllib.request.Request('https://api.github.com/repos/reihlinstinct/parking-reporter-app'+path,
        headers={'Authorization': 'Bearer '+env['GITHUB_TOKEN'], 'Accept': 'application/vnd.github+json'})
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=45) as response:
            data = response.read(limit+1)
    except urllib.error.HTTPError as error:
        need(error.code in {301,302,303,307,308}, 'historical download refused')
        target = error.headers.get('Location','')
        parsed = urllib.parse.urlsplit(target)
        need(parsed.scheme == 'https' and parsed.username is None and parsed.password is None and
             parsed.hostname and any(parsed.hostname.endswith(s) for s in
             ['.blob.core.windows.net','.actions.githubusercontent.com','.githubusercontent.com']),
             'historical download host refused')
        # Never forward the GitHub credential to the signed artifact host.
        with urllib.request.build_opener(NoRedirect()).open(target, timeout=60) as response:
            data = response.read(limit+1)
    need(0 < len(data) <= limit, 'historical download size refused')
    return data


def retrieve(proof, env):
    from issue_precreate_evidence import SOURCE_FILES
    from issue_precreate_continuation import PROOF_FIELDS
    need(isinstance(proof,dict) and set(proof)==PROOF_FIELDS and
         re.fullmatch('[1-9][0-9]{0,19}',str(proof.get('priorRunId',''))) and
         re.fullmatch('[0-9a-f]{40}',str(proof.get('priorSource',''))),
         'historical retrieval pins refused')
    run_id = proof['priorRunId']
    run = github_read('/actions/runs/'+run_id,env)
    jobs = github_read('/actions/runs/'+run_id+'/jobs?per_page=100',env)
    need(jobs.get('total_count') == len(jobs.get('jobs',[])), 'historical job inventory incomplete')
    rows=jobs['jobs']
    execution=[j for j in rows if j.get('name')=='submit-batch']
    need(len(execution)==1, 'historical execution job missing')
    artifacts=github_read('/actions/runs/'+run_id+'/artifacts?per_page=100',env)
    need(artifacts.get('total_count')==len(artifacts.get('artifacts',[])) and
         len(artifacts['artifacts'])==1, 'historical artifact inventory incomplete')
    artifact=artifacts['artifacts'][0]
    artifact_zip=download('/actions/artifacts/'+str(artifact['id'])+'/zip',env,limit=64*1024*1024)
    job_log=download('/actions/jobs/'+str(execution[0]['id'])+'/logs',env,limit=16*1024*1024)
    sources={}
    for path in SOURCE_FILES:
        data=github_read('/contents/'+path+'?ref='+proof['priorSource'],env)
        need(data.get('encoding')=='base64','historical source bytes unavailable')
        sources[path]=base64.b64decode(data['content'],validate=False)
    return dict(run=run,jobs=rows,artifact_metadata=artifact,artifact_zip=artifact_zip,
                job_log=job_log,source_bytes=sources)
