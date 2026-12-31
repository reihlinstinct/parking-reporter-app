"""Trusted-base review status writer. Never import, fetch or execute PR source code.

A GitHub Actions status is NOT a distinct trust identity from other workflows.
Do not enable auto-merge on the strength of this check alone. See #518.
"""
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

CONTEXT = 'Independent review gate'
REVIEWERS = {'reihl', 'reihl-poke', 'reihl-folk', 'reihl-tab', 'reihl-pally', 'ayala-instinct',
             'solbergay-dotcom', '0lorenzovonmatterhorn0-ctrl'}
PASS = re.compile(r'^Verdict:\s*PASS\b', re.I)
VERDICT = re.compile(r'\bVerdict\b', re.I)
BLOCK = re.compile(r'\b(?:FAIL|BLOCK|CHANGES\s+REQUESTED)\b', re.I)


# Exempt only explicit test-execution limits, not source-review or reviewer disclaimers.
TEST_EXECUTION_LIMIT = re.compile(
    r"\b(?:I|we) (?:did not|didn't) independently (?:run|rerun|re-run|execute) "
    r"(?:them|(?:(?:the|these) )?(?:tests?|checks?|CI)|(?:the )?test suite)"
    r"(?=\s*(?:[.!?;,:]|$))",
    re.I,
)
# A tool-specific comparison limit is not a statement about review authorship.
# Retain the surrounding text so any separate disclaimer is still detected.
_RENDER_TOOL = r'(?:renderer|(?:Android )?vector renderer|compiler|resource compiler)'
RENDER_EXECUTION_LIMIT = re.compile(
    rf"(\bno {_RENDER_TOOL}(?: or {_RENDER_TOOL})? was run in this (?:lane|pass), so it is )"
    r"not independently( reproduced here\.)",
    re.I,
)
NON_INDEPENDENT = re.compile(r"\bnot independen(?:t|tly|ce)\b|non[- ]independent|Instinct task agent", re.I)
# A review of this rule quotes it. Code is a quotation, not a statement about the review's own
# authorship, so it is removed before the disclaimer scan (#1160). Prose is never removed, and a
# blockquote stays scanned, so a real disclaimer cannot hide behind formatting.
_FENCED = re.compile(r'(?ms)^ {0,3}(`{3,}|~{3,})[^\n]*\n.*?(?:^ {0,3}\1[^\n]*$|\Z)')
_INLINE_CODE = re.compile(r'`[^`\n]{1,200}`')


def _without_code(body):
    return _INLINE_CODE.sub(' ', _FENCED.sub(' ', body or ''))


def disclaims_independence(body):
    scope_checked = TEST_EXECUTION_LIMIT.sub('', _without_code(body))
    scope_checked = RENDER_EXECUTION_LIMIT.sub(r'\1\2', scope_checked)
    return bool(NON_INDEPENDENT.search(scope_checked))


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
            record = None
        # A malformed trusted record cannot name its intended review/head safely.
        # Treat it as revoking all earlier dispositions in this PR, until replaced
        # by a newer valid record. Untrusted comments cannot revoke anything.
        if not isinstance(record, dict) or (record.get('review_id') == review['id'] and record.get('head') == head):
            candidates.append((comment['id'], record))
    if not candidates:
        return False
    record = max(candidates, key=lambda item: item[0])[1]
    if (not isinstance(record, dict) or record.get('evidence_sha256') != fingerprint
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
        if disclaims_independence(r.get('body')):
            continue
        if issue_linked(r, head, comments, attestations, issues, repo):
            passed.append(login)
        elif state == 'CHANGES_REQUESTED' or decision == 'block':
            return False, 'Independent findings lack verified nonmaterial issue mapping'
        elif decision == 'pass':
            passed.append(login)
    return (True, 'Independent exact-head review and disposition verified') if passed else (False, 'No valid independent PASS at this head')


# Review presence and the coordinator's decision are separate facts. Neither
# parses a reviewer's approval words as a merge instruction.
REVIEW_CONTEXT = 'Qualified review completed'
DECISION_CONTEXT = 'Review findings disposition'
DECISION_PREFIX = 'Review decision v2\n'


def eligible(review, author):
    user = review.get('user') or {}
    return (user.get('login') in REVIEWERS and user.get('login') != author
        and user.get('type') != 'Bot'
        and review.get('state') in ('COMMENTED', 'CHANGES_REQUESTED', 'APPROVED')
        and isinstance(review.get('commit_id'), str)
        and re.fullmatch('[0-9a-f]{40}', review['commit_id']) is not None
        and bool((review.get('body') or '').strip())
        and not disclaims_independence(review.get('body')))


def comparison_hash(comparison):
    """Bind the actual complete API file delta, not an asserted SHA relationship."""
    if (comparison.get('status') not in ('ahead', 'identical')
            or comparison.get('total_commits', 251) > 250
            or len(comparison.get('commits', [])) != comparison.get('total_commits')
            or len(comparison.get('files', [])) >= 300):
        return None
    fields = ('filename', 'previous_filename', 'status', 'sha', 'additions', 'deletions', 'changes', 'patch')
    return hashlib.sha256(json.dumps(
        [{k: f.get(k) for k in fields} for f in comparison.get('files', [])],
        sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()


def decisions(attestations):
    result = []
    for comment in sorted(attestations, key=lambda c: c['id']):
        user, body = comment.get('user') or {}, comment.get('body') or ''
        if (user.get('login') not in DISPOSITION_AUTHORS or user.get('type') == 'Bot'
                or not body.startswith(DECISION_PREFIX)):
            continue
        try:
            record = json.loads(body[len(DECISION_PREFIX):])
        except (ValueError, TypeError):
            record = None
        result.append(record)
    return result


def reasoned(value):
    return isinstance(value, str) and len(value.strip()) >= 20


def delta_verified(reviewed, head, record, comparisons):
    if reviewed == head:
        return record.get('delta') is None
    delta = record.get('delta') or {}
    actual = comparison_hash(comparisons.get((reviewed, head), {}))
    return (actual is not None and delta.get('sha256') == actual
        and delta.get('material') is False and reasoned(delta.get('rationale')))


def split_evaluate(head, reviews, author, comments, attestations, issues, repo, comparisons):
    """Human judgment is explicit, complete, tamper-bound and independently reviewable.

    Qualified-review coverage is the coordinator's recorded source assessment,
    not an NLP claim that every nonempty review proves full source reading.
    Material classifications in historical decisions cannot be overwritten away.
    """
    records = decisions(attestations)
    if not records or not isinstance(records[-1], dict):
        return False, False, 'A current complete coordinator decision is required'
    record = records[-1]
    if record.get('head') != head or record.get('complete_inventory') is not True:
        return False, False, 'Current revision decision or complete inventory missing'
    by_id = {r['id']: r for r in reviews}
    primary = by_id.get(record.get('review_id'), {})
    revoked = any(r.get('id', 0) > primary.get('id', 0)
        and (r.get('user') or {}).get('login') == (primary.get('user') or {}).get('login')
        and r.get('state') == 'DISMISSED' for r in reviews)
    if (revoked or not eligible(primary, author)
            or record.get('reviewed_sha') != primary.get('commit_id')
            or record.get('evidence_sha256') != evidence_hash(primary, comments)
            or record.get('coverage_complete') is not True
            or not reasoned(record.get('coverage_rationale'))):
        return False, False, 'Qualified genuine review and source coverage not verified'
    if not delta_verified(primary['commit_id'], head, record, comparisons):
        return False, False, 'Unreviewed material or unbound revision delta'
    # Every eligible native review at the reviewed/current revisions needs an
    # explicit decision. Incidental unrelated revisions remain historical data.
    required = {r['id'] for r in reviews if eligible(r, author)
                and r['commit_id'] in (primary['commit_id'], head)}
    inventories = record.get('reviews')
    if not isinstance(inventories, list) or len(inventories) > 100:
        return True, False, 'Complete review response inventory missing'
    mapped = {}
    for inv in inventories:
        if not isinstance(inv, dict):
            return True, False, 'Malformed review response'
        rid = inv.get('review_id'); review = by_id.get(rid, {})
        if rid in mapped or not eligible(review, author) or inv.get('evidence_sha256') != evidence_hash(review, comments):
            return True, False, 'Review response evidence changed or duplicated'
        entries = inv.get('findings')
        if not isinstance(entries, list) or not entries or len(entries) > 100:
            return True, False, 'Complete body and inline response required'
        expected = {'body'} | {str(c['id']) for c in comments if c.get('pull_request_review_id') == rid}
        sources, identifiers = set(), set()
        for finding in entries:
            if not isinstance(finding, dict):
                return True, False, 'Malformed finding response'
            fid = finding.get('id'); action = finding.get('action'); material = finding.get('material')
            if (not isinstance(fid, str) or not fid or fid in identifiers
                    or finding.get('source') not in expected or type(material) is not bool
                    or not reasoned(finding.get('rationale'))
                    or action not in ('resolved', 'rejected', 'deferred', 'no_finding', 'blocking')):
                return True, False, 'Finding classification or reason missing'
            identifiers.add(fid); sources.add(finding['source'])
            historical_material = any(isinstance(old, dict) and any(
                isinstance(oi, dict) and oi.get('review_id') == rid and any(
                    isinstance(of, dict) and of.get('id') == fid and of.get('material') is True
                    for of in oi.get('findings', []) if isinstance(oi.get('findings'), list))
                for oi in old.get('reviews', []) if isinstance(old.get('reviews'), list)) for old in records)
            if material or historical_material:
                fresh = by_id.get(finding.get('fresh_review_id'), {})
                fix_sha = fresh.get('commit_id')
                if (action != 'resolved' or finding.get('tests_verified') is not True
                        or not eligible(fresh, author) or fresh.get('id', 0) <= review.get('id', 0)
                        or not reasoned(finding.get('test_evidence'))
                        or fix_sha == review.get('commit_id') or fix_sha != primary['commit_id']
                        or comparison_hash(comparisons.get((review['commit_id'], fix_sha), {})) is None
                        or not comparisons.get((review['commit_id'], fix_sha), {}).get('files')):
                    return True, False, 'Material finding requires fix, tests and fresh independent review'
            elif action == 'blocking':
                return True, False, 'Coordinator recorded an unresolved blocking risk'
            elif action == 'deferred':
                issue = issues.get(finding.get('issue')) or {}
                fix = finding.get('proposed_fix')
                if (issue.get('pull_request') is not None or issue.get('state') != 'open'
                        or issue.get('repository_url') != 'https://api.github.com/repos/' + repo
                        or not reasoned(fix) or fix not in (issue.get('body') or '')):
                    return True, False, 'Deferred improvement needs a live issue and proposed fix'
        if sources != expected:
            return True, False, 'A review body or inline finding lacks a response'
        mapped[rid] = inv
    # Material findings on older revisions stay active until a new cycle closes
    # them, even when a newer review/decision would otherwise hide that history.
    historical_ids = {inv.get('review_id') for old in records if isinstance(old, dict)
        for inv in old.get('reviews', []) if isinstance(inv, dict)
        and any(isinstance(f, dict) and f.get('material') is True for f in inv.get('findings', []))}
    historical_keys = {(inv.get('review_id'), f.get('id')) for old in records if isinstance(old, dict)
        for inv in old.get('reviews', []) if isinstance(inv, dict)
        for f in inv.get('findings', []) if isinstance(f, dict) and f.get('material') is True}
    current_keys = {(rid, f.get('id')) for rid, inv in mapped.items() for f in inv['findings']}
    if not historical_keys.issubset(current_keys):
        return True, False, 'Historical material finding identity omitted'
    if not (required | historical_ids).issubset(mapped):
        return True, False, 'Review response or historical material finding omitted'
    return True, True, 'Qualified review and reasoned disposition verified'


def any_review_evaluate(reviews, author):
    """Verify one qualifying native review without making approval or head policy."""
    dismissed = {}
    ambiguous = set()
    for review in reviews:
        login = (review.get('user') or {}).get('login')
        if login not in REVIEWERS or review.get('state') != 'DISMISSED':
            continue
        rid = review.get('id')
        if type(rid) is not int or rid < 1:
            ambiguous.add(login)
        else:
            dismissed[login] = max(dismissed.get(login, 0), rid)
    for review in reviews:
        login = (review.get('user') or {}).get('login')
        rid = review.get('id')
        if (type(rid) is int and rid > dismissed.get(login, 0)
                and login not in ambiguous and eligible(review, author)):
            return True, True, 'A qualifying review exists (any head, any verdict)'
    return False, False, 'No qualifying review exists on this pull request'


class Client:
    """REST + GraphQL transports with bounded rate-limit backoff.

    Sweep reads run on GraphQL, whose per-hour points budget is separate from
    the REST bucket the rest of this repository's CI consumes. A full sweep of
    every open PR costs a handful of GraphQL calls instead of thousands of REST
    calls, which is what kept exhausting the REST rate limit (HTTP 403
    "API rate limit exceeded for installation") before the first read finished.
    """

    GRAPHQL = 'https://api.github.com/graphql'
    RETRY_DELAYS = (5, 15, 45, 60)

    def __init__(self, repo, token):
        owner, name = repo.split('/')
        self.owner, self.name = owner, name
        self.base = 'https://api.github.com/repos/' + repo
        self.token = token

    def _limited(self, code, body):
        return code in (403, 429) and 'rate limit' in body.lower()

    def _open(self, req, label):
        for attempt in range(len(self.RETRY_DELAYS) + 1):
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    return r.read()
            except urllib.error.HTTPError as exc:
                body = exc.read()[:300].decode('utf-8', 'replace')
                # Diagnostics only: log the failing endpoint and GitHub's message, never the token.
                print('GitHub API error %s on %s: %s' % (exc.code, label, body), file=sys.stderr)
                if self._limited(exc.code, body) and attempt < len(self.RETRY_DELAYS):
                    retry_after = exc.headers.get('Retry-After') if exc.headers else None
                    try:
                        delay = min(max(int(retry_after), 1), 60) if retry_after else self.RETRY_DELAYS[attempt]
                    except (TypeError, ValueError):
                        delay = self.RETRY_DELAYS[attempt]
                    print('Rate limited; retry %d/%d after %ds' % (attempt + 1, len(self.RETRY_DELAYS), delay), file=sys.stderr)
                    time.sleep(delay)
                    continue
                raise
        raise RuntimeError('unreachable')

    def api(self, path, data=None):
        req = urllib.request.Request(self.base + path,
            data=None if data is None else json.dumps(data).encode(),
            headers={'Authorization': 'Bearer ' + self.token,
                     'Accept': 'application/vnd.github+json', 'Content-Type': 'application/json'})
        return json.loads(self._open(req, path.split('?')[0]))

    def graphql(self, query, variables):
        payload = json.dumps({'query': query, 'variables': variables}).encode()
        for attempt in range(len(self.RETRY_DELAYS) + 1):
            req = urllib.request.Request(self.GRAPHQL, data=payload,
                headers={'Authorization': 'Bearer ' + self.token,
                         'Accept': 'application/vnd.github+json', 'Content-Type': 'application/json'})
            result = json.loads(self._open(req, '/graphql'))
            errors = result.get('errors') or []
            if any(isinstance(e, dict) and e.get('type') == 'RATE_LIMITED' for e in errors):
                if attempt < len(self.RETRY_DELAYS):
                    delay = self.RETRY_DELAYS[attempt]
                    print('GraphQL rate limited; retry %d/%d after %ds' % (attempt + 1, len(self.RETRY_DELAYS), delay), file=sys.stderr)
                    time.sleep(delay)
                    continue
            if errors:
                raise RuntimeError('GraphQL errors: %s' % json.dumps(errors)[:300])
            return result['data']
        raise RuntimeError('unreachable')

    def status(self, head, state, description, context=CONTEXT):
        result = self.api('/statuses/' + head, {'state': state, 'context': context,
            'description': description, 'target_url': os.environ.get('RUN_URL', '')})
        # GitHub's commit-status response identifies the SHA in url, not a sha field.
        if (result.get('url') != self.base + '/statuses/' + head
                or result.get('context') != context or result.get('state') != state):
            raise RuntimeError('Status response did not identify the exact requested head')

SWEEP_QUERY = '''
query($owner: String!, $name: String!, $after: String) {
  repository(owner: $owner, name: $name) {
    pullRequests(first: 25, states: OPEN, baseRefName: "main", after: $after) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number
        headRefOid
        author { login __typename }
        headRef { target { ... on Commit { status { contexts { context state description createdAt } } } } }
        reviews(last: 100) {
          pageInfo { hasPreviousPage }
          nodes {
            databaseId
            body
            state
            author { login __typename }
            commit { oid }
            comments(first: 100) {
              pageInfo { hasNextPage }
              nodes { databaseId body path line originalLine commit { oid } }
            }
          }
        }
        comments(last: 100) {
          pageInfo { hasPreviousPage }
          nodes { databaseId body author { login __typename } }
        }
      }
    }
  }
}'''


def user_of(node):
    author = node.get('author') or {}
    return {'login': author.get('login'),
            'type': 'Bot' if author.get('__typename') == 'Bot' else 'User'}


def shape_node(node):
    """Reproduce the exact REST-shaped evidence the evaluators were verified against."""
    reviews, comments = [], []
    for r in (node.get('reviews') or {}).get('nodes') or []:
        rid = r.get('databaseId')
        reviews.append({'id': rid, 'body': r.get('body'), 'state': r.get('state'),
                        'user': user_of(r),
                        'commit_id': (r.get('commit') or {}).get('oid')})
        for c in ((r.get('comments') or {}).get('nodes') or []):
            comments.append({'id': c.get('databaseId'), 'body': c.get('body'),
                             'path': c.get('path'), 'line': c.get('line'),
                             'original_line': c.get('originalLine'),
                             'commit_id': (c.get('commit') or {}).get('oid'),
                             'pull_request_review_id': rid})
    attestations = [{'id': c.get('databaseId'), 'body': c.get('body'), 'user': user_of(c)}
                    for c in (node.get('comments') or {}).get('nodes') or []]
    published = {}
    target = ((node.get('headRef') or {}).get('target') or {})
    for ctx in ((target.get('status') or {}).get('contexts') or []):
        name, at = ctx.get('context'), ctx.get('createdAt') or ''
        if name in published and published[name][2] >= at:
            continue
        published[name] = (str(ctx.get('state') or '').lower(), ctx.get('description') or '', at)
    return {'number': node.get('number'), 'head': node.get('headRefOid'),
            'author': (node.get('author') or {}).get('login'),
            'reviews': reviews, 'comments': comments, 'attestations': attestations,
            'published': published}


def sweep(client):
    """One batched snapshot of every open PR; fail closed on unbounded evidence."""
    shaped = {}
    after = None
    while True:
        data = client.graphql(SWEEP_QUERY, {'owner': client.owner, 'name': client.name, 'after': after})
        connection = data['repository']['pullRequests']
        for node in connection['nodes']:
            number = node.get('number')
            # Backward pagination (last:) omits OLDER nodes and reports it in
            # hasPreviousPage; forward pagination (first:) reports in hasNextPage.
            if (node.get('reviews', {}).get('pageInfo', {}).get('hasPreviousPage')
                    or node.get('comments', {}).get('pageInfo', {}).get('hasPreviousPage')
                    or any((r.get('comments') or {}).get('pageInfo', {}).get('hasNextPage')
                           for r in (node.get('reviews') or {}).get('nodes') or [])):
                raise RuntimeError('PR %s exceeds the bounded GraphQL read budget; refusing success' % number)
            shaped[number] = shape_node(node)
        if not connection['pageInfo']['hasNextPage']:
            return shaped
        after = connection['pageInfo']['endCursor']


def complete_evidence(client, evidence):
    """Decision records are rare; their issue/compare reads stay REST and lazy."""
    path = '/pulls/' + str(evidence['number'])
    records = [r for r in decisions(evidence['attestations']) if isinstance(r, dict)]
    numbers, pairs = set(), set()
    if records:
        latest = records[-1]
        reviewed = latest.get('reviewed_sha')
        if (isinstance(reviewed, str) and re.fullmatch('[0-9a-f]{40}', reviewed)
                and reviewed != evidence['head']):
            pairs.add((reviewed, evidence['head']))
        by_id = {r['id']: r for r in evidence['reviews']}
        for record in records:
            inventories = record.get('reviews', [])
            if not isinstance(inventories, list):
                continue
            for inv in inventories:
                if not isinstance(inv, dict) or not isinstance(inv.get('findings'), list):
                    continue
                for f in inv['findings']:
                    if not isinstance(f, dict):
                        continue
                    if type(f.get('issue')) is int and f['issue'] > 0:
                        numbers.add(f['issue'])
                    old = by_id.get(inv.get('review_id'), {}).get('commit_id')
                    new = by_id.get(f.get('fresh_review_id'), {}).get('commit_id')
                    if (all(isinstance(s, str) and re.fullmatch('[0-9a-f]{40}', s) for s in (old, new))
                            and old != new):
                        pairs.add((old, new))
    if len(numbers) > 100 or len(pairs) > 100:
        raise RuntimeError('Decision evidence exceeds bounded read budget')
    evidence['issues'] = {n: client.api('/issues/' + str(n)) for n in sorted(numbers)}
    evidence['comparisons'] = {(a, b): client.api('/compare/' + a + '...' + b) for a, b in sorted(pairs)}


def canon(value):
    if isinstance(value, dict):
        return {(k if isinstance(k, str) else json.dumps(k)): canon(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [canon(v) for v in value]
    return value


def evidence_key(evidence):
    comparable = {k: evidence[k] for k in ('head', 'issues', 'comparisons')}
    for k, idkey in (('reviews', 'id'), ('comments', 'id'), ('attestations', 'id')):
        comparable[k] = sorted(evidence[k], key=lambda r: r.get(idkey) or 0)
    return json.dumps(canon(comparable), sort_keys=True, separators=(',', ':'), ensure_ascii=False, default=str)


def update(client, first, second):
    number, head = first['number'], first['head']
    contexts = (REVIEW_CONTEXT, DECISION_CONTEXT, CONTEXT)
    published = {k: v[:2] for k, v in first['published'].items()}

    def publish(states, reason):
        for context, state in zip(contexts, states):
            if published.get(context) == (state, reason):
                continue  # Statuses are append-only; rewriting an identical state is pure churn.
            client.status(head, state, reason, context=context)
            published[context] = (state, reason)

    try:
        complete_evidence(client, first)
        # Cheap head check before the second snapshot's lazy reads, as before.
        if second['head'] != head:
            publish(('failure',) * 3, 'Revision changed; awaiting a fresh run')
            return
        complete_evidence(client, second)
        if evidence_key(first) != evidence_key(second):
            publish(('failure',) * 3, 'Review or decision evidence changed; awaiting a fresh run')
            return
        present, disposed, reason = any_review_evaluate(first['reviews'], first['author'])
        states = ('success' if present else 'failure',
                  'success' if disposed else 'failure',
                  'success' if present and disposed else 'failure')
        if all(published.get(c) == (s, reason) for c, s in zip(contexts, states)):
            return  # Published state already reflects this exact verdict; nothing to write.
        # Close the merge race on previously-green heads before re-evaluating.
        stale_green = [c for c, s in zip(contexts, states)
                       if published.get(c, ('',))[0] == 'success' and s != 'success']
        for context in stale_green:
            client.status(head, 'pending', 'Checking review coverage and coordinator decision', context=context)
            published[context] = ('pending', 'Checking review coverage and coordinator decision')
        publish(states, reason)
    except Exception:
        publish(('failure',) * 3, 'Review verification failed; no merge authorization')
        raise


def main():
    client = Client(os.environ['GITHUB_REPOSITORY'], os.environ['GH_TOKEN'])
    # Ignore event payloads; sweep current PRs after coalesced events.
    # Two independent batched snapshots preserve the double-read race check.
    first = sweep(client)
    second = sweep(client)
    failed = False
    for number in sorted(first):
        if number not in second:
            continue  # Closed mid-sweep; no verdict to publish and the next run skips it.
        try:
            update(client, first[number], second[number])
        except Exception:
            failed = True  # continue so one bad PR never leaves later PRs unchecked
    for number in sorted(set(second) - set(first)):
        failed = True  # A PR opened mid-sweep gets its verdict on the next run.
    if failed:
        raise RuntimeError('One or more review checks failed')


if __name__ == '__main__':
    main()
