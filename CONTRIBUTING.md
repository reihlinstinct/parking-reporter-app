# Contributing

## Workflow

1. Open or select an issue with scope, acceptance criteria and risks. Security-sensitive reports follow SECURITY.md.
2. Create a focused branch, such as `feat/m1-capture-shell` or `fix/approval-invalidation`.
3. Make small, meaningful commits: `docs:`, `test:`, `fix:`, `feat:` or `chore:` with a clear imperative description. Do not mix unrelated changes.
4. Open a pull request linked to the issue. Explain behavior, tests, privacy effects and any design changes.
5. Review the diff, run the applicable checks and squash-merge only after authorized review and passing CI. Delete the merged branch. Do not bypass checks or push directly to main.

## Standards

- Kotlin typed interfaces and explicit state transitions; English code/docs and Hebrew report text.
- Unit tests plus functional/emulator-based e2e tests for user flows. Mock network transport; CI never calls the municipal API or creates reports, apart from the one manual read-only check under Current checks.
- Regression tests for approval invalidation, duplicate photos/IDs, crash checkpoints, uncertain outcomes and no-retry behavior.
- Synthetic photos, plates and reporter profiles only. No private evidence, personal details, secrets, generated build output or junk files.
- Design diagrams: any issue or proposal that needs design (API, containers, architecture, data flow, security boundaries, test pipelines) includes a Mermaid diagram in the issue body or docs. Mermaid renders natively on GitHub and stays version-controlled; do not add binary diagram files. Diagrams use synthetic data only: no real plates, locations or living-person data.
- Update README, design and release notes when behavior changes. Record material architectural choices in a short design note.
- Pin toolchain and dependencies, verify Gradle distribution checksums and review dependency licenses before release.

## Versioning

- Semantic Versioning, derived from conventional commit subjects: `fix` bumps PATCH, `feat` bumps MINOR, a breaking change (`BREAKING CHANGE` or `!:`) bumps MAJOR.
- The release workflow prepares a version patch and notes on qualifying main events. Reuse or open one signed, reviewed release PR with the normal protected-main gates. Tagging and publication are a separate authorized step after the exact release commit lands; see [release preparation](docs/WRITE_GRANTS.md#release).
- Every bug fix ships with a regression test.
- The version is visible in the app (Settings screen).
- No distribution outside this repository (APK, stores, municipality) without explicit owner approval.

## Current checks

With Python 3 installed, run `python3 scripts/check_repository.py` from the repository root. This checks the scaffolding; it is not an Android test suite or a full secret scanner.

The Python tooling smoke tests install from the hash-locked `requirements-lock.txt` with `pip install --require-hashes -r requirements-lock.txt`; see docs/DEPENDENCY-LOCKS.md for the full commands and how to regenerate the lock.

Run the Gradle commands in README.md for Android build, lint, unit tests and emulator tests. Never use a skipped or placeholder job as evidence of correctness.

CI never calls the municipal API on its own: no workflow that runs on push, pull request or schedule holds municipal credentials or contacts the municipality. The one exception is `.github/workflows/city-readonly-checks.yml` ("City read-only checks"). It has only a `workflow_dispatch` trigger, and its job runs only in this repository, on `main`, when the repository owner dispatches it. It runs in the `city-readonly-checks` environment, which waits for a required reviewer's approval, and the municipal credentials reach only its last step, as Actions secrets at run time. That step runs `scripts/city_readonly_check.py`, which is read-only: it logs in, reads the subject-category catalog (`GetSubjectCategories`) and compares its fingerprint with the documented one. It never submits, amends or lists cases, and it never prints the credentials, the session token or the raw catalog.

## Merge gate and auto-merge

Merge only with green CI and a genuine independent PASS at the exact head, after requesting `@claude` at each new head. The trusted-base review status writer never checks out PR code and re-reads live heads and review states. Dismissed, stale, self-authored and untrusted reviews do not count.

**Auto-merge stays disabled.** The shared GitHub Actions status identity can be impersonated by another same-repo workflow with write permission. This status is a review aid, not proof against that threat. A separately authenticated check source or an enforced trusted workflow is needed before automatic merging can replace manual validation. Do not change required checks or enable auto-merge without the owner's separate approval after proof.

## Issues: labels, milestones and order

The same scheme is used in every public repo. Do not add parallel label schemes.

**Labels** (every open issue has one type, one area and one priority)
- `type: feature | fix | task | docs | security` - the kind of work.
- `area: ...` - the part of the project (for example api, ci, containers, data, docs, quality, security). The list is per repo.
- `priority: high | medium | low` - high is done first.
- `status: blocked | held | in-progress | needs-review` - only when it applies. `status: in-progress` means someone claimed it.
- `needs-triage` - not sorted yet. Remove it when the three labels above are set.
- `good first issue` - small and clear, a good place to start.

**Milestones**
- `Now` - in progress or due this week. `Next` - planned after Now. `Later` - backlog.
- Every open issue is in exactly one. High priority goes to Now, medium to Next, low to Later, unless the maintainer decides otherwise. Repos may keep their own dated or goal milestones as well.

**How to pick an issue**
1. Open the repo's issues filtered by milestone `Now`, then `Next`.
2. Within a milestone, take `priority: high` first, then medium, then low. Prefer `good first issue` if you are new.
3. Skip anything with `status: blocked`, `status: held` or `status: in-progress`.
4. Comment "taking this" on the issue, then work from a fork and open a PR that references it.
## File placement (enforced)

Decide where a file lives BEFORE creating it. The contract in `.repo-layout.yml` lists the allowed top-level directories, the file types permitted in each, and the required community-standards files; `python3 tools/check_repo_layout.py` enforces it in CI. A new kind of file means updating the contract in the same PR.

## Review lessons (check before requesting review)

Lessons from past independent reviews. Run through this list before asking for a review; it catches the classes of bug that reviews keep finding.

**Test gates must actually gate**
- Never append `|| true` to a test, summary or coverage check. If a step must collect evidence before failing, record the exit code to a file and `test` it after collection.
- Know what your runner reports: `adb shell am instrument` exits 0 even when tests fail, so a summary/results parser is the real gate, not the command exit code.
- Never pipe a test run through `tee` without `set -o pipefail` (default `bash -e` has none), and pass `--check` to the summary step: otherwise a failing or zero-test run still leaves the job green.
- A test job that runs zero tests must fail, not pass.
- After changing gate logic, replay the failure cases (one failing test, zero tests, nonzero exit), not only the green case.

**CI and workflow hygiene**
- Never put `[skip ci]` in a commit whose merge is supposed to trigger a downstream workflow; the marker survives squash merges onto main.
- A `GITHUB_TOKEN`-created PR runs no `pull_request` checks, and a `GITHUB_TOKEN` push does not trigger workflows at all; say so in the workflow and make human review the explicit gate.
- No force-push to branches that may carry human edits; build on top of the remote branch and push fast-forward only.
- Scope credentials: `persist-credentials: false` on checkouts that do not push; hold tokens only in the step that needs them.
- Redirect backgrounded processes (`> /dev/null 2>&1 &`) or they hold the step open.

**Scripts and data**
- Normalize types at trust boundaries (for example `str()` an ID from JSON before comparing with a CSV string), or idempotence breaks on the second run.
- Compare canonical forms, not raw text, when deciding "did this change" - formatting drift must not open reformat-only PRs.
- Write files atomically (temp file + rename), never in place; the temp file must live on the same filesystem as the target or the rename is not atomic.
- When backfilling rows, extend the schema before writing, and test against a minimal input schema.
- Skips must be counted and printed; a silently skipped eligible record is a lost record.

**Housekeeping**
- Keep the PR body in sync with the code after every fix (numbers, caps, flow descriptions); a stale body is a review finding.

## Coverage floor

The unit-test job fails when JaCoCo line coverage drops below the floor set in `.github/workflows/android.yml` (`--min-line-coverage`, currently 50). It is a ratchet: it only moves up, in steps, by a pull request that also shows the measured value. The number counts unit tests only and leaves out generated code (R, BuildConfig, Room `*_Impl`, Compose `ComposableSingletons`, the KSP appfunctions registry); hand-written code is never excluded. The owner chose this approach on 2026-11-16 (issue #44).

### Runtime credentials and failure output

Never put a credential in a subprocess argument, a Git remote URL, an exception
message, or a generated report. A failed subprocess can print its complete
argument list. Use a private credential file plus an askpass/credential helper,
or an API Authorization header. Disable shell tracing and Git HTTP tracing
where credentials are in use. Do not include credential files in artifacts.

For bounded authenticated Git reads, `scripts/safe_git_read.py` supplies a
private askpass helper, permits only fixed-owner HTTPS remotes and read commands,
and discards child output on failure. It is not a general publishing interface.
Existing ad hoc publishing tools must adopt equivalent protections; adding this
helper does not prove those tools have migrated.

For a branch push from a local publishing checkout, use
`python3 scripts/safe_git_push.py --repo <checkout> --origin <clean-https-origin>
--branch-ref refs/heads/<branch> --credential-file <private-file>`. Create and
sign the commit first. This helper publishes exactly that `HEAD`, uses no force
or upstream options, and leaves the regular GitHub review and CI gates in place.
It refuses credential-bearing config, rewrites, and an unexpected fetch or push
origin. The refusal is value-based and not limited to remote URLs: a URL with
userinfo (http, https, ssh or git) or a supported token family is refused under
any key, which is also how a credential-bearing submodule URL is caught. On top
of that, whole key classes are refused by name: `credential.*`, `core.sshCommand`,
`lfs.*`, `include.*`, `includeif.*`, `url.*`, `http.*.extraheader`,
`http.*.proxy`, `remote.*.pushurl` and `remote.*.proxy`. No refusal message
repeats the rejected value.

The by-name refusals are deliberately wider than credentials: `credential.useHttpPath`,
`lfs.locksverify` and a credential-free `remote.*.pushurl` also stop a local
publish. That is the cost of failing closed, and it is the intended direction:
a publishing checkout with those settings needs a separate, reviewed route
rather than a quiet exception.

Hosted workflows follow the same rule: a run block must not build a
credential-bearing URL, because the URL becomes `remote.origin.url` of the
clone it pushes from. `wiki-sync.yml` authenticates through a `credential.helper`
that reads the token from the environment, so the token never appears in a URL,
an argument or a config file. An isolated Git context prevents local configuration from redirecting
the push. It discards subprocess output on success and failure. Verify the
remote branch by a separate authenticated read; don't retry failures based only
on the local exit status. Do not use this helper for repositories with required
client-side hooks: the isolated publishing context does not use checkout hooks.

Run `python3 scripts/test_runtime_secret_boundaries.py`,
`python3 scripts/test_safe_git_push.py` and
`python3 -m unittest discover -s tests -p test_git_push_call_sites.py` before
changing a credential-bearing boundary. The last one is the inventory guard: it
fails if a push line carries credential material, if any workflow or non-test
script builds a credential-bearing URL, if a workflow pushes anything other than
a bare remote name, or if a script pushes without going through the guarded
helper. Its scope is every workflow and composite action under `.github/`, every
Python file and shell script under `scripts/` and `.github/` (recursively,
including `scripts/ci/`, `scripts/security/` and `scripts/metrics/`), and every
shell script in the repository root. Test fixtures under `tests/` and
`scripts/**/test_*.py` are exempt; a workflow or action manifest never is. A file
that has to spell a token prefix out marks itself with a `# push-guard: detector`
line rather than relying on its name. The tests assemble synthetic sentinels, inject
failures, and check the complete rendered exception output. Never use a real
credential in a regression test. Code/history scanning and error-path tests
cover different failure modes; neither proves that a credential never leaked.
