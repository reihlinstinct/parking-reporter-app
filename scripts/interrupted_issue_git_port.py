"""Verified complete Git snapshots and an inactive branch-head CAS adapter.

This module does not choose credentials, make requests, or implement a lease.
The transport must be a reviewed provider adapter, not a best-effort client.
"""
import base64
from dataclasses import dataclass
import hashlib
import re

from interrupted_issue_continuation import digest, hex_id
from interrupted_issue_history import git_oid, path_for
from live_batch_input import need

MAX_TREE_OBJECTS=50000
MAX_TREE_DEPTH=32


def object_id(kind, data):
    need(kind in {'commit','tree'} and isinstance(data,bytes), 'invalid Git object input')
    return hashlib.sha1(kind.encode()+b' '+str(len(data)).encode()+b'\0'+data).hexdigest()


def parse_commit(read, oid):
    need(hex_id(oid,40),'invalid commit identity')
    raw=read(oid)
    need(isinstance(raw,bytes) and 0<len(raw)<=1048576 and object_id('commit',raw)==oid,
         'pinned commit object verification failed')
    head,sep,_=raw.partition(b'\n\n')
    fields=head.split(b'\n')
    need(sep and re.fullmatch(b'tree [a-f0-9]{40}',fields[0]),'commit tree pointer missing')
    parents=[]
    for line in fields[1:]:
        if not line.startswith(b'parent '): break
        need(re.fullmatch(b'parent [a-f0-9]{40}',line),'commit parent pointer refused')
        parents.append(line[7:].decode())
    return fields[0][5:].decode(),parents


@dataclass(frozen=True)
class CompleteTree:
    head: str
    root: str
    # Immutable sorted tuples, preserving actual modes for post-CAS verification.
    leaves: tuple

    def digests(self):
        return {path:oid for path,mode,oid in self.leaves}


def walk_tree(head, read_commit, read_tree):
    root,_=parse_commit(read_commit,head)
    leaves=[]; count=0; cache={}
    def walk(oid,base,depth):
        nonlocal count
        need(depth<=MAX_TREE_DEPTH,'private tree nesting refused')
        rows=cache.get(oid)
        if rows is None:
            response=read_tree(oid)
            need(isinstance(response,dict) and set(response)=={'sha','truncated','entries'} and
                 response['sha']==oid and response['truncated'] is False and isinstance(response['entries'],list) and
                 len(response['entries'])<=MAX_TREE_OBJECTS,'complete nonrecursive tree response required')
            records=[]; names=set()
            for row in response['entries']:
                need(isinstance(row,dict) and set(row)=={'name','mode','oid'} and isinstance(row['name'],str) and
                     0<len(row['name'])<=255 and row['name'] not in ('.','..') and
                     not any(c in row['name'] for c in ('/','\0','\\')) and row['mode'] in ('040000','100644','100755') and
                     hex_id(row['oid'],40) and row['name'] not in names,'invalid private tree entry')
                names.add(row['name']); records.append((row['name'],row['mode'],row['oid']))
            rows=sorted(records,key=lambda e:e[0].encode()+(b'/' if e[1]=='040000' else b''))
            raw=b''.join(mode.lstrip('0').encode()+b' '+name.encode()+b'\0'+bytes.fromhex(blob) for name,mode,blob in rows)
            need(object_id('tree',raw)==oid,'tree listing incomplete or object identity mismatch')
            cache[oid]=rows
        count+=len(rows); need(count<=MAX_TREE_OBJECTS,'private tree object budget exceeded')
        for name,mode,blob in rows:
            path=base+name
            if mode=='040000': walk(blob,path+'/',depth+1)
            else: leaves.append((path,mode,blob))
    walk(root,'',0)
    need(leaves,'private tree must be nonempty')
    return CompleteTree(head,root,tuple(sorted(leaves)))


class AtomicArchivePort:
    """Always CAS the branch head and exact old blob, never issue a blind overwrite.

    `transaction` must enforce `old_head` and the provided live writer epoch at
    the provider, and may only change the single `path` supplied here. A separate
    writer service has to exclude all other archive, ledger and municipal paths.
    """
    def __init__(self, *, issue, expected_pair, epoch, read_pair, read_commit, read_pinned_blob,
                 check_writer, transaction, verify_provider_commit):
        need(len(expected_pair)==2 and all(isinstance(r,CompleteTree) for r in expected_pair) and
             type(epoch) is int and epoch>0,'invalid archive CAS baseline')
        self.path=path_for(issue); self.pair=tuple(expected_pair); self.epoch=epoch; self.read_pair=read_pair
        self.read_commit=read_commit; self.read_pinned_blob=read_pinned_blob; self.check_writer=check_writer
        self.transaction=transaction; self.verify_provider_commit=verify_provider_commit; self.poisoned=False

    def current_trees(self):
        need(not self.poisoned,'archive CAS acknowledgment uncertain')
        fresh=tuple(self.read_pair())
        need(fresh==self.pair and self.check_writer(self.epoch,tuple(t.head for t in fresh)) is True,
             'archive or ledger head or writer changed')
        return [t.digests() for t in fresh]

    def put_cas(self, path, prior, ciphertext):
        before=self.current_trees(); archive,ledger=self.pair; wanted=git_oid(ciphertext)
        need(path==self.path and before[0].get(path)==prior and path not in before[1] and prior!=wanted,
             'archive CAS wrong slot or previous object')
        self.poisoned=True
        out=self.transaction(old_head=archive.head,old_blob=prior,path=self.path,ciphertext=ciphertext,epoch=self.epoch)
        need(isinstance(out,dict) and set(out)=={'head','blob'} and hex_id(out['head'],40) and
             out['blob']==wanted,'archive CAS provider response uncertain')
        tree,parents=parse_commit(self.read_commit,out['head'])
        need(parents==[archive.head] and self.verify_provider_commit(out['head']) is True,
             'archive CAS commit parent or provider identity refused')
        fresh=tuple(self.read_pair()); updated,other=fresh
        expected={p:(mode,oid) for p,mode,oid in archive.leaves}; expected[self.path]=('100644',wanted)
        need(updated.head==out['head'] and updated.root==tree and other==ledger and
             {p:(mode,oid) for p,mode,oid in updated.leaves}==expected and
             self.read_pinned_blob(path,wanted)==ciphertext and
             self.check_writer(self.epoch,(updated.head,other.head)) is True,'archive CAS exact readback failed')
        self.pair=fresh; self.poisoned=False
        return wanted


COMMIT_ON_BRANCH = ('mutation($input: CreateCommitOnBranchInput!) { '
                    'createCommitOnBranch(input: $input) { commit { oid } } }')


def conditional_commit(*, repository, branch, old_head, issue, ciphertext):
    """Data-only GitHub expected-head operation, never a path-overwrite request.

    `repository` and `branch` must come from the reviewed private repository
    adapter, not from a permit or attachment. The wrapper's exact old-blob check
    runs on the same already-pinned head, and expectedHeadOid preserves it at CAS.
    """
    need(isinstance(repository,str) and re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repository) and
         isinstance(branch,str) and re.fullmatch(r'[A-Za-z0-9_-]+',branch) and hex_id(old_head,40),
         'conditional archive destination or head refused')
    need(isinstance(ciphertext,bytes) and ciphertext.startswith(b'api-trial-v1\0') and
         56<len(ciphertext)<=1048576,'encrypted continuation required')
    return dict(query=COMMIT_ON_BRANCH,variables={'input':dict(
        branch=dict(repositoryNameWithOwner=repository,branchName=branch),expectedHeadOid=old_head,
        message=dict(headline='Persist encrypted continuation checkpoint [skip ci]'),
        fileChanges=dict(additions=[dict(path=path_for(issue),contents=base64.b64encode(ciphertext).decode())]))})
