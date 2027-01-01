# One fresh branch per approved car submission

This is an execution lane, not approval to file a case. Get the user's approval
for the incident, exact words, location and photo before preparing a dispatch.
Existing accepted cases must never be recreated or recovered by this lane.

## Branch and environment

Create `submission/<first 24 hex characters of original photo SHA256>` at the
approved fully green source commit. Blank `source_sha` requires exact current
main. An explicit full 40-hex source may select reviewed unmerged code, including
its workflow and its own guard, with municipal credentials. This IS a broader
trust decision than executing main. Its own guard cannot prove that decision.
The operator must independently inspect the exact-head allowlisted formal PASS,
source diff and technical CI before selecting it. Never infer approval from a
field in a package, green tests alone, or the source's own claims.

For an explicit source under the default `current` policy, defense in depth
requires the selected source to contain current main (zero commits behind,
matching merge base). Both explicit-source policies, `current` and
`pinned-known-good`, require the exact source's `Independent review gate` status
to be success. Only blank-source current-main bypasses this additional status
check. That status alone is not a separate security identity from other workflows, as the trusted-base gate
itself documents. No auto-selection or auto-merge is added. If main moves beyond
the selected source, refresh it and obtain fresh CI/review. This avoids executing
an older source tree while claiming tests of its merge with newer main.

The photo-bound mirror must exactly match the approved source. Make no code or
data commits on it and do not open a PR from it or merge it back. The encrypted
input stays in the fixed private repository. Only opaque ref/path/digest pins
are public workflow inputs, never a plate, address, wording, photo or secret.

The separate `submission-no-review` environment allows only the `submission/*`
branch pattern and has no reviewer or wait timer. The protected main environment
is unchanged. Provision the five reporter fields and the private-repository
contents token in this new environment through secure setup. Repository-level
VPN, municipal-login and encryption-key secrets already exist. Never widen a
private-token grant to use a broad account token as a shortcut.

## Keeping the route open

The source rule above has a consequence worth stating plainly: a branch kept
aside as a filing source is usable only while it contains current main. A
`submission/stable-main-*` branch cut on an earlier day was 60 commits behind as
of 2026-12-31 after a day of merges, and is refused by the zero-behind rule, by
design. There is no kept-aside branch that silently outranks main.

What actually keeps the route open is therefore the state of the commit the
lane has to file from. After the lane-row fixes, one thing on that commit can
still close a route without any review failing, and one used to:

- A skipped check that is not a technical requirement of this lane. On a push
  to main the `README dashboard` workflow (readme-dashboard.yml) legitimately
  skips its `publish` and `test` jobs, and the packaging lane refuses every
  skipped row except `Scorecard analysis` and `scan-weekly`, plus `Run summary`
  only inside a suite that also skipped `Scorecard analysis`. So a packaging
  dispatch against a head that carries `publish = skipped` refuses with
  `required source check was skipped: publish` before it reads the package.
- A failed `package` row, historically. Packaging is dispatched on `main`, so
  its own check row lands on the head it was dispatched from. The packaging lane
  ignores that row (`SELF_CHECK_NAMES` in scripts/package_approved_report.py), so
  a failed packaging attempt never blocks a later packaging dispatch; the filing
  lanes used to count it and refuse the whole head. They no longer do:
  `submission-branch` ignores it through `LANE_CHECK_NAMES` in
  scripts/submission_branch.py, and the batch, issue-batch and photo-append
  routes ignore it in the shared worker guard
  (`approved_batch_worker._source_guard_once`, which
  `approved_photo_append.source_guard` wraps). The packaging lane also refuses
  `source_sha` equal to its own dispatch head outright now, so that mis-pin
  cannot leave the row in the first place.

Operating rule that still holds: dispatch packaging from a source that carries
no skipped `publish` row. That source is a green **branch head**, never a merge
commit on main: the README dashboard workflow runs on every push to main and
skips its `publish` job there, so the skipped row lands on the merge commit
itself and `verify_source` refuses it with
`required source check was skipped: publish`. A branch head also has to be at or
after the newest change to the packaging code - a green head that predates a
pin or an input the run needs builds with the older tree and fails later, which
looks like a lane defect and is not one.
Filing is safe from any head whose technical checks are green, whatever
packaging rows it carries.

## Execution

Dispatch `submission-branch.yml` from that fresh branch exactly once. Confirm
`FILE_ONE_APPROVED_CASE`, the exclusive writer fence, all approved package
pins, and a timezone-bearing expiry no more than six hours away. This first
lane admits numbered-address vehicle reports for 1144, 1145 and 1068, always
preserving the selected topic and plate. The catalog must contain that topic.
The separate `FILE_ONE_APPROVED_CABLE_HAZARD` confirmation admits only the exact
cable event and captured path documented in `CABLE_HAZARD_ROUTE.md`; it maps to
`CABLE_HAZARD_ONCE` in the JVM. This checks live catalog availability, not routing:
Create sends code 5164 only and the city chooses its bucket. Other categories
refuse; this does not activate the parked general batch writer.

Before execution secrets are used, check the exact repository and account IDs,
manual-dispatch event, first attempt, branch/photo binding, source SHA equality
with the selected approved commit, and completed green technical checks on that exact commit. A blank source must equal live main.
The blank-source main path keeps its existing review semantics. An explicit
unmerged source also needs the independent status described above. The
same source and expiry checks run again before each municipal write.

The dispatch does not run the Android, display or unit-test matrix again. It
compiles the strict verified production JVM bridge and pinned tooling, brings
up the VPN, validates the exact private input, verifies routes, and makes one
claimed create/attach attempt. It uses the fixed photo contract from #663:
zero CRM plus a usable web ID is accepted and the exact pair is used for the
attachment. The original-hash claim and accepted receipt are durable before
attachment. A refusal or uncertain result stops, with no automatic retry,
resume, fallback, claim reset or second case.

## General approved report (`FILE_ONE_APPROVED_REPORT`)

One approved report with a known numeric category and one or more photos.
The category number is data: there is no per-category allowlist and no live
catalogue fetch before the write. Wording, location text (a blank house number
is allowed with an exact approved location description and ITM coordinates),
street and every photo are bound by the exact package digest. The first photo
digest is the public `submission/<prefix>` input as before. There is no fixed
photo-count cap; the existing per-file, decoded-image and archive bounds stay.
Every original-hash claim is reserved before any contact or case write, each
attachment burns its intent before AddFile, and a refusal or uncertain result
stops with no retry, replay or second case. The older modes are unchanged.
Untouched originals may be JPEG (`originals/photo-N.jpg`) or PNG (`originals/photo-N.png`): the extension must match the file signature, the bytes are hashed and archived as they are (never decoded or converted, so the claim identity is the user's own file), and the 25 MiB original bound applies. The outgoing photos stay strict sanitized JPEGs. Other original formats are refused.
Progress and the receipt are written to one primary claim (the leading original); the other originals get a create-only pointer reservation and one final write, so persistence grows linearly with photo count. If a later reservation refuses (a photo already held), earlier reservations from that run stay and block their photos. Recognise them by a `reserved` pointer record naming a primary original with no case; reconcile by hand against the primary and the city, never by rerunning. A `secondaryFinalizationFailed` result means the case is complete and the primary is authoritative.
Several approved cases are still dispatched one at a time, each with its own
case identity and receipt.

## Packaging one approved report (`package-approved-report.yml`)

The packaging lane builds, validates, encrypts and pins one approved report and stops. It makes no
municipal request. Its `source_sha` is the exact green commit whose code builds the package.

Two rules for the operator:

- `source_sha` must be a commit other than the head of the ref you dispatch from. Dispatching a
  workflow creates its own check run on that ref's head, so the lane refuses outright when
  `source_sha` equals the dispatched head (`packaging source is the dispatch head`), before it reads
  any check row, checks out the private package or reads anything. `dispatch_sha` must be absent or
  an exact commit; an empty or malformed value is refused rather than skipped. For a source that is
  not the dispatch head, the lane still excludes only its exact own `package` check, including a
  completed failure left by an earlier attempt on that commit, because that row is evidence about a
  package attempt and not about the source. Every other run on the commit must still be completed and
  green, and the lane reads every page of the inventory or refuses as incomplete.
- A failed `package` check row left on main's head cannot be deleted, so it used to refuse every
  filing lane that read the whole inventory on that head. Since #1230 and #1231 none of them counts
  it: `submission-branch` ignores it through `LANE_CHECK_NAMES`, and every route in the shared
  worker guard (`approved_batch_worker._source_guard_once`: the approved-case batch, the issue
  batches, the fenced direct case and the release route, plus the photo-append lane that wraps it)
  ignores it beside its own `batch-source` and `submit-batch` rows. The separate
  `live-batch-hybrid.yml` prepare workflow is disabled and runs no check-run guard of its own. What
  still closes a route is a genuinely failed technical row, a missing required check, or a pending
  one, so the operating rule is unchanged in spirit: pin a prior fully green commit rather than
  main's tip, and do not leave a red technical row behind.

## General approved-report batch (`FILE_APPROVED_REPORT_BATCH_ONCE`)

The existing main-only batch workflow also accepts `FILE_APPROVED_REPORT_BATCH_ONCE` for 1..20
general approved reports in one run: each case has any known numeric category (data, no allowlist or
catalogue fetch), one or more photos, a blank house number with an approved location description
if needed, and raw JPEG or PNG originals as in the single route. The old `FILE_APPROVED_BATCH_ONCE`
(sidewalk 1145 with a plate and one photo) is unchanged.

Every case stays its own municipal case with its own wording, photos, claims and receipt; nothing is
merged. The package is `manifest.json` plus `cases/NNN/` directories, each exactly one single-route
package (`trial.json`, originals, photos) pinned by digest. Report identities must be short safe
names and unique, and no photo hash may repeat across cases. The same read-only history check as the
legacy batch runs over every original and outgoing photo before anything is reserved. Then all
cases are preflighted with one login, EVERY original of EVERY case is reserved (primary claim plus
pointer claims per case), and only then are cases filed one after another. Any refusal or uncertainty
stops the whole batch with no retry, resume, skip or replacement case: later cases are never
contacted, completed receipts are written to the encrypted result, and the uncertain case stays held
in its primary claim for manual reconciliation (see the orphan reservation note above). Because the
workflow is main-only, merging to main while a batch runs invalidates its source guard.

Build the package with `python3 scripts/build_report_batch_package.py SPEC.json OUT.zip` (offline, no
credentials). The spec lists, per case, the approved report fields, the untouched original files
(JPEG or PNG, hashed as they are) and the approved sanitized outgoing JPEGs in the same order. The
builder converts only a whole, standard hyphenated regular-plate display matching the case's
structured digits to digits-only before the report text is bound by the package digest. It does not
change special plates or fix mismatches. Compile the pinned production bridge (`sh scripts/gradle_bridge_compile.sh`)
before packaging. The builder requires its local JVM preflight; do not build, upload or dispatch through another
path if preflight is unavailable or refuses. Check the final canonical report text before approving the digest.
The builder writes the `cases/NNN/` layout, then reads the result back through the worker's own validator,
deleting the output if it would be refused, and prints the package SHA-256. Encrypt and pin the outer
file with the existing batch steps. Synthetic tests also run the real history check over a Git
snapshot with a general package: every original and outgoing photo of every case, the case wording and
photo-hash aliases are held.

## End of a submission

The assistant that dispatches owns monitoring and branch deletion. Read the
private receipt and reconcile case/photo status with the actual responses.
Report the result promptly. After the run is terminal and its state has been
reconciled, delete only its `submission/<photo-prefix>` branch after verifying
it still points to that run's source SHA. Keep the encrypted evidence, durable
claim and run history. On uncertainty, reconcile first, never rerun; deletion
must not erase the evidence needed to decide what happened. A failed cleanup
is still outstanding work for the submitting assistant, not for the user.

Workflow credentials remain read-only for the public app repository. Branch
creation and deletion use the assistant's existing authorized repository
operation, so this lane does not add a repository-write permission to CI.

## Security boundary and proof limits

Only the verified owner account may dispatch. There are no PR, fork or
pull_request_target triggers in this workflow. Fork authors and accounts
without write access cannot create these branches in the owner's repository
or receive its secrets. The source must satisfy the selected policy:
blank-source exact current main,
explicit current-source ancestry, or the documented immutable known-good pin.
Both explicit-source policies still require the exact-head review gate.
The private claim token is confined to
the fixed private repository and is not passed to the municipal child process.

A collaborator who already has repository write access is a trusted GitHub
principal, not an outsider defeated by an in-workflow check. Such a person
can edit workflows; do not claim this design prevents malicious write access.
No collaborators or main protections are changed here. Successful synthetic
boundary tests and settings readback do not prove a live municipal submission.
No real submission is part of this setup PR.

## Pinned known-good recovery source

The original recovery tag `route-known-good-20261121` preserves the complete
working tree at `a9f65eea52c76a21ad110c78b6dfb4e86f3910e9`. That exact old
code cannot accept an advanced main: it predates this recovery policy.

A separately reviewed successor of that tree adds only this policy and is
pinned, after technical CI and independent review, by an annotated tag object named
`route-known-good-executable-20261121`. Until that content-addressed object exists and points to a
reviewed green commit, recovery dispatch refuses. Its full object SHA is kept
with the commit SHA in the recovery record and supplied explicitly to dispatch.
The guard addresses `/git/tags/<object-sha>`, never a mutable name ref. Moving or
deleting a tag name cannot silently select new source bytes. No ruleset-admin
access or paid service is required. This still trusts GitHub's object API and
the owner selecting the documented pair, not arbitrary user-supplied code.

Recovery runbook: read the documented immutable annotated-object SHA and full
commit SHA, verify that exact object, exact-head independent PASS and green
technical checks, create
a new photo-bound `submission/<original-prefix>` mirror at that commit, then
dispatch once with `source_policy=pinned-known-good` and `source_sha=<that commit SHA>` plus `fallback_pin=<that annotated-object SHA>`.
All the normal incident pins, writer fence, six-hour approval expiry, private
claim/receipt checks and no-replay cleanup still apply. No code merge, Android
rebuild or main-ancestry refresh is needed for that filing. The policy reads
neither main nor a comparison with main, so main advancing to broken code does
not invalidate the fixed snapshot. It still requires the successful exact-head `Independent review gate` status
and current technical CI evidence on the selected fixed source; it is not an offline or city-outage
workaround. Never substitute an arbitrary tag or SHA.

The default `source_policy=current` keeps all previous source rules, including
main ancestry for an explicit unmerged source. There is no automatic fallback,
automatic activation, relaxed CI or retry. Restore only the code source, never
rewind private no-replay claims/ledger or resend an accepted/uncertain case.

## Review status provenance limit

The explicit-source combined-status request sets `per_page=100` and refuses
incomplete evidence. A matching status context is still not an independent
identity. GitHub's individual status records expose a creator, but a bot creator
alone cannot distinguish which trusted or untrusted workflow minted a status
with the same token identity. The operator must still verify the actual
allowlisted formal review and source diff. Creator pinning needs a separate
trusted-producer design and synthetic refusal tests; this patch does not pretend
that matching a display name supplies provenance or silently tighten the known
working recovery source. Blank-source main keeps its prior review semantics.

## Early source-guard refusals

A refused source guard prints one fixed line: `..._SOURCE_REFUSED reason=<TOKEN>`. Tokens are
fixed literals, `TRANSPORT_<ExceptionClass>` for a transport failure whose class is in the read
line's fixed transport vocabulary, or `UNEXPECTED_<ExceptionClass>` for anything else. Nothing private and no response
body is printed. Check failures add counts and sanitized public check names
(`CHECKS_FAILED failed=N pending=M names=...`, `CHECKS_PENDING pending=M names=...`).

A GitHub read that fails prints its own line first, from a fixed vocabulary: `endpoint=`,
`status=`, `content_type=` and `body_bytes=`. The endpoint is `/repos/<repository><path>`, so a
path is sanitized rather than absent: it names the repository and the read the guard was making and
nothing else, and anything outside the public shape prints `endpoint=other`, `status=unknown`,
`content_type=other` or `body_bytes=unknown`. The two first-read refusals that print no read line of
their own are a redirect and an oversize body; they surface only as the guard's `..._SOURCE_REFUSED`
line.

The read is attempted up to `READ_ATTEMPTS` (3) times, `READ_BACKOFF_SECONDS` apart, for a reason a
second read can fix: a 5xx (`RETRYABLE_HTTP`: 500, 502, 503, 504), a transport failure (the
connection never opened, or it dropped mid-body after the headers arrived), and a body that is not
JSON at all. A retried read prints `GITHUB_READ_RETRY reason=<HTTP_<status>|TRANSPORT|INVALID_JSON>
attempt=<n> ...`; the last attempt prints `GITHUB_READ_REFUSED reason=<same token> ...` and the
guard refuses. A transport line also carries `class=<ExceptionName>` when the class belongs to the
fixed vocabulary (`URLError`, `TimeoutError`, `RemoteDisconnected`, `IncompleteRead`,
`ConnectionResetError`, and the rest of `TRANSPORT_CLASSES`). A certificate that does not verify is
refused on the first read, since a second read cannot make it verify, and still prints
`GITHUB_READ_REFUSED reason=TRANSPORT class=SSLCertVerificationError ...`. urllib wraps the
handshake failure in `URLError`, so the certificate error is recognised from the wrapper's
`reason` rather than from the exception that reaches the loop. A read that succeeds after a retry
prints `GITHUB_READ_RECOVERED reason=<same token> attempt=<n> recovered_status=<status> ...`:
`attempt=` names the last attempt that failed and the trailing `status=`, `content_type=` and
`body_bytes=` describe that failed attempt, while `recovered_status=` is the status of the read that
succeeded, in the same fixed vocabulary (`unknown` when the response carries no usable status). Each earlier failure keeps its own `GITHUB_READ_RETRY` line above it. A 4xx, a redirect and an
oversize body are answers: each is refused on the first read with no retry.

The only state that is re-read is "no check failed, required checks present, some still queued or
running". The entrypoints re-run the whole guard (main, branch, pins, expiry, checks) every 10 seconds
for at most `SOURCE_PENDING_WAIT_SECONDS` (default 90, capped at `MAX_WAIT_SECONDS` = 180, `0`
disables). The bounded wait applies only to unfinished check runs (`CHECKS_PENDING`): a pending
explicit-source Independent review gate status is never waited on, the guard refuses it at once. A
failed check, a missing check, a moved main or an expired approval refuses at once. The later
pre-write guard never waits.
