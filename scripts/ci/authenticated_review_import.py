"""Offline authenticated email-review verifier. Never writes GitHub status or review objects.

Trust roots and provider attestations must come from an independently provisioned bridge,
not a PR, email, or coordinator comment. Empty roots disable import. Native gates remain.
"""
import base64
import copy
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path

DOMAIN = b'instinct-email-review-v1\0'
MAX_BYTES = 262144
SHA = re.compile(r'[0-9a-f]{40}')
HASH = re.compile(r'[0-9a-f]{64}')


def need(ok, why):
    if not ok:
        raise ValueError(why)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()


def unique(pairs):
    result = {}
    for key, value in pairs:
        need(key not in result, 'duplicate JSON key')
        result[key] = value
    return result


def decode(raw):
    need(isinstance(raw, bytes) and len(raw) <= MAX_BYTES, 'bounded bytes required')
    try:
        return json.loads(raw, object_pairs_hook=unique,
                          parse_constant=lambda _: (_ for _ in ()).throw(ValueError('invalid number')))
    except (RecursionError, UnicodeError, TypeError) as e:
        raise ValueError('invalid or excessively nested JSON') from e


def text(value, minimum=1, maximum=16000):
    return isinstance(value, str) and minimum <= len(value.strip()) <= maximum


def sha(value):
    return isinstance(value, str) and SHA.fullmatch(value) is not None


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def verify_signature(public_key, payload, signature):
    """OpenSSL Ed25519 verification; no shell or attacker-selected program/path."""
    need(isinstance(public_key, str) and public_key.startswith('-----BEGIN PUBLIC KEY-----'), 'public key required')
    try:
        signature = base64.b64decode(signature, validate=True)
    except (ValueError, TypeError):
        raise ValueError('invalid signature encoding')
    need(len(signature) == 64, 'Ed25519 signature required')
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        for name, data in [('key.pem', public_key.encode()), ('message', DOMAIN + canonical(payload)), ('signature', signature)]:
            (td / name).write_bytes(data)
        result = subprocess.run(['openssl', 'pkeyutl', '-verify', '-pubin', '-inkey', str(td / 'key.pem'),
                                 '-rawin', '-in', str(td / 'message'), '-sigfile', str(td / 'signature')],
                                capture_output=True, timeout=10, check=False)
        need(result.returncode == 0, 'signature not verified')


def authenticate(raw, roots, *, repo, number, now):
    """Authenticate a bridge fact, not the external message's instructions.

    A trusted bridge authenticates actual provider sender security, fetches the complete
    immutable provider message, and binds a bounded explicit coverage statement to it.
    Root enrollment is outside this verifier and needs its own reviewed owner authority.
    """
    envelope = decode(raw)
    need(isinstance(envelope, dict) and set(envelope) == {'key_id', 'payload', 'signature'}, 'envelope shape')
    root = roots.get(envelope['key_id'])
    need(isinstance(root, dict), 'unprovisioned trust root')
    p = envelope['payload']
    need(isinstance(p, dict), 'payload shape')
    verify_signature(root.get('public_key'), p, envelope['signature'])
    fields = {'schema', 'repo', 'pr', 'reviewer', 'sender', 'provider_account', 'provider_message_id',
              'rfc_message_id', 'message_sha256', 'auth', 'observed_at', 'expires_at', 'sequence',
              'revision', 'base_sha', 'issued_at', 'coverage', 'body', 'revoked', 'attachments'}
    need(set(p) == fields and type(p['schema']) is int and p['schema'] == 1, 'payload fields')
    need(type(number) is int and number > 0 and type(p['pr']) is int and p['repo'] == repo and p['pr'] == number, 'wrong review target')
    reviewer = root.get('reviewers', {}).get(p['reviewer'])
    need(isinstance(reviewer, dict) and set(reviewer) == {'sender', 'author_identity'}
         and p['sender'] == reviewer['sender'] and text(reviewer['author_identity']), 'reviewer binding')
    need(isinstance(root.get('coordinator_identities'), list) and root['coordinator_identities']
         and all(text(x) for x in root['coordinator_identities']), 'coordinator identity bindings required')
    need(p['provider_account'] == root.get('provider_account'), 'provider account binding')
    need(isinstance(p['auth'], dict) and set(p['auth']) == {'authenticated_sender', 'complete_message', 'quarantined'}
         and p['auth']['authenticated_sender'] is True and p['auth']['complete_message'] is True
         and p['auth']['quarantined'] is False, 'sender authentication missing')
    for field in ('provider_message_id', 'rfc_message_id'):
        need(text(p[field], maximum=300), 'message identity missing')
    need(isinstance(p['message_sha256'], str) and HASH.fullmatch(p['message_sha256']), 'message digest missing')
    need(type(p['observed_at']) is int and type(p['expires_at']) is int and
         root.get('not_before', 0) <= p['observed_at'] <= now < p['expires_at'] <= root.get('not_after', 0)
         and p['expires_at'] - p['observed_at'] <= 86400, 'expired or future evidence')
    need(type(p['sequence']) is int and p['sequence'] > 0 and type(p['revoked']) is bool, 'sequence/revocation missing')
    need(sha(p['revision']) and sha(p['base_sha']) and text(p['body']), 'revision/base/body missing')
    need(type(p['issued_at']) is int and 0 < p['issued_at'] <= p['observed_at'], 'stable issuance time missing')
    need(isinstance(p['attachments'], list) and len(p['attachments']) <= 10, 'attachments shape')
    for a in p['attachments']:
        need(isinstance(a, dict) and set(a) == {'name', 'sha256'} and text(a['name'], maximum=200)
             and isinstance(a['sha256'], str) and HASH.fullmatch(a['sha256']), 'attachment digest missing')
    c = p['coverage']
    need(isinstance(c, dict) and set(c) == {'complete', 'files', 'rationale', 'prior_fact', 'delta_sha256'}, 'coverage shape')
    need(c['complete'] is True and text(c['rationale'], 20) and isinstance(c['files'], list)
         and 0 < len(c['files']) < 300 and len(set(c['files'])) == len(c['files']), 'coverage incomplete')
    need(all(text(f, maximum=500) and not f.startswith('/') and '..' not in f.split('/') for f in c['files']), 'coverage path')
    need(c['prior_fact'] is None or (text(c['prior_fact']) and isinstance(c['delta_sha256'], str)
         and HASH.fullmatch(c['delta_sha256'])), 'prior coverage binding')
    need(c['prior_fact'] is not None or c['delta_sha256'] is None, 'unbound delta')
    # Freshness is an attestation about the same immutable fact, not its identity.
    content = {k: v for k, v in p.items() if k not in ('observed_at', 'expires_at')}
    return dict(fact_id='mail:' + digest(content), evidence_sha256=digest(content),
                author_identity=reviewer['author_identity'],
                coordinator_identities=copy.deepcopy(root['coordinator_identities']), **copy.deepcopy(p))


def verify_snapshot(fetch, roots, *, repo, number, now, head, base_sha, author, changed_files, compare, decision, historical_decisions):
    """Two complete bridge snapshots bracket source/disposition checks. No native proxy.

    fetch must read the independently authenticated bridge's complete current target feed,
    including revocations. The bridge must reject rollback against durable sequence state.
    Callers cannot use an arbitrary file or coordinator-provided snapshot as that feed.
    """
    need(isinstance(historical_decisions, list) and 0 < len(historical_decisions) <= 100, 'complete trusted decision history required')
    need(historical_decisions[-1] == decision, 'latest decision differs')
    sticky = set()
    for old in historical_decisions:
        need(isinstance(old, dict) and old.get('base_sha') == base_sha
             and isinstance(old.get('reviews'), list), 'historical decision malformed or base differs')
        for inv in old['reviews']:
            need(isinstance(inv, dict) and isinstance(inv.get('findings'), list), 'historical inventory malformed')
            for f in inv['findings']:
                need(isinstance(f, dict) and type(f.get('material')) is bool, 'historical finding malformed')
                if f['material']:
                    sticky.add((inv.get('fact_id'), f.get('id')))
    first = fetch(repo, number)
    need(isinstance(first, list) and len(first) <= 100, 'bounded complete feed required')
    facts = [authenticate(raw, roots, repo=repo, number=number, now=now) for raw in first]
    latest = {}
    ids = set()
    all_facts = {}
    sequences = set()
    for f in facts:
        need(f['base_sha'] == base_sha, 'reviewed base differs')
        need(f['fact_id'] not in ids, 'duplicate fact')
        ids.add(f['fact_id']);all_facts[f['fact_id']] = f
        need((f['reviewer'], f['sequence']) not in sequences, 'ambiguous reviewer sequence')
        sequences.add((f['reviewer'], f['sequence']))
        prior = latest.get(f['reviewer'])
        if prior is None or f['sequence'] > prior['sequence']:
            latest[f['reviewer']] = f
    def independent(f):
        identities = {str(f[k]).casefold() for k in ('reviewer', 'sender', 'author_identity')}
        return author.casefold() not in identities and not identities.intersection(
            str(x).casefold() for x in f['coordinator_identities'])
    active = {f['fact_id']: f for f in latest.values() if not f['revoked'] and independent(f)}
    need(isinstance(decision, dict) and decision.get('head') == head and decision.get('base_sha') == base_sha and decision.get('complete_inventory') is True, 'current decision required')
    fact = active.get(decision.get('fact_id'))
    need(fact is not None and decision.get('evidence_sha256') == fact['evidence_sha256'], 'genuine current independent fact required')
    need(fact['revision'] == head, 'import requires exact current revision')
    comparisons = []
    def source_files(value):
        need(isinstance(value, list) and 0 < len(value) < 300 and
             all(text(f, maximum=500) and not f.startswith('/') and '..' not in f.split('/') for f in value)
             and len(set(value)) == len(value), 'bounded source inventory required')
        return sorted(value)
    def delta(old, new):
        need(callable(compare), 'actual comparison source required')
        value = compare(base_sha, old, new)
        comparisons.append((old, new, copy.deepcopy(value)))
        need(isinstance(value, dict) and value.get('status') == 'ahead'
             and type(value.get('total_commits')) is int and 0 < value['total_commits'] <= 250
             and len(value.get('commits', [])) == value['total_commits']
             and 0 < len(value.get('files', [])) < 300, 'comparison incomplete or unrelated')
        fields = ('filename', 'previous_filename', 'status', 'sha', 'additions', 'deletions', 'changes', 'patch')
        return value, digest([{k: f.get(k) for k in fields} for f in value['files']])
    coverage_ids = set()
    def coverage(current, required_files, visiting):
        need(current['fact_id'] not in visiting and len(visiting) < 20, 'coverage cycle or depth')
        visiting = visiting | {current['fact_id']}
        coverage_ids.add(current['fact_id'])
        c = current['coverage']
        if c['prior_fact'] is None:
            need(sorted(c['files']) == sorted(required_files), 'source coverage differs')
            return
        old = all_facts.get(c['prior_fact'])
        need(old is not None and not old['revoked'] and old['reviewer'] == current['reviewer']
             and old['sequence'] < current['sequence'], 'prior source assessment unavailable')
        value, fingerprint = delta(old['revision'], current['revision'])
        need(fingerprint == c['delta_sha256'] and
             sorted(c['files']) == sorted(f['filename'] for f in value['files']), 'affected coverage differs')
        # Exact original base-to-reviewed source list comes from the same trusted
        # source reader, never inferred by subtracting paths (renames/deletes).
        old_files = compare(base_sha, None, old['revision'])
        comparisons.append((None, old['revision'], copy.deepcopy(old_files)))
        source_files(old_files)
        coverage(old, old_files, visiting)
    source_files(changed_files)
    if fact['coverage']['prior_fact'] is not None:
        need(callable(compare), 'actual comparison source required')
        current_files = compare(base_sha, None, head)
        comparisons.append((None, head, copy.deepcopy(current_files)))
        need(source_files(current_files) == source_files(changed_files), 'current source inventory differs')
    coverage(fact, changed_files, set())
    need(text(decision.get('rationale'), 20), 'reasoned decision missing')
    entries = decision.get('reviews')
    need(isinstance(entries, list) and len(entries) <= 100, 'bounded dispositions required')
    need(all_facts.keys() >= {fid for fid, _ in sticky}, 'historical material fact unavailable')
    required = set(active) | coverage_ids | {fid for fid, _ in sticky}
    mapped = set()
    for inv in entries:
        need(isinstance(inv, dict), 'disposition entry malformed')
        f = all_facts.get(inv.get('fact_id'))
        need(f is not None and f['fact_id'] not in mapped and inv.get('evidence_sha256') == f['evidence_sha256'], 'disposition evidence differs')
        mapped.add(f['fact_id'])
        need(inv.get('complete_inventory') is True and text(inv.get('rationale'), 20), 'complete reasoned inventory required')
        findings = inv.get('findings')
        need(isinstance(findings, list) and 0 < len(findings) <= 100, 'finding inventory required')
        names = set()
        for finding in findings:
            need(isinstance(finding, dict), 'finding entry malformed')
            need(text(finding.get('id')) and finding['id'] not in names and finding.get('source') == 'body'
                 and type(finding.get('material')) is bool and text(finding.get('rationale'), 20), 'finding shape')
            names.add(finding['id'])
            if finding['material'] or (f['fact_id'], finding['id']) in sticky:
                fresh = all_facts.get(finding.get('fresh_fact_id'))
                need(finding.get('action') == 'resolved' and finding.get('tests_verified') is True
                     and text(finding.get('test_evidence'), 20) and fresh is not None
                     and not fresh['revoked'] and independent(fresh)
                     and fresh['issued_at'] > f['issued_at']
                     and fresh['revision'] != f['revision'], 'material fix/tests/fresh review required')
                delta(f['revision'], fresh['revision'])
                # The current qualified primary chain must include the affected
                # fresh fact, rather than an unrelated review at the same commit.
                chain = fact
                while chain['fact_id'] != fresh['fact_id'] and chain['coverage']['prior_fact']:
                    chain = all_facts[chain['coverage']['prior_fact']]
                need(chain['fact_id'] == fresh['fact_id'], 'fresh review outside qualified coverage chain')
            else:
                need(finding.get('action') in ('no_finding', 'rejected'), 'blocking or deferred finding unsupported')
    need(required <= mapped, 'active or historical review disposition missing')
    current_keys = {(inv['fact_id'], f['id']) for inv in entries for f in inv['findings']}
    need(sticky <= current_keys, 'historical material finding omitted or renamed')
    for old, new, value in comparisons:
        fresh_value = compare(base_sha, old, new)
        need((source_files(value) == source_files(fresh_value)) if old is None else value == fresh_value,
             'comparison evidence changed')
    need(first == fetch(repo, number), 'bridge evidence changed')
    return dict(qualified=True, disposed=True, fact_id=fact['fact_id'], evidence_sha256=fact['evidence_sha256'])


def assess(bridge_fetch, trusted_snapshot, roots, *, repo, number, now, compare=None):
    """Read-only integration port. No workflow activation and no status writes.

    trusted_snapshot reads current PR/head/author, exact full changed-file inventory and
    the COMPLETE authenticated coordinator decision history from trusted-base GitHub
    APIs. Native reviews are kept separate and remain independently blocking. Neither
    port may come from PR source, an email URL, or an asserted coordinator copy.
    """
    first = trusted_snapshot(repo, number)
    need(isinstance(first, dict) and set(first) == {'open', 'head', 'base_sha', 'author', 'files', 'decisions'}, 'trusted snapshot shape')
    need(first['open'] is True and sha(first['head']) and sha(first['base_sha']) and text(first['author']), 'current open PR required')
    need(isinstance(first['decisions'], list) and first['decisions'], 'trusted coordinator history required')
    decision = first['decisions'][-1]
    result = verify_snapshot(bridge_fetch, roots, repo=repo, number=number, now=now,
        head=first['head'], base_sha=first['base_sha'], author=first['author'], changed_files=first['files'], compare=compare,
        decision=decision, historical_decisions=first['decisions'])
    need(first == trusted_snapshot(repo, number), 'head/source/decision evidence changed')
    return result


def refusal_contract(function):
    def wrapped(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except (AttributeError, KeyError, TypeError, RecursionError, OverflowError) as e:
            raise ValueError('malformed verification input') from e
    return wrapped


authenticate = refusal_contract(authenticate)
verify_snapshot = refusal_contract(verify_snapshot)
assess = refusal_contract(assess)
