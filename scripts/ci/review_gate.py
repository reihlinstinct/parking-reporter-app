"""Trusted-base review status writer. Never import, fetch or execute PR source code.

A GitHub Actions status is NOT a distinct trust identity from other workflows.
Do not enable auto-merge on the strength of this check alone. See #518.
"""
import hashlib
import json
import os
import re
import urllib.request

CONTEXT = 'Independent review gate'
REVIEWERS = {'reihl', 'reihl-poke', 'reihl-folk', 'reihl-tab', 'reihl-pally'}
PASS = re.compile(r'^Verdict:\s*PASS\b', re.I)
VERDICT = re.compile(r'\bVerdict\b', re.I)
BLOCK = re.compile(r'\b(?:FAIL|BLOCK|CHANGES\s+REQUESTED)\b', re.I)


def verdict(body):
    """Only prose verdicts count; ambiguous verdicts block rather than fail open."""
    body = re.sub(r'(?s)<!--.*?(?:-->|$)', '', body or '')
    fence = None
    found_pass = False
    for raw in body.splitlines():
        marker = re.match(r'^ {0,3}(`{3,}|~{3,})', raw)
        if marker:
            token = marker.group(1)
            if fence is None:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence) and raw.strip() == token:
                fence = None
            continue
        if fence:
            continue
        # Blocks scan indented/quoted text too: missing a block must never fail open.
        line = re.sub(r'^(?:[-+*] |\d+[.)] )', '', raw.strip())
        line = re.sub(r'[*_`]', '', line)
        if not VERDICT.search(line):
            continue
        if BLOCK.search(line):
            return 'block'
        if raw.startswith(('    ', '\t')) or raw.lstrip().startswith('>'):
            continue
        if not PASS.match(line):
            return 'block'
        found_pass = True
    return 'pass' if found_pass else None


# Only this repository's coordinator may attest a complete manual inventory.
# This is an evidence verifier, not a semantic classifier of arbitrary prose.
DISPOSITION_AUTHORS = {'reihlinstinct'}
DISPOSITION_PREFIX = 'Review finding disposition v1\n'


def evidence_hash(review, comments):
    evidence = {'review': {k: review.get(k) for k in
                ('id', 'commit_id', 'state', 'body')},
                'comments': [{k: c.get(k) for k in
                    ('id', 'body', 'path', 'line', 'original_line', 'commit_id')}
                    for c in sorted(comments, key=lambda c: c['id'])
                    if c.get('pull_request_review_id') == review['id']]}
    return hashlib.sha256(json.dumps(evidence, sort_keys=True,
        separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()


def issue_linked(review, head, comments, attestations, issues, repo):
    """Verify maintainer's explicit complete, nonmaterial finding inventory.

    Arbitrary prose cannot be exhaustively classified by regex. The maintainer
    must read the full review and attest completeness/materiality. Every inline
    comment plus the review body must have an inventory entry. Multiple findings
    in one source need separate entries, a responsibility kept with that human
    classification step rather than falsely claimed as automatic detection.
    """
    if review.get('state') not in ('COMMENTED', 'CHANGES_REQUESTED'):
        return False
    expected = {'body'} | {str(c['id']) for c in comments
                          if c.get('pull_request_review_id') == review['id']}
    fingerprint = evidence_hash(review, comments)
    candidates = []
    for comment in attestations:
        user = comment.get('user') or {}
        body = comment.get('body') or ''
        if (user.get('login') not in DISPOSITION_AUTHORS or user.get('type') == 'Bot'
                or not body.startswith(DISPOSITION_PREFIX)):
            continue
        try:
            record = json.loads(body[len(DISPOSITION_PREFIX):])
        except (ValueError, TypeError):
            continue
        if isinstance(record, dict) and record.get('review_id') == review['id'] and record.get('head') == head:
            candidates.append((comment['id'], record))
    if not candidates:
        return False
    record = max(candidates, key=lambda item: item[0])[1]
    if (record.get('evidence_sha256') != fingerprint
            or record.get('complete_inventory') is not True
            or record.get('all_nonmaterial') is not True):
        return False
    findings = record.get('findings')
    if not isinstance(findings, list) or not findings or len(findings) > 100:
        return False
    sources, identifiers = set(), set()
    for finding in findings:
        if not isinstance(finding, dict):
            return False
        identifier, source = finding.get('id'), finding.get('source')
        if (not isinstance(identifier, str) or not identifier.strip()
                or identifier in identifiers or source not in expected
                or finding.get('material') is not False
                or not isinstance(finding.get('summary'), str)
                or not finding['summary'].strip()):
            return False
        identifiers.add(identifier)
        sources.add(source)
        number, fix = finding.get('issue'), finding.get('proposed_fix')
        if (type(number) is not int or number <= 0 or not isinstance(fix, str)
                or len(fix.strip()) < 20):
            return False
        issue = issues.get(number) or {}
        if (issue.get('pull_request') is not None or issue.get('number') != number
                or issue.get('repository_url') != 'https://api.github.com/repos/' + repo
                or issue.get('state') != 'open'
                or fix not in (issue.get('body') or '')):
            return False
    return sources == expected


def evaluate(head, reviews, author, comments=(), attestations=(), issues=None, repo=""):
    """Keep each trusted account's latest decision, not its latest incidental note."""
    issues = issues or {}
    latest = {}
    for r in sorted(reviews, key=lambda r: r.get('id', 0)):
        user = r.get('user') or {}
        if user.get('login') not in REVIEWERS or user.get('type') == 'Bot' or user.get('login') == author:
            continue
        if r.get('commit_id') != head:
            continue
        decision = verdict(r.get('body'))
        state = r.get('state')
        if state not in ('CHANGES_REQUESTED', 'APPROVED', 'DISMISSED') and decision is None and not issue_linked(r, head, comments, attestations, issues, repo):
            continue
        latest[user['login']] = (r, decision)
    passed = []
    for login, (r, decision) in latest.items():
        state = r.get('state')
        if state == 'DISMISSED':
            continue
        if state not in ('COMMENTED', 'APPROVED', 'CHANGES_REQUESTED'):
            continue
        if re.search(r'not independent|Instinct task agent', r.get('body') or '', re.I):
            continue
        if issue_linked(r, head, comments, attestations, issues, repo):
            passed.append(login)
        elif state == 'CHANGES_REQUESTED' or decision == 'block':
            return False, 'Independent findings lack verified nonmaterial issue mapping'
        elif decision == 'pass':
            passed.append(login)
    return (True, 'Independent exact-head review and disposition verified') if passed else (False, 'No valid independent PASS at this head')


class Client:
    def __init__(self, repo, token):
        self.base = 'https://api.github.com/repos/' + repo
        self.token = token

    def api(self, path, data=None):
        req = urllib.request.Request(self.base + path,
            data=None if data is None else json.dumps(data).encode(),
            headers={'Authorization': 'Bearer ' + self.token,
                     'Accept': 'application/vnd.github+json', 'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)

    def pages(self, path):
        result = []
        for page in range(1, 101):
            rows = self.api(path + ('&' if '?' in path else '?') + f'per_page=100&page={page}')
            result.extend(rows)
            if len(rows) < 100:
                return result
        raise RuntimeError('Review pagination limit reached; refusing success')

    def status(self, head, state, description):
        result = self.api('/statuses/' + head, {'state': state, 'context': CONTEXT,
            'description': description, 'target_url': os.environ.get('RUN_URL', '')})
        # GitHub's commit-status response identifies the SHA in url, not a sha field.
        if (result.get('url') != self.base + '/statuses/' + head
                or result.get('context') != CONTEXT or result.get('state') != state):
            raise RuntimeError('Status response did not identify the exact requested head')


# One diagnostics candidate only. This is review-status eligibility, never
# deployment permission. Keep Main semantics unchanged; no event data is trusted.
ISOLATED_BASE = 'submission/stable-approved-parking'
ISOLATED_HEAD = 'fix/stable-diagnostic-candidate'
ISOLATED_SHA = '870240f4d5c61bd9d6c2c7ba475d9a851353d13a'


def eligible(pr):
    if pr.get('state') != 'open':
        return False
    if pr.get('base', {}).get('ref') == 'main':
        return True
    expected = 'reihlinstinct/parking-reporter-app'
    return (pr.get('number') == 892 and
            pr.get('base', {}).get('ref') == ISOLATED_BASE and
            pr.get('base', {}).get('repo', {}).get('full_name') == expected and
            pr.get('head', {}).get('ref') == ISOLATED_HEAD and
            pr.get('head', {}).get('sha') == ISOLATED_SHA and
            pr.get('head', {}).get('repo', {}).get('full_name') == expected and
            pr.get('user', {}).get('login') == 'reihlinstinct')


def same_candidate(current, original):
    return (eligible(current) and current.get('base', {}).get('ref') ==
            original.get('base', {}).get('ref') and
            current.get('head', {}).get('sha') == original.get('head', {}).get('sha'))


def update(client, number):
    path = '/pulls/' + str(number)
    pr = client.api(path)
    if not eligible(pr):
        return
    head = pr['head']['sha']
    client.status(head, 'pending', 'Checking the current independent review state')
    try:
        def snapshot():
            reviews = client.pages(path + '/reviews')
            needs_mapping = any(r.get('state') in ('COMMENTED', 'CHANGES_REQUESTED')
                and (r.get('state') == 'CHANGES_REQUESTED' or verdict(r.get('body')) != 'pass')
                for r in reviews)
            if not needs_mapping:
                return reviews, [], [], {}
            comments = client.pages(path + '/comments')
            attestations = client.pages('/issues/' + str(number) + '/comments')
            numbers = set()
            for c in attestations:
                if ((c.get('user') or {}).get('login') not in DISPOSITION_AUTHORS
                        or not (c.get('body') or '').startswith(DISPOSITION_PREFIX)):
                    continue
                try:
                    record = json.loads(c['body'][len(DISPOSITION_PREFIX):])
                    if isinstance(record, dict) and record.get('head') == head:
                        numbers.update(f['issue'] for f in record.get('findings', [])
                            if isinstance(f, dict) and type(f.get('issue')) is int and f['issue'] > 0)
                except (ValueError, TypeError, KeyError, AttributeError):
                    continue
            if len(numbers) > 100:
                raise RuntimeError('Disposition issue limit exceeded')
            issues = {n: client.api('/issues/' + str(n)) for n in sorted(numbers)}
            return reviews, comments, attestations, issues
        evidence = snapshot()
        if not same_candidate(client.api(path), pr):
            client.status(head, 'failure', 'Head changed during evaluation; awaiting a fresh run')
            return
        fresh = snapshot()
        # Edits/dismissals/finding comments/issue changes all invalidate this sweep.
        # A later event starts a new evaluation using the current evidence.
        if evidence != fresh:
            client.status(head, 'failure', 'Review or issue evidence changed; awaiting a fresh run')
            return
        ok, reason = evaluate(head, evidence[0], pr['user']['login'],
            *evidence[1:], repo=os.environ.get('GITHUB_REPOSITORY', ''))
        if not same_candidate(client.api(path), pr):
            client.status(head, 'failure', 'Head changed during evaluation; awaiting a fresh run')
            return
        client.status(head, 'success' if ok else 'failure', reason)
    except Exception:
        client.status(head, 'failure', 'Review verification failed; no merge authorization')
        raise


def main():
    client = Client(os.environ['GITHUB_REPOSITORY'], os.environ['GH_TOKEN'])
    # Ignore event payloads; sweep current PRs after coalesced events.
    numbers = sorted({p['number'] for base in ('main', ISOLATED_BASE)
        for p in client.pages('/pulls?state=open&base='+base) if eligible(p)})
    failed = False
    for number in numbers:
        try:
            update(client, number)
        except Exception:
            failed = True  # continue so one bad PR never leaves later PRs unchecked
    if failed:
        raise RuntimeError('One or more review checks failed')


if __name__ == '__main__':
    main()
