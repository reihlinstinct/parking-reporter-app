# Release and wiki write grants (#71)

Reviewed against main `a13089d0c394a0943260e0b00c765a501bf9f921`.
This document covers the release preparation and wiki publishing rules in issue #71, not a complete
inventory of every workflow. It changes no permissions, tokens or settings.

## Release

`.github/workflows/release.yml` prepares a version patch and release notes from
an exact main commit. It uses read-only repository permissions, keeps checkout
credentials out of Git config, and receives no publishing credential. The
manifest records the source commit and version. Preparation does not open a
PR, push a branch, tag a commit, create a release, or publish an APK.

Apply a reviewed candidate through a normal signed PR with protected-main
checks and independent review. Reuse an existing PR for the same version rather
than opening another. If a version is already on main but untagged, reconcile
it before preparing another. Tagging or publishing remains a separate authorized
step from the exact verified version commit on main; do not move existing tags.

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
covered by these exceptions. Tests exercise these changes against the actual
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
