# Organization submission execution mirror

Development remains in `reihlinstinct/parking-reporter-app`. The organization copy
`civic-form-tools/parking-reporter-app` is admitted as a read-only source-validation
destination, not as a second development branch and not as a filing executor.
Submission execution stays original-only: the jobs that file a batch or a case keep
`github.repository == 'reihlinstinct/parking-reporter-app' && github.repository_id == '1411863751'`
and are skipped in the organization copy. Admitting the organization copy to filing is
a separate decision with its own authority, and this change does not make it.

Concretely, in `civic-form-tools/parking-reporter-app` the source job runs with
`contents: read` and `checks: read`, no environment and no secrets, and the submit job
is skipped. In `reihlinstinct/parking-reporter-app` every job behaves exactly as before.

## Trust boundaries

The runner admits only exact repository-name and numeric-ID pairs and the existing
owner actor. Review, technical checks, current-main ancestry and named recovery
pins are always read from the original source repository. The execution reference
must independently point to the same commit. A copied Git commit does not copy
GitHub check records. A failed source read stops execution without fallback.

The selected entrypoints are `approved-case-batch.yml` and `submission-branch.yml`.
Every other current-head job is original-only, except the two existing hard-disabled
workflows, which remain literally false. No existing workflow condition, step,
permission, concurrency setting, trigger, immutable package pin or cleanup policy
is removed. The supervised trial checker requires its exact guarded condition.

## Fail-closed paths, stated plainly

- **Source reads from a mirror run.** `github_read` in `scripts/submission_branch.py`
always reads the original repository (commit statuses, compare, check runs), and a run
in the organization copy carries a token scoped to that copy. Those reads can return
403/404 there, which refuses the run before any effect. That is the intended direction,
but it means the mirror path cannot be assumed to work with `github.token` alone; the
live source-read proof in the activation checklist exists for exactly this.
- **Release route.** `pin_release_inputs` in `scripts/approved_batch_worker.py` still
requires the original repository name and id, so a release dispatch in the organization
copy passes the workflow guard and is refused by the script with `batch repository
refused`. The release route is original-only by construction; the two conditions are
not aligned, and aligning them would change who can dispatch a release, which is not
this change's call.

## Activation checklist

- Qualified native review and green technical CI on the exact original commit.
- Byte-identical source commit copied to the execution reference.
- Historical-reference workflow isolation verified before enabling Actions.
  Current-head guards do not protect historical branches. The allowed-actions
  setting limits dependencies, not top-level workflow entrypoints.
- Nonselected workflow states disabled before repository Actions is enabled.
  Disabling a workflow does not cancel an already running job.
- Environment protection and deployment branches checked against the original.
  Reporter, municipality, VPN and private-store credentials stay environment-only.
- Content-free live source-read proof with the actual execution token.
- Same private `parking-reports` archive, ledger and claim namespace, with a
  read-only refusal proof for an existing accepted identity. No new empty ledger.
- Original and legacy city writers held, no in-flight conflicting run, one active
  execution destination. Repository-local concurrency is not a cross-repo lock.
  Same-photo claim CAS does not serialize different reports.
- Actual report authorization, immutable package hashes, expiry, mandatory VPN
  checks and no-replay controls remain required. Never rerun an uncertain write.

No checklist item is automatically satisfied by merging this change. Activation,
secret provisioning and a live report require their own established authority.

## Tests

The local source and workflow suites cover repository-pair mismatches, source-read
403/404 refusal, original-source and execution-reference separation, pinned
fallbacks, selected workflow guards, hard-disabled workflows and strict trial pins.
JDK-backed bridge tests and the normal Android/JVM checks must run in CI. Missing
JDK tools are not a passing test result.

## Local qualification scope

The earlier 632-test result covers the scripts-directory surface, not every
Python test in this repository. A later complete-text review identified four
workflow-guard assertion regressions. Those assertions now compare the exact guarded
condition: `tests/test_preview_signing.py` and `tests/test_weekly_matrix_reporter.py`
assert the guarded line as text so no job gains a YAML dependency, and
`tests/test_snapshot_restore_proof.py` keeps the YAML parse it already had. All 34
affected tests pass; the same 34 pass on the unmodified base.

The tests-directory surface has 309 tests with three content-assertion failures
on both the base and this branch: assistant category reset, screenshot inventory,
and ledger database construction. They are not introduced by this change, but
are still open failures, not a green full-suite claim. Strict JDK17 standalone
bridge validation passes 130 tests, and the focused process/preflight suites
pass 9 and 6 tests. Local results do not replace hosted CI or native review.
