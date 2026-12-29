#!/usr/bin/env python3
"""One current label decision for an exact original-repository candidate."""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

REPO = 'reihlinstinct/parking-reporter-app'


class UnverifiedLabels(RuntimeError):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def release_label(repo, sha, token, *, open_=None, sleep=time.sleep):
    if repo != REPO or not re.fullmatch('[0-9a-f]{40}', sha) or not token:
        raise UnverifiedLabels('release_labels_invalid_input')
    endpoint = f'https://api.github.com/repos/{REPO}/commits/{sha}/pulls?per_page=100'
    req = urllib.request.Request(endpoint, headers={'Accept': 'application/vnd.github+json',
                                                  'Authorization': 'Bearer ' + token})
    open_ = open_ or urllib.request.build_opener(NoRedirect()).open
    # Never cache a release decision across runs. Only retry an idempotent read,
    # once, for short transient errors. Do not sleep through primary exhaustion.
    for attempt in range(2):
        try:
            with open_(req, timeout=12) as response:
                link = response.headers.get('Link', '')
                if 'rel="next"' in link:
                    raise UnverifiedLabels('release_labels_result_incomplete')
                raw = response.read(2_097_153)
                if len(raw) > 2_097_152:
                    raise UnverifiedLabels('release_labels_result_too_large')
            rows = json.loads(raw)
            if not isinstance(rows, list) or len(rows) > 100 or any(not isinstance(row, dict) for row in rows):
                raise UnverifiedLabels('release_labels_response_invalid')
            # Unrelated associated PRs must not authorize the current candidate.
            found = [row for row in rows if row.get('merge_commit_sha') == sha and row.get('merged_at')]
            if not found:
                if rows:
                    raise UnverifiedLabels('release_labels_no_exact_merged_pr')
                return False
            if len(found) != 1:
                raise UnverifiedLabels('release_labels_multiple_matches')
            pr = found[0]
            if pr.get('base', {}).get('ref') != 'main' or pr.get('base', {}).get('repo', {}).get('full_name') != REPO:
                raise UnverifiedLabels('release_labels_base_invalid')
            labels = pr.get('labels')
            if not isinstance(labels, list) or any(not isinstance(label, dict) or not isinstance(label.get('name'), str)
                                                   for label in labels):
                raise UnverifiedLabels('release_labels_response_invalid')
            return any(label['name'] == 'release' for label in labels)
        except urllib.error.HTTPError as error:
            headers = error.headers or {}
            if error.code in (403, 429) and headers.get('X-RateLimit-Remaining') == '0':
                raise UnverifiedLabels('release_labels_primary_quota') from None
            retry = headers.get('Retry-After')
            short = isinstance(retry, str) and retry in ('1', '2', '3', '4')
            if attempt == 0 and ((short and error.code in (403, 429, 500, 502, 503, 504)) or
                                 (retry is None and error.code in (500, 502, 503, 504))):
                sleep(int(retry) if short else 2)
                continue
            raise UnverifiedLabels('release_labels_http_refused') from None
        except (OSError, ValueError, AttributeError, TypeError):
            raise UnverifiedLabels('release_labels_response_unavailable') from None
    raise UnverifiedLabels('release_labels_response_unavailable')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', required=True)
    parser.add_argument('--sha', required=True)
    args = parser.parse_args()
    try:
        return 0 if release_label(args.repo, args.sha, os.environ.get('GH_TOKEN')) else 1
    except UnverifiedLabels as exc:
        print('Could not verify the merged PR labels: ' + str(exc), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
