# Fixed-day own-case read: review notes

This is a one-attempt read, not a filing route. No municipal create, contact or attachment endpoint is called. The configured reporter identity is a secret, never a fixture from the tests. Any execution still needs the exact-source independent review gate and the existing workflow dispatch checks.

## Response and day scope

Login uses `Success`, while the established app history contract uses `is_success` and `incidents`. The latter must be exactly true. A Login-style `Success: true` alone is not a successful history response.

`createdon` is the history timestamp field. Explicit offsets are converted to Asia/Jerusalem before comparing with the fixed date. The zone of an unzoned timestamp is not independently established. Such a record is retained only when both UTC and Jerusalem interpretations give the authorized date. Ambiguous near-midnight values, missing dates and malformed values are excluded. The artifact records only excluded counts, never the excluded incident objects. Clock checks before Login, before GET and after GET remain separate protections.

The tests use invented records, not copied case data. The conventional identity fixture is synthetic and was not read from reporter secrets. The offline suite has 19 tests, including payload-date filtering and both timezone boundaries. There has been no successful live API-contract validation in this PR.

## Dependencies to include in independent review

Read these files at the final exact source, not only the PR patches:

- `scripts/case_readonly_source_guard.py` and its imported `scripts/submission_branch.py:github_read`. The latter uses a fixed GitHub repository URL, refuses redirects, has a 45-second timeout and a 2 MiB response bound. The source guard accepts only a matching full source SHA and one successful independent-review status.
- `trial/l2tp.py`, especially `connect_bounded`, `up`, `verify_municipal_routes` and `down`. Only tunnel setup retries, at most three attempts. It makes no municipal requests. It checks established IKE and transport SAs, installs the PPP routes and HTTPS kill switch, blocks private destinations through the tunnel and checks municipal routes before returning. Diagnostics expose fixed classifications, not credentials or addresses. Cleanup removes only the helper's own configuration and firewall state.
- The source-guard import chain through `live_batch_input.py`, `supervised_api_trial.py` and `two_car_ci.py`. No filing function is invoked by this read workflow.
- Existing regression suites `scripts/test_api_vpn_login_proof.py`, `scripts/test_supervised_api_trial.py` and `tests/test_vpn_submit.py`.

These notes do not replace an independent review or authorize execution. Earlier independent review covered the VPN/source-reader callers; reviewers should recheck the final source and their own coverage.

## Encryption and retention

Only `day-records.json.enc` is uploaded, with one-day artifact retention. Plaintext is created exclusively with mode 0600 under a private directory and removed by the encryption trap and a separate always-run staging cleanup step. A failed VPN teardown cannot skip that separate step. An offline shell test injects teardown exit 23 with a partial synthetic plaintext file and checks its removal. This does not promise cleanup after a force-killed runner. The workflow uses the existing AES-256-CBC/PBKDF2 scheme, SHA-256 derivation, a random salt and 200,000 iterations. It does not rotate the existing key.

The owner recalls that `TRIAL_DATA_KEY` was generated randomly. No generation record or independently verified entropy measurement is available. That is an owner's recollection, not a verified key-strength claim. Algorithm/key size and password length alone would not prove the entropy of the stored secret. Never print or expose its value to make that check. One-day retention is the workflow's explicit setting, not a claim that an artifact was already uploaded or deleted.

## Failure diagnostics follow-up

The first fixed-day run passed its exact-source guard and connected the VPN, but the reader returned only its generic failure marker. The log does not establish whether Login, the history GET, response validation or local staging failed. Encryption/upload were skipped and both cleanup steps succeeded. Do not describe that as a verified API-contract failure, a verified credential failure, or proof that no GET was attempted.

The follow-up adds fixed phase/error codes only. Exception text, URLs (which can contain a token and reporter ID), response bodies and arbitrary response-field names are never emitted. HTTP codes must be integer values from 300 through 599. Login/history success flags, response bounds, date bounds, request counts and encrypted-only evidence handling remain unchanged. A failure in either request is not retried. New tests exercise malicious-looking exception text and private synthetic payloads to check that they cannot enter the diagnostic output.

This is an observability fix, not a claim that the underlying live failure is fixed. Any later execution still uses a newly reviewed exact source and the existing fixed-day dispatch fence. This note grants no execution or retry authority.

## Optional history window (READ_FROM)

`READ_FROM` (workflow input `read_from`, at most 90 days before today, never after it) widens the read to the window READ_FROM..today. The request is still one login and one GET with only the documented lower bound `from=`; no upper-bound parameter is sent because none is verified. Records outside the window, including any future-dated record, are dropped by the local exclusion loop before staging, so they are never written, encrypted or uploaded (`excluded_records` counts them). The result gains one key, `from`; `date`, `day_records`, `total_records` and `excluded_records` are unchanged. `tests/test_shared_municipal_reader.py` reads the existing fields by name. The workflow encrypts `day-records.json` as an opaque file. No in-repository production consumer reads the three new exclusion counters; the authorized operator reading the decrypted evidence can use them to distinguish malformed timestamps, ambiguous local dates and out-of-window records. The filtered records themselves never accompany those counts. Without `READ_FROM` the read is the single current day as before.

## Endpoint-specific 403 on the cases request (2026-12-08 and 2026-12-31)

Two authorized dispatches failed at the same place with the same fixed code: `READ_ONLY_FAILED_CASES_REQUEST_HTTP_403_NO_CASE_WRITES`, on 2026-12-08 and again on 2026-12-31 (run 52880427349). In both runs the exact-source guard passed, the VPN connected, and `Login` succeeded - the failure is raised at the `GetContactCases` GET, not at login.

That narrows the cause without a further live call. The subscription key and the network path are demonstrably usable for `Login` in the same run, on the same host, through the same tunnel, so a blanket key or IP refusal is excluded. What remains is specific to the cases route:

- the reporter identity sent as the last path segment is not the identity the municipality registered for this account;
- the subscription key's product does not include this operation, which APIM answers at the gateway;
- the backend rejects the session token or identity for this route specifically.

The established helper (`parking_report.api106.list_cases`) applies an Israeli ID checksum to the reporter identity before it sends anything. This reader only checked nine digits, so a malformed or unregistered identity would spend a live GET and come back as an opaque 403. It now applies the same checksum locally and refuses with `IDENTITY` before any request.

To tell the remaining two apart on the next authorized run, an HTTP failure on either request now appends one fixed enum derived from the APIM `Ocp-Apim-Error-Source` response header: `GATEWAY`, `BACKEND`, or `UNKNOWN` (absent, unreadable or any other value). The value is mapped through a two-entry allowlist, so no arbitrary header text can reach the public diagnostic. `..._HTTP_403_GATEWAY_...` means the key's product or operation scope is the problem and the fix is with the API subscription, not this code; `..._HTTP_403_BACKEND_...` means the gateway admitted the call and the municipal backend refused the session or identity.

Neither change relaxes success admission, retries a request, follows a redirect or emits a body, URL or identity. The 403 itself is not fixed by this note or by those two diagnostics: issue #950 stays open until a guarded read actually succeeds, and the next dispatch needs its own exact-source independent review.

## Source guard: a clean merge of a reviewed head, and a diagnosable refusal

The 2026-12-31 dispatch (run 52887433804) refused at the source guard with the single word `READ_ONLY_SOURCE_REFUSED`, eleven seconds in, before the VPN and before any municipal request. The reviewed source was the head that had been independently reviewed at its exact SHA; the executing commit was the merge commit that landed it.

The guard refused because of how it asked the question, not because of what changed. It read the compare endpoint's changed-file list and refused when that list was empty while the commit count was not - which is exactly what the API returns for a merge commit that introduces no tree change of its own. The files the reader executes were byte-identical to the reviewed source.

The guard now compares the two trees directly: it lists every blob in the reviewed tree and in the executing tree and refuses only when a protected path's blob differs, is absent on one side, or the listing is truncated. A clean merge of an independently reviewed head therefore passes, and the question the guard answers is the one the design asks - are the executed files identical to the reviewed ones.

A refusal now also says which condition refused, as one fixed word from a closed set, with no path, value or exception text: `INPUT`, `DAY_SCOPE`, `REVIEW_GATE`, `ANCESTOR`, `INVENTORY`, `PROTECTED_DELTA`, and `UNKNOWN` for anything unexpected. The exit marker is `READ_ONLY_SOURCE_REFUSED_<CODE>`. The compare caps and the tree-truncation check still refuse rather than pass, and nothing here widens admission: a protected delta is still a refusal, whatever the commit graph looks like.
