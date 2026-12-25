"""Authenticated readback for the inactive interrupted-issue journal contract.

Archive and ledger revisions are supplied by the reviewed source adapter, not
inferred from a file's apparent contents. Unknown records remain held.
"""
from copy import deepcopy
import hashlib
import json

from approved_batch_history import decrypt_claim
from bound_issue_input import bind
from interrupted_issue_continuation import digest, establish_plan, hex_id
from live_batch_input import need, no_duplicates
from supervised_api_trial import attachable_receipt

NAMESPACE = 'api-issue-continuations-v1'
ROW_KEYS = {'schemaVersion', 'issue', 'noReplay', 'plan', 'planSha256', 'state',
            'case', 'attached', 'currentPhoto'}


def path_for(issue):
    need(hex_id(issue, 64), 'invalid continuation issue identity')
    return f'{NAMESPACE}/{issue}.aesgcm'


def git_oid(ciphertext):
    need(isinstance(ciphertext, bytes) and 0 < len(ciphertext) <= 1048576,
         'continuation ciphertext missing or oversized')
    return hashlib.sha1(b'blob ' + str(len(ciphertext)).encode() + b'\0' + ciphertext).hexdigest()


def decode(ciphertext, expected_oid, password):
    need(hex_id(expected_oid, 40) and git_oid(ciphertext)==expected_oid, 'pinned history object changed')
    try:
        value=json.loads(decrypt_claim(ciphertext,password),object_pairs_hook=no_duplicates,
                         parse_constant=lambda _: (_ for _ in ()).throw(ValueError('invalid history number')))
    except Exception:
        raise ValueError('authenticated history read failed') from None
    need(isinstance(value,dict), 'authenticated history object refused')
    return value


def read_claim(issue, revision, ciphertext, *, key_id, seed, password):
    need(hex_id(issue,64), 'invalid original issue identity')
    v=decode(ciphertext,revision,password)
    need(set(v)=={'schemaVersion','noReplay','issue','record'} and v['schemaVersion']==3 and
         v['noReplay'] is True and isinstance(v['issue'],dict) and isinstance(v['record'],dict), 'original issue envelope refused')
    b=v['issue']
    need(b.get('issueIdentity')==issue and b.get('keyId')==key_id, 'original issue lineage changed')
    need(set(b) <= {'issueIdentity','kind','manifestSha256','acknowledgment','stableIssueId','keyId'},
         'original issue binding schema refused')
    permitted=bind(v['record'].get('manifest'),key_id=key_id,seed=seed,kind=b.get('kind'),stable_issue_id=b.get('stableIssueId'))
    need(all(b.get(k)==x for k,x in permitted.items()), 'original issue binding refused')
    return v


def validate_row(row, claim, claim_revision, issue):
    need(isinstance(row,dict) and set(row)==ROW_KEYS and type(row['schemaVersion']) is int and
         row['schemaVersion']==1 and row['noReplay'] is True and row['issue']==issue, 'continuation envelope refused')
    p=row['plan']
    need(isinstance(p,dict) and row['planSha256']==digest(p) and p.get('priorRevision')==claim_revision,
         'continuation plan or claim revision changed')
    expected=establish_plan(issue,claim_revision,claim,action=p.get('action'),proved=p.get('approvedProof'),
                            case_inventory=p.get('inventory'))
    need(expected==p, 'continuation plan changed')
    approved=[photo['sha256'] for photo in claim['record']['manifest']['report']['photos']]
    attached=row['attached']; current=row['currentPhoto']; state=row['state']; case=row['case']
    need(isinstance(attached,list) and all(hex_id(h,64) for h in attached) and
         attached[:len(p['knownPresent'])]==p['knownPresent'], 'continuation attached list refused')
    appended=attached[len(p['knownPresent']):]
    need(appended==p['missing'][:len(appended)] and len(set(attached))==len(attached),
         'continuation attachment order changed')
    if p['action']=='abort_reserved':
        need(state in ('opened','aborted') and case is None and not attached and current is None,
             'abort journal cannot contain effects')
    elif state in ('opened','creating'):
        need((p['action']=='complete_reserved' or state=='opened') and case==p['municipalCase'] and
             not appended and current is None, 'pre-effect checkpoint invalid')
    else:
        need(state in ('created','attaching','attached','complete') and attachable_receipt(case),
             'post-create checkpoint needs exact attachable case')
        if p['action']=='attach_only':
            need(state!='created' and case==p['municipalCase'], 'attachment case differs from original')
        if state=='created':
            need(not appended and current is None, 'create checkpoint contains photos')
        elif state=='attaching':
            need(len(appended)<len(p['missing']) and current==p['missing'][len(appended)],
                 'attaching photo not next approved missing photo')
        elif state=='attached':
            need(appended and current==appended[-1], 'attached checkpoint does not bind last photo')
        else:
            need(len(attached)==len(approved) and set(attached)==set(approved) and current is None,
                 'complete continuation missing a photo')
    return deepcopy(row)


def inspect(issue, archive_tree, read_blob, *, key_id, seed, password):
    """Read one issue and its optional annex, pinned by a complete archive tree.

    `read_blob` returns the ciphertext for the exact expected Git object, and the
    bytes are verified independently here. `absent` is not evidence of non-intake.
    No returned state authorizes a new create or an attachment.
    """
    path=path_for(issue); source=f'api-issues/{issue}.aesgcm'
    claim_oid=archive_tree.get(source)
    need(hex_id(claim_oid,40), 'original issue journal missing')
    claim=read_claim(issue,claim_oid,read_blob(source,claim_oid),key_id=key_id,seed=seed,password=password)
    oid=archive_tree.get(path)
    if path not in archive_tree:
        return dict(issue=issue,claimRevision=claim_oid,claim=claim,continuationRevision=None,continuation=None)
    value=decode(read_blob(path,oid),oid,password)
    return dict(issue=issue,claimRevision=claim_oid,claim=claim,continuationRevision=oid,
                continuation=validate_row(value,claim,claim_oid,issue))
