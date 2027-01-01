"""Inactive conservative scan of authenticated successor and issue history."""
import hashlib
import json
import re

from interrupted_issue_continuation import digest, hex_id
from interrupted_issue_git_port import CompleteTree
from interrupted_issue_history import decode, path_for, read_claim, validate_row
from live_batch_input import need

SUCCESSOR='api-issue-successors/'
CANONICAL='api-issues/'
V1='api-issue-continuations-v1/'
INTENT_KEYS={'issue','predecessor_blob','manifest_sha256','private_package_sha256','original_sha256',
             'outgoing_sha256','protected_head','owner_assertion_sha256','repeat_approval_sha256','run_id','expires_at'}


def issue_from(path,prefix):
    suffix=path[len(prefix):]; need(suffix.endswith('.aesgcm') and hex_id(suffix[:-7],64),'cross-lane slot refused')
    return suffix[:-7]


def read_successor(path, oid, read_blob, password):
    v=decode(read_blob(path,oid),oid,password)
    need(set(v)>= {'schemaVersion','basis','noReplay','state','intent','intentSha256','operatorFenceSha256','priorArchiveOid','ledgerOid'} and
         type(v['schemaVersion']) is int and v['schemaVersion']==1 and v['basis']=='owner_declared_not_submitted' and
         v['noReplay'] is True and v['state'] in ('reserved','started','complete'), 'unsupported successor state')
    keys={'schemaVersion','basis','noReplay','state','intent','intentSha256','operatorFenceSha256','priorArchiveOid','ledgerOid'}
    if v['state']=='complete':
        keys|={'startedRecordOid','receiptCiphertextSha256','receiptCanonicalPath'}
        need(hex_id(v.get('startedRecordOid'),40) and hex_id(v.get('receiptCiphertextSha256'),64) and
             isinstance(v.get('receiptCanonicalPath'),str) and re.fullmatch(r'api-issues/[a-f0-9]{64}\.aesgcm',v['receiptCanonicalPath']),
             'successor receipt link refused')
    need(set(v)==keys,'unknown successor schema')
    i=v['intent']; need(isinstance(i,dict) and set(i)==INTENT_KEYS and i['issue']==issue_from(path,SUCCESSOR) and
         all(hex_id(i[k],40 if k in ('predecessor_blob','protected_head') else 64)
             for k in INTENT_KEYS-{'run_id','expires_at'}) and
         isinstance(i['run_id'],str) and re.fullmatch(r'[0-9]{1,30}',i['run_id']) and type(i['expires_at']) is int and
         i['owner_assertion_sha256']!=i['repeat_approval_sha256'] and
         hex_id(v['operatorFenceSha256'],64) and all(hex_id(v[k],40) for k in ('priorArchiveOid','ledgerOid')),
         'successor lineage refused')
    raw=json.dumps(i,sort_keys=True,separators=(',',':')).encode()
    need(hashlib.sha256(raw).hexdigest()==v['intentSha256'],'successor intent digest mismatch')
    return v


def inspect_lanes(archive, ledger, issue, claim_revision, *, own_continuation_oid, read_blob, key_id, seed, password):
    """Authenticate the known issue lanes; this is not a municipal non-intake proof.

    Legacy raw-photo journals/ledger require independent effect-history proof.
    Their tree identity is included, so their scope cannot drift under a signed
    cross-lane verdict. Unrecognized recovery namespaces fail closed.
    """
    need(isinstance(archive,CompleteTree) and isinstance(ledger,CompleteTree),'verified complete Git trees required')
    tree=archive.digests(); ledger_paths=ledger.digests(); canonical_path=f'{CANONICAL}{issue}.aesgcm'
    need('ledger.json' in ledger_paths and tree.get(canonical_path)==claim_revision and
         not any(p.startswith((SUCCESSOR,CANONICAL,V1,'api-issue-')) for p in ledger_paths), 'lane history not pinned')
    original=read_claim(issue,claim_revision,read_blob(canonical_path,claim_revision),key_id=key_id,seed=seed,password=password)
    need('recovery' not in original['record'],'canonical claim was rewritten by an incompatible recovery lane')
    indexed=[]
    for path,oid in sorted(tree.items()):
        if path.startswith(SUCCESSOR):
            x=read_successor(path,oid,read_blob,password); i=x['intent']
            # Exact predecessor binding alone is enough to block, even where the
            # successor has its own manifest, photo digests, or receipt identity.
            need(i['issue']!=issue and i['predecessor_blob']!=claim_revision and
                 x.get('receiptCanonicalPath')!=canonical_path,'owner-successor conflicts with continuation')
            if x['state']=='complete':
                receipt_path=x['receiptCanonicalPath']; receipt_oid=tree.get(receipt_path)
                need(hex_id(receipt_oid,40),'successor receipt missing from pinned archive')
                receipt=read_blob(receipt_path,receipt_oid)
                need(isinstance(receipt,bytes) and hashlib.sha256(receipt).hexdigest()==x['receiptCiphertextSha256'],
                     'successor receipt ciphertext digest mismatch')
                read_claim(issue_from(receipt_path,CANONICAL),receipt_oid,receipt,
                           key_id=key_id,seed=seed,password=password)
            indexed.append((path,oid))
        elif path.startswith(V1):
            identity=issue_from(path,V1)
            rpath=f'{CANONICAL}{identity}.aesgcm'; roid=tree.get(rpath)
            need(hex_id(roid,40),'continuation predecessor missing')
            ancestor=read_claim(identity,roid,read_blob(rpath,roid),key_id=key_id,seed=seed,password=password)
            validate_row(decode(read_blob(path,oid),oid,password),ancestor,roid,identity)
            need(identity!=issue or (path==path_for(issue) and own_continuation_oid==oid),
                 'another continuation already owns this issue')
            indexed.append((path,oid))
        elif path.startswith(CANONICAL):
            identity=issue_from(path,CANONICAL)
            row=read_claim(identity,oid,read_blob(path,oid),key_id=key_id,seed=seed,password=password)
            b=row['issue']; old=original['issue']
            if identity!=issue and old['kind']=='nonvehicle':
                need(b.get('kind')!='nonvehicle' or b.get('stableIssueId')!=old.get('stableIssueId'),
                     'logical issue belongs to another canonical claim')
            indexed.append((path,oid))
        elif path.startswith('api-issue-'):
            raise ValueError('unrecognized recovery-lane namespace')
    need(tree.get(path_for(issue))==own_continuation_oid,'continuation lane acknowledgment changed')
    return digest(dict(archiveHead=archive.head,archiveRoot=archive.root,ledgerHead=ledger.head,
                       ledgerRoot=ledger.root,issue=issue,claimRevision=claim_revision,index=indexed))
