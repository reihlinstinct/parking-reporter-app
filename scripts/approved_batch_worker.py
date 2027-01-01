"""One-run encrypted batch worker for main or a dated Stable filing branch. Default-off workflow activation.

No report-content command execution, retry, resume, source branch or filing PR.
"""
import base64
import hashlib
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import urllib.error

from live_batch_input import InvalidBatch, need
import source_diagnostics as diagnostics
from submission_branch import REPOSITORY, REPOSITORY_ID, OWNER_ID, GOOD, REQUIRED_CHECKS, github_read, github_execution_read, execution_identity, NoRedirect
from approved_batch_package import validate, stage_photos
from approved_batch_history import HistoryReason, HistoryRefusal, reconcile, require_history
from audit_legacy_history import Snapshot
from approved_case_batch import run
from supervised_api_trial import MAX_RECORD, PrivateTrialClaim, PrivateTrialRelease, encrypt_record, take_bridge_identity
import fenced_direct_case
from batch_case_list import CaseList


RECOVERY_CONFIRM = 'RECOVER_RECONCILED_ISSUE_ONCE'


def pin_inputs(env, now=None):
    now = now or datetime.now(timezone.utc)
    need(execution_identity(env), 'batch repository refused')
    need(env.get('GITHUB_EVENT_NAME') == 'workflow_dispatch' and env.get('GITHUB_RUN_ATTEMPT') == '1',
         'new owner batch dispatch required')
    filing_ref_tail(env)
    need(env.get('GITHUB_ACTOR_ID') == OWNER_ID and env.get('GITHUB_TRIGGERING_ACTOR') == 'reihlinstinct',
         'batch actor refused')
    need(env.get('BATCH_CONFIRM') in {'FILE_APPROVED_BATCH_ONCE', 'FILE_APPROVED_REPORT_BATCH_ONCE',
         'FILE_APPROVED_ISSUE_BATCH_ONCE', RECOVERY_CONFIRM, fenced_direct_case.CONFIRM} and
         env.get('TRIAL_OTHER_WRITERS_FENCED') == 'CONFIRMED', 'batch approval or fence refused')
    if env.get('BATCH_CONFIRM') == fenced_direct_case.CONFIRM:
        fenced_direct_case.check_context(env, REPOSITORY, REPOSITORY_ID)
    if env.get('BATCH_CONFIRM') == RECOVERY_CONFIRM:
        need(re.fullmatch('[0-9a-f]{64}', env.get('APPROVED_HELD_ISSUE_RECOVERY_PIN', '')) and
             env['APPROVED_HELD_ISSUE_RECOVERY_PIN'] == env.get('BATCH_APPROVED_OUTER_SHA256') and
             not env.get('RELEASE_CLAIM_SHA256'), 'exact held issue recovery package not activated')
    need(re.fullmatch('[0-9a-f]{40}', env.get('GITHUB_SHA', '')), 'batch source SHA refused')
    expiry = datetime.fromisoformat(env.get('SUBMISSION_EXPIRES_AT', ''))
    need(expiry.utcoffset() is not None and 0 < (expiry-now).total_seconds() <= 21600,
         'batch approval expired or too long')
    need(re.fullmatch('[0-9a-f]{40}', env.get('BATCH_PRIVATE_REF', '')), 'immutable batch ref required')
    need(re.fullmatch(r'batches/[A-Za-z0-9][A-Za-z0-9_-]{0,79}/input\.zip\.enc',
                      env.get('BATCH_PRIVATE_PATH', '')), 'batch encrypted path refused')
    need(re.fullmatch('[0-9a-f]{64}', env.get('BATCH_APPROVED_OUTER_SHA256', '')), 'batch outer pin refused')


RELEASE_CONFIRM = 'RELEASE_HELD_CLAIM'
FILING_REF = re.compile(r'refs/heads/(main|submission/stable-main-[0-9]{8})\Z')


def filing_ref_tail(env):
    """The exact approved filing branch this dispatch runs on, or refusal."""
    ref = env.get('GITHUB_REF', '')
    need(FILING_REF.fullmatch(ref), 'new owner dispatch on an approved filing ref required')
    return ref[len('refs/heads/'):]


def pin_release_inputs(env, now=None):
    """Owner dispatch gates for releasing one held claim. No batch pins or municipal effect."""
    now = now or datetime.now(timezone.utc)
    need(env.get('GITHUB_REPOSITORY') == REPOSITORY and env.get('GITHUB_REPOSITORY_ID') == REPOSITORY_ID,
         'batch repository refused')
    need(env.get('GITHUB_EVENT_NAME') == 'workflow_dispatch' and env.get('GITHUB_RUN_ATTEMPT') == '1',
         'new owner batch dispatch required')
    filing_ref_tail(env)
    need(env.get('GITHUB_ACTOR_ID') == OWNER_ID and env.get('GITHUB_TRIGGERING_ACTOR') == 'reihlinstinct',
         'batch actor refused')
    need(env.get('BATCH_CONFIRM') == RELEASE_CONFIRM and
         env.get('TRIAL_OTHER_WRITERS_FENCED') == 'CONFIRMED', 'batch approval or fence refused')
    need(re.fullmatch('[0-9a-f]{40}', env.get('GITHUB_SHA', '')), 'batch source SHA refused')
    expiry = datetime.fromisoformat(env.get('SUBMISSION_EXPIRES_AT', ''))
    need(expiry.utcoffset() is not None and 0 < (expiry-now).total_seconds() <= 21600,
         'batch approval expired or too long')
    need(re.fullmatch('[0-9a-f]{64}', env.get('RELEASE_CLAIM_SHA256', '')),
         'exact held claim identity required')


def source_guard(env, read=github_read, wait=0, sleep=None):
    """`wait` bounds a re-read of the whole guard while ONLY unfinished checks remain; 0 never waits."""
    return diagnostics.guard_with_wait(lambda: _source_guard_once(env, read), wait,
                                       sleep or time.sleep)


def release_source_guard(env, read=github_read, wait=0, sleep=None):
    return diagnostics.guard_with_wait(lambda: _source_guard_once(env, read, pin_release_inputs), wait,
                                       sleep or time.sleep)


class InvalidSourceResponse(InvalidBatch):
    """A GitHub read did not return a JSON object required for source admission."""


def _read_source_object(read, path, env, refusal):
    # Refusal is a fixed caller label, never data from the response or the URL.
    try:
        value = read(path, env)
    except (json.JSONDecodeError, UnicodeDecodeError, RecursionError):
        raise InvalidSourceResponse(refusal) from None
    if type(value) is not dict:
        raise InvalidSourceResponse(refusal)
    return value


def _source_guard_once(env, read, pin=None):
    # Late binding keeps the guard test-patchable (frozen clock) and lets the
    # release route pin its own input set.
    (pin or pin_inputs)(env)
    tail = filing_ref_tail(env)
    if env.get('BATCH_CONFIRM') == fenced_direct_case.CONFIRM:
        run = _read_source_object(read, '/actions/runs/' + env['GITHUB_RUN_ID'], env,
                                  'direct fallback workflow response refused')
        fenced_direct_case.check_run(run, env, REPOSITORY, REPOSITORY_ID, OWNER_ID)
    branch = _read_source_object(read, '/git/ref/heads/' + tail, env,
                                 'source branch ref invalid JSON object')
    need(branch['object']['sha'] == env['GITHUB_SHA'],
         'batch source is not the exact current filing branch head')
    if env['GITHUB_REPOSITORY'] != REPOSITORY:
        # An execution mirror must point at the same commit as the approved source.
        execution = _read_source_object(github_execution_read, '/git/ref/heads/' + tail, env,
                                        'execution branch ref invalid JSON object')
        need(execution['object']['sha'] == env['GITHUB_SHA'],
             'execution branch head is not the exact approved source')
    path = '/commits/'+env['GITHUB_SHA']+'/check-runs?per_page=100'
    checks = _read_source_object(read, path, env, 'source check inventory invalid JSON object')
    total = checks.get('total_count')
    rows = checks.get('check_runs')
    # Same ten-page bound as the single-case guard. Check completeness before
    # removing this workflow's own records or evaluating technical CI.
    incomplete = 'batch main checks incomplete'
    need(type(total) is int and 0 < total <= 1000, incomplete)
    need(isinstance(rows, list) and len(rows) == min(100, total), incomplete)
    if total > 100:
        rows = list(rows)
        for page in range(2, (total + 99) // 100 + 1):
            more = _read_source_object(read, path+'&page='+str(page), env,
                                       'source check inventory page invalid JSON object')
            page_rows = more.get('check_runs')
            need(more.get('total_count') == total and isinstance(page_rows, list)
                 and len(page_rows) == min(100, total-len(rows)), incomplete)
            rows.extend(page_rows)
    ids = [row.get('id') for row in rows if isinstance(row, dict)]
    need(len(ids) == total and all(type(i) is int and i > 0 for i in ids)
         and len(set(ids)) == total, incomplete)
    # This workflow's own rows, and the packaging lane's `package` row: packaging is
    # dispatched on main, so its row lands on the head this lane files from and says
    # nothing about the source's technical CI (issue #1220).
    rows = [r for r in rows if r.get('name') not in {'batch-source', 'submit-batch', 'package'}]
    need(REQUIRED_CHECKS <= {r.get('name') for r in rows}, 'batch technical checks missing')
    diagnostics.check_green(rows, 'batch main technical CI not green', REQUIRED_CHECKS)


def admission_guard(source, routes):
    """Diagnose admission at every phase, including after effects. Never retry or relax it."""
    try:
        source()
    except BaseException as error:
        print('APPROVED_BATCH_GUARD_SOURCE_REFUSED ' + diagnostics.reason(error))
        raise
    try:
        routes()
    except BaseException:
        # VPN exception strings may contain private transport details.
        print('APPROVED_BATCH_GUARD_ROUTE_REFUSED reason=ROUTE_CHECK_FAILED')
        raise


def private_heads(env):
    result = []
    for branch in ('main', '106-ledger'):
        request = urllib.request.Request('https://api.github.com/repos/reihlinstinct/parking-reports/git/ref/heads/'+branch,
            headers={'Authorization': 'Bearer '+env['BATCH_PRIVATE_CONTENTS_TOKEN'],
                     'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28'})
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=45) as response:
            raw = response.read(65537)
        need(len(raw) <= 65536, 'private history response too large')
        sha = json.loads(raw)['object']['sha']
        need(isinstance(sha, str) and re.fullmatch('[0-9a-f]{40}', sha), 'private history ref invalid')
        result.append(sha)
    return result


def bounded_history_tree(raw):
    """Count-only readiness signal and fixed refusal tokens, never private input."""
    def refuse(token):
        print('APPROVED_BATCH_HISTORY_REFUSED reason=' + token)
        raise ValueError('history metadata refused')
    if len(raw) > 8*1024*1024: refuse('BYTE_LIMIT')
    try:
        tree = json.loads(raw)
    except (ValueError, UnicodeError, RecursionError):
        refuse('INVALID_JSON')
    if not isinstance(tree, dict): refuse('INVALID_SHAPE')
    if tree.get('truncated') is True: refuse('TRUNCATED')
    if tree.get('truncated') is not False or not isinstance(tree.get('tree'), list):
        refuse('INVALID_SHAPE')
    if not tree['tree']: refuse('EMPTY_TREE')
    if len(tree['tree']) > 50000: refuse('ENTRY_LIMIT')
    print('APPROVED_BATCH_HISTORY_METADATA bytes=' + str(len(raw)) +
          ' entries=' + str(len(tree['tree'])) + ' maxBytes=8388608 maxEntries=50000')
    return tree


def history_snapshot(root, env, heads, photo_oids):
    destination = root / 'history.git'
    destination.mkdir(mode=0o700, exist_ok=False)
    # No shell, checkout, hooks, repo scripts, inherited credential helpers or
    # user-supplied URL/ref. Authorization stays in the child environment only.
    child = {k: env[k] for k in ('PATH', 'LANG', 'LC_ALL') if k in env}
    child.update(GIT_TERMINAL_PROMPT='0', GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL='/dev/null',
                 GIT_CONFIG_COUNT='3', GIT_CONFIG_KEY_0='http.https://github.com/.extraheader',
                 GIT_CONFIG_VALUE_0='AUTHORIZATION: basic '+base64.b64encode(
                     ('x-access-token:'+env['BATCH_PRIVATE_CONTENTS_TOKEN']).encode()).decode(),
                 GIT_CONFIG_KEY_1='http.followRedirects', GIT_CONFIG_VALUE_1='false',
                 GIT_CONFIG_KEY_2='credential.helper', GIT_CONFIG_VALUE_2='')
    subprocess.run(['git','-c','init.templateDir=','init','--bare',str(destination)],
                   check=True, env=child, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
    snapshots = []
    # Tree metadata includes blob sizes without downloading photo bodies.
    # git ls-tree -l on a partial clone would lazily fetch every old image.
    for sha in heads:
        need(re.fullmatch('[0-9a-f]{40}', sha), 'history commit identity refused')
        request = urllib.request.Request('https://api.github.com/repos/reihlinstinct/parking-reports/git/trees/'+sha+'?recursive=1',
            headers={'Authorization':'Bearer '+env['BATCH_PRIVATE_CONTENTS_TOKEN'],
                     'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'})
        from private_tree_read import read_complete_tree
        def fetch_tree():
            with urllib.request.build_opener(NoRedirect()).open(request, timeout=45) as response:
                return response.read(8*1024*1024+1)
        tree = read_complete_tree(fetch_tree, bounded_history_tree)
        snapshot = Snapshot.__new__(Snapshot)
        snapshot.repo, snapshot.commit, snapshot.entries = str(destination), sha, {}
        for row in tree['tree']:
            path = row['path']
            need(isinstance(path, str) and path not in snapshot.entries, 'history tree path invalid')
            if row['type'] == 'tree': continue
            need(isinstance(row.get('sha'), str) and re.fullmatch('[0-9a-f]{40}', row['sha']), 'history blob identity refused')
            snapshot.entries[path] = (row['mode'],row['type'],row['sha'],row.get('size',-1))
        snapshots.append(snapshot)
    wanted = set(photo_oids.values())
    objects = set()
    from approved_batch_history import PHOTOS, SCOPES, MAX_TOTAL
    size_total = 0
    for snapshot in snapshots:
        for path, (mode, kind, oid, size) in snapshot.entries.items():
            scope = path.startswith(SCOPES)
            claim = path.startswith(('api-trials/','api-issues/')) and path.endswith('.aesgcm')
            document = path.endswith('.json') and (scope or '/' not in path) and path != 'addresses.json'
            photo = scope and path.lower().endswith(PHOTOS) and oid in wanted
            if not (claim or document or photo): continue
            need(mode in ('100644', '100755') and kind == 'blob' and 0 <= size <= 25*1024*1024,
                 'historical object refused')
            if oid not in objects:
                objects.add(oid); size_total += size
    require_history(size_total <= MAX_TOTAL, 'history capacity refused', HistoryReason.CAPACITY)
    # Fetch canonical documents and current-photo candidates first. Folder validation
    # can require additional authenticated photos, inventoried below before scanning.
    need(all(re.fullmatch('[0-9a-f]{40}', oid) for oid in objects), 'history object identity refused')
    subprocess.run(['git','-C',str(destination),'fetch','--no-tags','--stdin',
                    'https://github.com/reihlinstinct/parking-reports.git'],
                   input=('\n'.join(sorted(objects))+'\n').encode(), env=child, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
    # A matching JSON alias can make its entire report folder relevant even when
    # the requested photo itself was not archived. Mirror the scanner's relevance
    # rule, then fetch all recognized sibling photos in one additional bounded batch.
    from issue_history_snapshot import contains
    from pathlib import PurePosixPath
    from live_batch_input import no_duplicates
    if env.get('BATCH_CONFIRM') not in {'FILE_APPROVED_ISSUE_BATCH_ONCE', RECOVERY_CONFIRM} or not photo_oids: return snapshots
    folders = set()
    for index, snapshot in enumerate(snapshots):
        for path, (_, _, oid, _) in snapshot.entries.items():
            scope = path.startswith(SCOPES)
            document = path.endswith('.json') and (scope or '/' not in path) and path != 'addresses.json'
            photo = scope and path.lower().endswith(PHOTOS) and oid in wanted
            hit = photo
            if document:
                value = json.loads(snapshot.read(path, 1024*1024), object_pairs_hook=no_duplicates,
                    parse_constant=lambda _: (_ for _ in ()).throw(ValueError('invalid history')))
                hit = contains(value, set(photo_oids))
            if hit:
                parts = PurePosixPath(path).parts
                if len(parts) >= 3 and parts[0] == 'reports':
                    folders.add((index, PurePosixPath(*parts[:2])))
    additional = set()
    for index, parent in folders:
        for path, (mode, kind, oid, size) in snapshots[index].entries.items():
            if not PurePosixPath(path).is_relative_to(parent) or not path.lower().endswith(PHOTOS): continue
            need(mode in ('100644', '100755') and kind == 'blob' and 0 <= size <= 25*1024*1024,
                 'historical object refused')
            if oid not in objects:
                objects.add(oid); additional.add(oid); size_total += size
    require_history(size_total <= MAX_TOTAL, 'history capacity refused', HistoryReason.CAPACITY)
    if additional:
        subprocess.run(['git','-C',str(destination),'fetch','--no-tags','--stdin',
                        'https://github.com/reihlinstinct/parking-reports.git'],
                       input=('\n'.join(sorted(additional))+'\n').encode(), env=child, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
    return snapshots


def verified_ack_source(env, package, *, archive, ledger, read=None):
    """Prove the pinned transport commit has the acknowledged history as its parent."""
    import copy
    import hashlib
    from issue_transport_lineage import ArchiveRevision, LedgerRevision, reuse_coordinates
    from private_tree_read import read_complete_tree
    pinned = env['BATCH_PRIVATE_REF']
    path = env['BATCH_PRIVATE_PATH']
    need(archive.commit == pinned, 'additional archive changes after transport')
    if read is None:
        def read(endpoint, limit):
            request = urllib.request.Request('https://api.github.com/repos/reihlinstinct/parking-reports/'+endpoint,
                headers={'Authorization':'Bearer '+env['BATCH_PRIVATE_CONTENTS_TOKEN'],
                         'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'})
            with urllib.request.build_opener(NoRedirect()).open(request, timeout=45) as response:
                return response.read(limit+1)
    meta = read('git/commits/'+pinned, 65536)
    need(len(meta)<=65536, 'transport commit metadata too large')
    commit = json.loads(meta)
    parents = commit.get('parents')
    need(commit.get('sha')==pinned and isinstance(parents,list) and len(parents)==1,
         'fixed transport must have one parent')
    parent = parents[0].get('sha')
    need(isinstance(parent,str) and re.fullmatch('[0-9a-f]{40}',parent), 'transport parent refused')
    tree = read_complete_tree(lambda:read('git/trees/'+parent+'?recursive=1',8*1024*1024),
                              bounded_history_tree)
    entries = {}
    for row in tree['tree']:
        name = row['path']
        need(isinstance(name,str) and name not in entries, 'archive parent tree path refused')
        if row['type']=='tree': continue
        need(re.fullmatch('[0-9a-f]{40}',row['sha']), 'archive parent object refused')
        entries[name] = (row['mode'],row['type'],row['sha'],row.get('size',-1))
    size = package.stat().st_size
    object_hash = hashlib.sha1(f'blob {size}\0'.encode(),usedforsecurity=False)
    ciphertext_hash = hashlib.sha256()
    with package.open('rb') as f:
        while chunk := f.read(65536):
            object_hash.update(chunk);ciphertext_hash.update(chunk)
    need(ciphertext_hash.hexdigest()==env['BATCH_APPROVED_OUTER_SHA256'], 'pinned ciphertext changed')
    ledger_revision = LedgerRevision(ledger.commit)
    # The v3 digest then compares the approved ledger revision to this exact live revision.
    reuse_coordinates(approved_archive=ArchiveRevision(parent,(),entries),
        approved_ledger=ledger_revision,live_archive=ArchiveRevision(pinned,(parent,),archive.entries),
        live_ledger=ledger_revision,transport_path=path,pinned_blob_oid=object_hash.hexdigest())
    approved_archive=copy.copy(archive)
    approved_archive.commit, approved_archive.entries=parent, entries
    return (approved_archive,ledger),path


def private_trees(env):
    """Read both complete current trees. Caller compares exact path/object identities."""
    result=[]
    for sha in private_heads(env):
        request=urllib.request.Request('https://api.github.com/repos/reihlinstinct/parking-reports/git/trees/'+sha+'?recursive=1',
            headers={'Authorization':'Bearer '+env['BATCH_PRIVATE_CONTENTS_TOKEN'],
                     'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'})
        from private_tree_read import read_complete_tree
        def fetch_tree():
            with urllib.request.build_opener(NoRedirect()).open(request,timeout=45) as response:
                return response.read(8*1024*1024+1)
        tree=read_complete_tree(fetch_tree,bounded_history_tree);rows={}
        for row in tree['tree']:
            if row['type']=='tree':continue
            need(row['mode'] in ('100644','100755') and row['type']=='blob' and
                 isinstance(row['path'],str) and row['path'] not in rows and
                 re.fullmatch('[0-9a-f]{40}',row['sha']),'private tree object refused')
            rows[row['path']]=row['sha']
        result.append(rows)
    return result


def run_general_preserving_receipts(root, manifests, adapter, claim_factory, reconcile, guard,
                                    run_id, password, groups=None):
    """General route: every COMPLETED receipt is persisted even when a later case stops the batch.

    The uncertain case is never written here; its primary claim keeps it for reconcile. The
    exception propagates so the caller prints the fixed stop line.
    """
    import approved_report_batch as general_batch
    done = []
    case_list = CaseList(manifests)
    try:
        general_batch.run_batch(manifests, api=adapter, claim_factory=claim_factory,
                                reconcile=reconcile, guard=guard, run_id=run_id, results=done, groups=groups,
                                on_receipt=case_list.observe)
    finally:
        # Completed receipts survive a later stop; claims keep the uncertain case.
        (Path(root)/'result.json.enc').write_bytes(encrypt_record({'reports': done}, password))
        case_list.persist(root, password)


BATCH_PHASES = frozenset({'INPUTS', 'SOURCE', 'IDENTITY', 'STAGING', 'FETCH', 'DECRYPT',
    'PACKAGE', 'HISTORY_HEADS', 'HISTORY_SNAPSHOT', 'HISTORY_RECONCILE', 'HISTORY_PERSIST',
    'ADMISSION_SOURCE', 'ADMISSION_ROUTE', 'RESERVATION_HISTORY', 'BRIDGE_SETUP', 'CONTROLLER'})


def safe_batch_failure(phase, error):
    """Closed diagnostic vocabulary only. No exception text, endpoint or response body."""
    phase = phase if type(phase) is str and phase in BATCH_PHASES else 'INPUTS'
    from fetch_live_batch import BatchFetchFailure
    if phase == 'CONTROLLER':
        from live_batch_hybrid import BridgePrepareFailure, BridgeLoginFailure
        if type(error) is BridgePrepareFailure:
            phase = 'BRIDGE_PREPARE'
        elif type(error) is BridgeLoginFailure:
            phase = 'BRIDGE_LOGIN'
    if type(error) is HistoryRefusal:
        value = error.reason
        reason = value.value if (phase in {'HISTORY_SNAPSHOT', 'HISTORY_RECONCILE', 'RESERVATION_HISTORY'}
                                 and type(value) is HistoryReason) else 'VALIDATION'
    elif type(error) is BatchFetchFailure:
        # Validate again at the public-output boundary, including mutated objects.
        value = error.reason
        reason = value if type(value) is str and (value in {
            'VALIDATION', 'REDIRECT', 'DIGEST', 'SIZE', 'TIMEOUT', 'TRANSPORT', 'LOCAL_IO', 'INTERNAL'} or
            re.fullmatch(r'HTTP_[345][0-9]{2}', value)) else 'INTERNAL'
    elif isinstance(error, urllib.error.HTTPError):
        status = error.code
        reason = 'HTTP_' + str(status) if type(status) is int and 300 <= status <= 599 else 'INTERNAL'
    elif isinstance(error, subprocess.TimeoutExpired) or isinstance(error, TimeoutError):
        reason = 'TIMEOUT'
    elif isinstance(error, urllib.error.URLError): reason = 'TRANSPORT'
    elif isinstance(error, (json.JSONDecodeError, InvalidSourceResponse)): reason = 'INVALID_JSON'
    elif isinstance(error, subprocess.CalledProcessError): reason = 'SUBPROCESS'
    elif isinstance(error, OSError): reason = 'LOCAL_IO'
    elif isinstance(error, ValueError): reason = 'VALIDATION'
    else: reason = 'INTERNAL'
    return 'APPROVED_BATCH_FAILURE phase=' + phase + ' reason=' + reason


def private_get(path, env, opener=None):
    """One fixed private-repo contents read. 404 is an answer, never retried."""
    request = urllib.request.Request(
        'https://api.github.com/repos/reihlinstinct/parking-reports/contents/' + path,
        headers={'Authorization': 'Bearer ' + env['BATCH_PRIVATE_CONTENTS_TOKEN'],
                 'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28'})
    try:
        with (opener or urllib.request.build_opener(NoRedirect())).open(request, timeout=45) as response:
            raw = response.read(MAX_RECORD + 1)
        need(len(raw) <= MAX_RECORD, 'private read too large')
        return True
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return False
        raise


def release_held_claim(env):
    """Lift exactly one held claim with an authenticated, create-only release marker.

    The claim itself is never modified. No VPN, bridge or municipal request runs
    on this route; reconciliation re-holds everything the release does not name.
    """
    identity = env['RELEASE_CLAIM_SHA256']
    need(private_get('api-trials/' + identity + '.aesgcm', env), 'claim is not held')
    need(not private_get('api-trials/' + identity + '.release.aesgcm', env), 'claim already released')
    record = dict(schemaVersion=1, kind='claim-release', claimSha256=identity,
                  runId=env['GITHUB_RUN_ID'])
    PrivateTrialRelease(identity, env['BATCH_PRIVATE_CONTENTS_TOKEN'],
                        env['TRIAL_DATA_KEY'].encode()).save(record)


PREFLIGHT_PREFIX = 'approved-batch-preflight-'


def package_route(env):
    """Which package reader this dispatch uses. The run and its preflight must agree."""
    recovering = env.get('BATCH_CONFIRM') == RECOVERY_CONFIRM
    issue = env.get('BATCH_CONFIRM') == 'FILE_APPROVED_ISSUE_BATCH_ONCE' or recovering
    direct = env.get('BATCH_CONFIRM') == fenced_direct_case.CONFIRM
    general = env.get('BATCH_CONFIRM') == 'FILE_APPROVED_REPORT_BATCH_ONCE' or direct
    return recovering, issue, direct, general


BATCH_LAYOUT_PIN = 'BATCH_APPROVED_BATCH_SHA256'


def verify_batch_pin(path, env):
    """Check the decrypted batch layout against the digest its dispatch declared.

    The pins file carries batchSha256 for the multi-case layout, and nothing read it: a
    dispatch could ship any package under a valid outer pin. The batch route must now name
    that digest and the decrypted file must match it before any reader opens it. Other
    routes carry their own pins, so a pin there is checked when present.
    """
    pin = env.get(BATCH_LAYOUT_PIN, '')
    if not pin:
        need(env.get('BATCH_CONFIRM') != 'FILE_APPROVED_REPORT_BATCH_ONCE', 'batch layout pin required')
        return None
    need(re.fullmatch('[0-9a-f]{64}', pin), 'batch layout pin refused')
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        while chunk := handle.read(65536):
            digest.update(chunk)
    need(digest.hexdigest() == pin, 'batch layout digest changed')
    return pin


def validate_package(root, env):
    """Read the decrypted package with the same reader the filing run itself uses."""
    recovering, issue, direct, general = package_route(env)
    verify_batch_pin(root/'input.zip', env)
    if issue:
        from issue_batch_package import validate as validate_issue_package
        if recovering:
            return validate_issue_package(root/'input.zip', recovery=True)
        return validate_issue_package(root/'input.zip')
    if general:
        import approved_report_batch as general_batch
        return general_batch.validate_batch_package(root/'input.zip')
    return validate(root/'input.zip')


def preflight_package(env):
    """Fetch, decrypt and validate the approved package with no municipal network.

    The packaging lane used to publish only the flat single-case layout, which this lane's
    reader must reject, and the refusal landed in PACKAGE/validate after the VPN was up.
    Running the same three stages ahead of the VPN step refuses a wrong artifact while no
    municipal path exists. Nothing here reaches the bridge, a claim or the city.
    """
    phase = 'INPUTS'
    root = None
    try:
        need(env.get('APPROVED_BATCH_ROUTE_ENABLED') == 'APPROVED_BATCH_V1', 'batch route not activated')
        phase = 'SOURCE'
        guard = release_source_guard if env.get('BATCH_CONFIRM') == RELEASE_CONFIRM else source_guard
        guard(env, wait=diagnostics.wait_from_env(env, 90))
        if env.get('BATCH_CONFIRM') == RELEASE_CONFIRM:
            # The release route files nothing and reads no package.
            print('APPROVED_BATCH_PREFLIGHT_SKIPPED_RELEASE')
            return 0
        phase = 'STAGING'
        # A per-run directory: two dispatches must never share a staging path.
        os.umask(0o077)
        root = Path(tempfile.mkdtemp(prefix=PREFLIGHT_PREFIX))
        from fetch_live_batch import stage
        phase = 'FETCH'
        stage(root/'input.zip.enc', env=env, encrypted_only=True)
        phase = 'DECRYPT'
        command = ['openssl','enc','-d','-aes-256-cbc','-pbkdf2','-md','sha256','-iter','200000',
                   '-in',str(root/'input.zip.enc'),'-out',str(root/'input.zip'),'-pass','env:TRIAL_DATA_KEY']
        subprocess.run(command, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        phase = 'PACKAGE'
        validate_package(root, env)
    except BaseException as error:
        print(safe_batch_failure(phase, error))
        print('APPROVED_BATCH_STAGE stage=preflight error=' + type(error).__name__)
        print('APPROVED_BATCH_STOPPED_RECONCILE_NO_REPLAY')
        return 1
    finally:
        if root is not None:
            shutil.rmtree(root, ignore_errors=True)
    print('APPROVED_BATCH_PREFLIGHT_OK')
    return 0


def main():
    env = os.environ
    if sys.argv[1:] == ['--preflight-package']:
        return preflight_package(env)
    if sys.argv[1:] == ['--source-only']:
        phase = 'SOURCE'
        guard = release_source_guard if env.get('BATCH_CONFIRM') == RELEASE_CONFIRM else source_guard
        try:
            guard(env, wait=diagnostics.wait_from_env(env, 90)); print('APPROVED_BATCH_SOURCE_VERIFIED'); return 0
        except BaseException as error:
            print('APPROVED_BATCH_SOURCE_REFUSED ' + diagnostics.reason(error)); return 1
    root = Path('/tmp/approved-case-batch')
    adapter = None
    phase = 'INPUTS'
    stage_name = 'start'
    try:
        need(not sys.argv[1:], 'batch arguments refused')
        need(env.get('APPROVED_BATCH_ROUTE_ENABLED') == 'APPROVED_BATCH_V1', 'batch route not activated')
        phase = 'SOURCE'
        # The release route has its own pinned inputs: the filing guard accepts only FILE_* confirms.
        guard = release_source_guard if env.get('BATCH_CONFIRM') == RELEASE_CONFIRM else source_guard
        try:
            guard(env, wait=diagnostics.wait_from_env(env, 90))
        except BaseException as error:
            print('APPROVED_BATCH_SOURCE_REFUSED ' + diagnostics.reason(error))
            raise
        if env.get('BATCH_CONFIRM') == RELEASE_CONFIRM:
            phase = 'RELEASE'
            stage_name = 'release'
            release_held_claim(env)
            print('APPROVED_CLAIM_RELEASED_RECONCILE_NO_REPLAY'); return 0
        phase = 'IDENTITY'
        stage_name = 'identity'
        child = take_bridge_identity(env)  # Before OpenSSL/Git: identity is JVM-only.
        phase = 'STAGING'
        os.umask(0o077); root.mkdir(mode=0o700, exist_ok=False)
        stage_name = 'fetch'
        from fetch_live_batch import stage
        phase = 'FETCH'
        stage(root/'input.zip.enc', env=env, encrypted_only=True)
        phase = 'DECRYPT'
        subprocess.run(['openssl','enc','-d','-aes-256-cbc','-pbkdf2','-md','sha256','-iter','200000',
                        '-in',str(root/'input.zip.enc'),'-out',str(root/'input.zip'),'-pass','env:TRIAL_DATA_KEY'],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        phase = 'PACKAGE'
        stage_name = 'validate'
        # The run and its preflight must read the package the same way; one function
        # answers for both so an edit here cannot drift from package_route's contract.
        recovering, issue, direct, general = package_route(env)
        verify_batch_pin(root/'input.zip', env)
        if issue:
            from issue_batch_package import validate as validate_issue_package, stage_photos as stage_issue_photos
            import approved_report_batch as general_batch
            package=validate_issue_package(root/'input.zip', recovery=True) if recovering else validate_issue_package(root/'input.zip')
            manifests,outgoing,trials,photo_oids,issue_approvals=package[:5]
            if recovering:
                from held_issue_recovery import verify_old_run
                verify_old_run(package[5], lambda path: github_read(path, env), env['GITHUB_RUN_ID'])
            stage_issue_photos(root,manifests,outgoing)
        elif general:
            # General route: any known numeric category, one or more photos per case.
            import approved_report_batch as general_batch
            manifests, outgoing, trials, photo_oids, groups = general_batch.validate_batch_package(root/'input.zip')
            if direct:
                fenced_direct_case.validate_case(manifests, groups)
            general_batch.stage_photos(root, manifests, outgoing, groups=groups)
        else:
            cases, trials, photos, photo_oids = validate(root/'input.zip')
            stage_photos(root, trials, photos)
        phase = 'HISTORY_HEADS'
        stage_name = 'history'
        heads = private_heads(env)
        phase = 'HISTORY_SNAPSHOT'
        snapshots = history_snapshot(root, env, heads, photo_oids)
        phase = 'HISTORY_RECONCILE'
        password = env['TRIAL_DATA_KEY'].encode()
        if issue:
            # Recomputed again by the controller. No new seed or silent acknowledgment.
            from issue_key_derivation import identity_key
            issue_seed=identity_key(password)
            history=dict(archiveCommit=heads[0],ledgerCommit=heads[1],issueMode=True)
        else:
            history = reconcile(snapshots, trials, password, photo_oids)
        require_history(private_heads(env) == heads, 'private history moved during scan', HistoryReason.MOVED)
        phase = 'HISTORY_PERSIST'
        (root/'history-check.json.enc').write_bytes(encrypt_record(history, password))
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from trial.l2tp import verify_municipal_routes

        def guard():
            nonlocal phase
            def checked_source():
                nonlocal phase
                phase = 'ADMISSION_SOURCE'
                source_guard(env)
            def checked_routes():
                nonlocal phase
                phase = 'ADMISSION_ROUTE'
                verify_municipal_routes()
            admission_guard(checked_source, checked_routes)
            phase = 'CONTROLLER'

        def reconcile_current(approved):
            nonlocal phase
            phase = 'RESERVATION_HISTORY'
            # No prior claim has been created yet. Freshness is checked again
            # immediately before the controller preflight/reservation boundary.
            require_history(approved == trials, 'batch history changed before reservation')
            require_history(private_heads(env) == heads, 'batch history changed before reservation',
                            HistoryReason.MOVED)

        stage_name = 'guard'
        guard()
        stage_name = 'bridge'
        child.update(BATCH_CASES_AUTHORIZED='APPROVED_REPORTS_ONCE' if general or issue else 'APPROVED_CASES_ONCE',
                     BATCH_PRIVATE_ROOT=str(root))
        phase = 'BRIDGE_SETUP'
        cp = Path('app/build/batch-bridge/classpath.txt').read_text().strip()
        need(bool(cp), 'batch production bridge unavailable')
        from live_batch_hybrid import BridgeAdapter
        with (root/'bridge-private.stderr').open('wb') as error:
            bridge_class = 'ApprovedReportBatchBridge' if general or issue else 'ApprovedCaseBatchBridge'
            adapter = BridgeAdapter(['java','-cp',cp,'io.github.reihlinstinct.reporter.municipal.'+bridge_class],child,error)
            claims = lambda original: PrivateTrialClaim(original,env['BATCH_PRIVATE_CONTENTS_TOKEN'],password)
            phase = 'CONTROLLER'
            stage_name = 'execute'  # Municipal execution and receipt writing: guard() above is done.
            if issue:
                from ci_issue_batch import execute as execute_issues
                done=[]
                try:
                    if recovering:
                        from held_issue_recovery import execute as recover_issue
                        done.append(recover_issue(manifests[0], issue_approvals[0], package[5], snapshots=snapshots,
                            photo_oids=photo_oids,key_id='ci-issue-v1',seed=issue_seed,password=password,
                            token=env['BATCH_PRIVATE_CONTENTS_TOKEN'],api=adapter,guard=guard,
                            current_trees=lambda:private_trees(env),run_id=env['GITHUB_RUN_ID']))
                        result=dict(outcome='complete')
                    else:
                        result=execute_issues(manifests,issue_approvals,snapshots=snapshots,
                            photo_oids=photo_oids,key_id='ci-issue-v1',seed=issue_seed,password=password,
                            token=env['BATCH_PRIVATE_CONTENTS_TOKEN'],api=adapter,guard=guard,
                            current_trees=lambda:private_trees(env),run_id=env['GITHUB_RUN_ID'],results=done,
                            reuse_source=lambda:verified_ack_source(env,root/'input.zip.enc',archive=snapshots[0],ledger=snapshots[1]),
                            observer=lambda event: print('APPROVED_ISSUE_EFFECT code=' + event.value))
                    need(result['outcome']=='complete','conscious issue warning acknowledgment required')
                finally:
                    (root/'result.json.enc').write_bytes(encrypt_record({'reports':done},password))
            elif direct:
                from private_original_hold import PrivateOriginalHold
                done = []
                case_list = CaseList(manifests)
                token = env['BATCH_PRIVATE_CONTENTS_TOKEN']
                try:
                    fenced_direct_case.run_single(manifests, api=adapter,
                        claim_factory=lambda identity, ack: PrivateTrialClaim(identity, token, password, acknowledged=ack),
                        reconcile=reconcile_current, guard=guard, heads=lambda: private_heads(env),
                        archive_tree=lambda: private_trees(env)[0], snapshots=snapshots,
                        hold=PrivateOriginalHold(token), run_id=env['GITHUB_RUN_ID'], results=done, groups=groups,
                        on_receipt=case_list.observe)
                finally:
                    (root/'result.json.enc').write_bytes(encrypt_record({'reports':done}, password))
                    case_list.persist(root, password)
            elif general:
                run_general_preserving_receipts(root, manifests, adapter, claims,
                                                reconcile_current, guard, env['GITHUB_RUN_ID'], password, groups=groups)
            else:
                results = run(cases, api=adapter, claim_factory=claims,
                              reconcile=reconcile_current, guard=guard, run_id=env['GITHUB_RUN_ID'])
                (root/'result.json.enc').write_bytes(encrypt_record({'reports':results}, password))
        print('APPROVED_BATCH_COMPLETE_ENCRYPTED_RECEIPTS_NO_REPLAY'); return 0
    except BaseException as error:
        print(safe_batch_failure(phase, error))
        # Fixed stage token and exception class name only: never the message (may hold private detail).
        kind = 'ValueError' if type(error) is HistoryRefusal else type(error).__name__
        print('APPROVED_BATCH_STAGE stage=' + stage_name + ' error=' + kind)
        print('APPROVED_BATCH_STOPPED_RECONCILE_NO_REPLAY'); return 1
    finally:
        if adapter is not None: adapter.close()


if __name__ == '__main__': raise SystemExit(main())
