# Shared municipal HTTP simulator

`tools/mock_municipal/server.py` is the shared, standard-library-only server for Android, iOS and bounded-reader integration tests under #522. It binds `127.0.0.1` only. It never connects to the city, starts a VPN, reads credentials, or writes report data to disk. All tokens, case IDs, numbers, catalog entries and records are synthetic.

This is a test stand-in, not a municipal specification. Passing these tests does not prove the live API, VPN, authentication, upload, or a real case's status. See [endpoint provenance and open contract gaps](MOCK_MUNICIPAL_PROVENANCE.md). In particular, the GetContactCases `is_success: true` envelope is currently a reader expectation, not a verified capture; agreement between this mock and that reader is not external validation.

## Start and stop

```sh
python3 tools/mock_municipal/server.py --port 8106 --scenario ok
```

For test harnesses, use an ephemeral port:

```sh
python3 tools/mock_municipal/server.py --port 0 --ready-file /path/to/private-test-dir/ready.json
```

The parent directory must exist. The server atomically creates a complete readiness JSON file with `base_url` (including `/CRMCityConnect/api/jerusalem/`) and `control_url` (the origin). An existing file or symlink is never overwritten. It contains only the listener address, no request or response data. The harness must own the child process, verify readiness with a control request, and terminate/wait for it and remove its temporary directory even after a failed assertion. Startup and shutdown must have timeouts. No persistent background service is required.

## Municipal routes

Under `/CRMCityConnect/api/jerusalem/`:

- `POST Login`, `createupdatecontact`, `CreateCase`, `AddFileToCase`.
- `GET GetSubjectCategories?token=...` returns the synthetic catalog tree.
- `GET GetContactCases/{token}/{contactType}/{syntheticID}?from=YYYY-MM-DD&caseType=2` returns a synthetic `is_success`/`incidents` object. Both numeric path identifiers must have nine digits. The date is strictly parsed. Extra, missing or repeated query fields are rejected. The three fixtures include noon on the requested date, noon on the preceding date, and 23:30 UTC on the requested date. The bounded Jerusalem-day reader must retain only its authorized slice.

A subscription-key header must be present. This checks presence only, not validity. The mock does not authenticate a reporter, enforce VPN connectivity, or capture real identities. POST request bodies must be JSON objects; case payloads are hashed, not stored, for synthetic duplicate detection. Request counters contain endpoint names only. `GetContactCases` is a fixture response, not a persisted ledger of earlier synthetic submissions.

Success for POSTs is boolean `Success: true`. Success for case reads is boolean `is_success: true`; the catalog is an array. Case IDs have `mock-` prefixes and case numbers have a `0000-` prefix. Field shapes used by these clients are tested; record contents, duplicate behavior, catalog values, and unauthorized-response bodies remain assumptions. The mock is not evidence for any new production endpoint. The apps' production URLs and absence of case-status client methods are unchanged.

## Documented asynchronous case variant

`queued_case` on CreateCase returns boolean success, a zero CRM GUID, a synthetic nonzero web ID and no case number. This shape is documented from real observations in [PHOTO_ATTACHMENT_663.md](PHOTO_ATTACHMENT_663.md); the fixture values here are invented. The scenario does not consume preceding Login/contact calls. Receiving a queued case enables exact CRM/web pair checking for attachments until mock reset, even after the queued response count is exhausted. Attachment requests reject substituting one ID for the other. State-machine tests must preserve the accepted case and use the web ID for history when a numeric number is absent. This is not a new live filing or lookup.

## Failure scenarios

Choose `--scenario MODE`, or use the control API below.

| Mode | Response |
| --- | --- |
| `ok` | Normal synthetic success |
| `rate_limit` | HTTP429 and `Retry-After: 1` |
| `server_error` / `unauthorized` | HTTP500 / HTTP401 |
| `slow` | Delay before answering, configurable from0 to60seconds |
| `drop` | Close after reading the request, before answering |
| `redirect` | HTTP 302 to a counted route on the same loopback server; clients must refuse |
| `bad_json` | Non-JSON bytes with HTTP 200 |
| `non_object` | JSON null |
| `bad_success` | String `"true"`, never boolean success |
| `failure` | Boolean false |
| `missing_success` | No required success flag |
| `missing_token` | Boolean success without a session token, for Login tests |
| `oversized` | Otherwise-successful JSON padded beyond 16 MiB |
| `bad_cases_list` | `is_success: true` with a non-list `incidents` |
| `bad_case_item` | `is_success: true` with a null record |
| `duplicate` | Assumed behavior: identical CreateCase body is refused after the first |

Case-specific list/item scenarios do not consume a preceding Login request. Other structural modes should be limited to the intended endpoint, especially catalog and missing-token cases.

The server caps request bodies at16MiB, idle sockets at5seconds, and delays at60seconds. The oversized-response mode allocates one bounded fixture buffer to exercise client read limits.

## Runtime controls

- `POST /__mock/scenario` with `{"mode":"drop","endpoint":"AddFileToCase","count":1}`.
- Optional `endpoint` limits the scenario; optional positive `count` applies to the next matching requests and then falls back to `ok`. Optional `delay` controls `slow`.
- `GET /__mock/stats` returns per-endpoint request counts and the configured mode.
- `POST /__mock/reset` with `{}` clears scenario, counters and synthetic duplicate/token state.

Counters plus `count: 1` prove no transparent retry: an unintended second attempt would see a success response. For an uncertain CreateCase or attachment, a low-level transport's ability to make another explicit call is not permission for the submission state machine to do so.

## Actual client tests and free CI

Android:

- `SharedMunicipalHttpContractTest` starts a Python child process, then uses the real `OkHttpMunicipalClient` through its existing test-only factory. It covers Login/contact/CreateCase/photo/catalog success, invalid flags and shapes, malformed and oversized bodies, 401/429/500, redirects, dropped fresh/pooled connections, request counts and no automatic retry.
- `SharedMunicipalSubmissionContractTest` uses the real transport and state machine. It proves completed work sends no second request, uncertain creation remains held, and uncertain attachment retains its case and refuses a blind rerun. An explicit synthetic photo retry cannot create another case.
- Gradle passes the committed server path to tests and includes it in test-task inputs. The ordinary `android.yml` `testDebugUnitTest` run executes both classes. The standalone bridge also executes the transport class from the exact same source without requiring an Android SDK. Both use free Ubuntu runners and their normal CI gates.

Python:

- `tests/test_mock_municipal.py` tests the server itself, including actual CLI startup and atomic/exclusive readiness publication.
- `tests/test_shared_municipal_reader.py` calls the real bounded reader with its normal no-redirect urllib opener over loopback HTTP. Only the imported test library's BASE is patched. The production URL, fixed-day fence and one-Login/one-GET behavior are unchanged. Positive and negative scenarios prove date filtering, no retries/writes, and expiry before Login, after Login and after GET.
- `repository-checks.yml` runs both suites. No private input, live municipality request, encrypted production artifact, or secret is needed.

iOS wiring belongs to the coordinated iOS adapter/CI change. It must pin the reviewed server commit, run the real URLSession client over HTTP rather than intercept with URLProtocol, own server cleanup, and produce a green native test run on free macOS CI. Existing URLProtocol unit tests remain useful and do not substitute for that run. Until the native job actually succeeds, iOS integration is not verified.

The server only listens on the test runner's loopback interface. A physical device would require a separate explicitly approved development arrangement; no such connection or production activation is included.
