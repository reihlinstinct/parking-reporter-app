# Stabilization plan: approved-batch filing pipeline

Date: 2026-12-03. Status: proposal for owner approval before implementation (items 1-3). Item 4 (release/resume path) is pre-approved by the owner and lands as a separate implementation PR.

## Background: the 2026-12-03 incident

Filing 12 approved cars took 7 dispatches over 2.5 hours. Post-mortem established that every failure was a tested, intentional refusal working as designed; the gaps are missing capabilities, not broken code:

| # | Failure | Root cause | Existing test coverage |
|---|---------|-----------|------------------------|
| 1 | `SAVED_CHECKS_INCOMPLETE` on the submission head | the saved-route gate (owning repository and path to be confirmed; not in this repository) reads `check-runs?per_page=100` and fails closed when `total_count > 100`; the head had accumulated 102 check-runs | the matching test lives with the saved-route gate (owning repository and path to be confirmed; neither is in this repository) |
| 2 | `phase=PACKAGE reason=VALIDATION` | Hand-built zip contained directory entries; the validator correctly refused it | `scripts/test_approved_batch_package.py::test_duplicate_zip_name_symlink_and_directory_refused` |
| 3 | `phase=FETCH reason=VALIDATION` (x2, intermittent) | Transient transport fault (redirect-refused or silent short read); `fetch_live_batch` maps redirect, digest mismatch and oversize to the single token `VALIDATION` | `scripts/test_fetch_live_batch.py` (redirect refusal, no retry), `scripts/test_approved_batch_worker.py::test_fetch_structured_reason_revalidated_and_content_free` |
| 4 | Four cars stranded after a mid-run crash | Reservation claims are `noReplay` by design; no resume or release path exists ("never auto-resumed") | `scripts/test_approved_batch_history.py` hold-side tests; release side: nothing to test, no path exists |

## 1. Concrete tests per failure class

1. **Check-run pagination (gate):** in the saved-route gate (owning repository and path to be confirmed before implementation; not in this repository), page `check-runs` until `total_count` rows are read (hard cap 10 pages), still failing closed on any incomplete page. New tests next to that gate: multi-page fixture with 150 runs accepted when all required checks are present and green; truncated page sequence still refused; the >100 case no longer refuses by itself.
2. **Canonical ad-hoc batch builder:** add `scripts/build_adhoc_batch_package.py` (python-zipfile writer: files only, fixed order, manifest last, deflate, per-case SHA re-verified against the manifest before writing) plus `scripts/test_build_adhoc_batch_package.py` with a round-trip through the worker validator and a test that the builder never emits directory entries. Tonight's run-109 failure was a hand-built zip; a tested builder makes that class impossible.
3. **Fetch-reason tokens:** split `VALIDATION` in `stage` in `scripts/fetch_live_batch.py` into `REDIRECT` (redirect refused), `DIGEST` (byte count or sha mismatch, including silent short reads) and `SIZE` (over limit); `safe_batch_failure` in `scripts/approved_batch_worker.py` admits the new tokens. Update `scripts/test_fetch_live_batch.py` and the worker's closed-vocabulary tests to lock the new mapping.
4. **Release/resume path:** covered by item 4 below (approved, separate PR) with its own tests.

## 2. Fetch hardening with bounded retry

`stage` in `scripts/fetch_live_batch.py` gains a bounded retry for transient classes only:

- Retry at most 2 times (3 attempts total) on `TIMEOUT`, `TRANSPORT`, `HTTP_5xx` and `DIGEST` (short read). Never retry `REDIRECT`, `SIZE`, `HTTP_4xx` or input-validation failures.
- Each attempt is a full re-fetch (no ranges); the digest is verified after every attempt; the existing partial-file cleanup already protects staging.
- Attempt count surfaces as a number in the stage log line only; no endpoint, URL or response content is logged (closed vocabulary preserved).
- Tests: opener stub failing once/twice then succeeding; refusal classes never retried; attempt budget enforced; partial bytes from a failed attempt never reach the destination.

## 3. Owner-approved claim release path (design for the approved implementation PR)

- A release is an explicit, encrypted record in the private history repo: `api-trials/<original-sha256>.release.aesgcm`, written only by a dedicated workflow route (`RELEASE_HELD_CLAIM`) requiring the exact claim identity, the same owner-dispatch gates as filing (actor, attempt, expiry, green source), and a confirmation token.
- `approved_batch_history.reconcile` accepts an original whose claim has a matching, well-formed release record, and continues to refuse everything else. Claims without releases hold forever, exactly as today.
- No resume semantics: a released case is never continued from its crashed run; it is filed only as a fresh case in a new approved batch. `run_batch` keeps "no resume, retry, replacement or later case" unchanged.
- Tests: released claim passes reconcile; held-but-not-released still refuses; malformed/mismatched release refuses; release route refuses wrong actor/attempt/expiry; the release write is create-only (no overwrite).

## PR split and order

1. `fix(saved-route): paginate check-run reads` + tests.
2. `feat(batch): canonical ad-hoc batch builder` + round-trip test.
3. `feat(fetch): distinct fetch-reason tokens` + tests.
4. `feat(fetch): bounded retry on transient fetch failures` + tests.
5. `feat(claims): owner-approved release path` + tests (pre-approved).

Each PR is a draft, merges on green per the review-gate decision, merge commits only, native review through the dev manager.
