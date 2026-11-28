# Organization submission execution mirror

Development remains in `reihlinstinct/parking-reporter-app`. The organization copy
`civic-form-tools/parking-reporter-app` is an execution destination, not a second
development branch. This code does not activate it.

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
workflow-guard assertion regressions. The assertions now parse YAML and retain
the exact original repository-name/ID and existing main/always/event bounds.
All 34 affected tests pass; the same 34 pass on the unmodified base.

The tests-directory surface has 309 tests with three content-assertion failures
on both the base and this branch: assistant category reset, screenshot inventory,
and ledger database construction. They are not introduced by this change, but
are still open failures, not a green full-suite claim. Strict JDK17 standalone
bridge validation passes 130 tests, and the focused process/preflight suites
pass 9 and 6 tests. Local results do not replace hosted CI or native review.
