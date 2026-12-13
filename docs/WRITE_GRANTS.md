# Release and wiki write grants (#71)

Reviewed against main `a13089d0c394a0943260e0b00c765a501bf9f921`.
This document covers the two publishing grants in issue #71, not a complete
inventory of every workflow. It changes no permissions, tokens or settings.

## Release

`.github/workflows/release.yml` has `contents: read`, with `pull-requests: read`
only for the merged PR label lookup. Preparation uses the trusted main checkout
without stored credentials and uploads only the candidate patch, notes and
manifest. It has no publishing token and cannot write a branch, tag or release.
The version bump lands through the usual reviewed PR; publication is a separate
operator action once that exact merge is verified. No repo settings change.

## Wiki

`.github/workflows/wiki-sync.yml` defaults to `contents: read`.
Only `sync` grants `contents: write`. It runs on main pushes affecting the wiki
source or workflow, or on manual dispatch. It has no pull-request trigger.

Checkout sets `persist-credentials: false`. The publishing step receives only
the existing `GITHUB_TOKEN`, clones this repository's own `.wiki.git` into a
temporary directory and pushes there. No PAT is used. A fallback PAT remains
outside this scope and requires separate approval.

Only top-level Markdown files from docs/wiki are copied. `rsync --delete`
removes matching wiki pages absent from the source; excluded files remain.
The wiki URL is constructed from GitHub's repository identifier, not a PR field.
The summary job explicitly grants `contents: read` and does not persist checkout
credentials. The wiki sync job still uses ubuntu-latest and has no explicit
job timeout; this document does not change those settings.

## Baseline and regression tests

`.github/scorecard-baseline.json` records these exact findings:

| Path | Rule | Job | Evidence | Tracking |
|---|---|---|---|---|
| wiki-sync.yml | job-write | sync | contents: write | #71, same repository wiki publication |
| codeql.yml | job-write | analyze | security-events: write | #395, CodeQL result upload; schedule and manual dispatch only; Default setup is turned off first, then one dispatch, and it is turned back on if that run fails |

Each reason names this document. The existing guard compares exact path, rule,
job and evidence: a new write, a top-level write, or a summary write is not
covered by either exception. Tests exercise these changes against the actual
repository baseline, check the #71 reasons, and require summary read-only
permissions and non-persisting checkouts. They do not print secret values.

The other four accepted write findings are enumerated in the same baseline:
manual signing contents, Scorecard security-events and id-token, and Gemini
pull-requests. This document does not justify or change those exceptions.

The tests do not enforce absence of secret echo, shell tracing or unexpected
secret env exposure. This remains a security-review limit, not a clean bill.

Scorecard may still report Token-Permissions findings #9 and #14 because it
penalizes job-level writes too. Documenting these retained grants does not
remove those findings, dismiss alerts or prove the repository has no other
security gaps. No live release or wiki dispatch is part of this verification.

## Separate README metrics publisher

The new data-only dashboard publisher has its own narrow permission record and
regression checks in [README metrics writes](README_METRICS_WRITES.md). Its token
permission is repository-wide; the data-branch destination is a reviewed-code
restriction, not a branch-scoped token. The release/wiki findings above are
unchanged and do not authorize that new publisher.
