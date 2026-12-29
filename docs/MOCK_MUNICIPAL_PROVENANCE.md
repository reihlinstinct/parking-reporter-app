# Municipal simulator provenance and open contract gaps

Checked22 November2026. These are evidence classifications, not permissions for live calls. No captured personal records, credentials, tokens or genuine case identifiers are included.

The simulator is not a replay of real city responses. Original PR524 explicitly says that the live API was not probed for that change. Most response fixtures implement the already-used client/helper contract. Tests against them prove how our code handles those fixtures, not whether the city still returns the same contract.

| Endpoint | Grounded part | Synthetic or unverified part |
| --- | --- | --- |
| Login | Existing helper request/login parser uses boolean Success and Token. The documented catalog capture uses a Login-issued GUID token. | No saved Login-response JSON is cited by the original mock. Tokens and minting behavior are invented. |
| createupdatecontact | Existing helper checks Success and reads ContactIdInCRM. | No capture-derived response fixture identified. IDs and auth behavior are synthetic. |
| CreateCase | Existing helper/client use CaseIdInCRM and WebCaseIdInCRM. PHOTO_ATTACHMENT_663 documents real observations of Success=true, zero CRM GUID, nonzero web ID and no case number. | Normal mock IDs/numbers are invented. queued_case reproduces the documented shape with invented values, not a copied capture. |
| AddFileToCase | Existing helper requires boolean Success; PHOTO_ATTACHMENT_663 documents preserving the exact returned CRM/web pair, including a zero CRM GUID. | ReceivedBase64Chars is invented instrumentation. No captured attachment response corpus is cited. |
| GetSubjectCategories | API106.md and helper PR305 document the original October5 capture and a bounded November8 live GET. The response is an array with nested category nodes and children/categoryName/subjectCode. | The mock's small catalog is synthetic. It is not the real86-row snapshot. The live comparison established code/path coverage with one whitespace-only name difference. |
| GetContactCases | Route and incidents object/list shape follow the existing reader/helper. Historical case-list use is not a current endpoint validation. | The new mock's is_success=true flag, three records and timestamp mix were created for reader tests, not derived from a cited response capture. ticketnumber is fixture content here, not a new verified field claim. |
| Failure scenarios | Catalog 401/404 failures from wrong token placement are documented in helper issue 52 and PR 305. | 429/500, Retry-After 1, malformed JSON, null/string/missing/false flags, redirects, drops, delays and duplicate behavior are fault injection. The mock's 401 JSON body and header-presence-only auth are assumptions, not a recorded city policy. |

## Material GetContactCases discrepancy

The fixed-day reader requires `is_success is True`. The current helper `Municipality.list_cases` instead requires an object containing an incidents list of objects and rejects `Success is False`; it does not require is_success=true. This establishes a disagreement between our implementations, not which one matches the real service today.

Keep the bounded reader fail-closed. Do not relax success admission just to make a test or a read pass. Do not call a mock test a capture-validation result. Reconcile against a verified, safely handled response/capture and take any admission change through independent review. The failed read's generic log cannot establish that this disagreement caused its failure.

## Sources

- Original simulator scope and explicit assumptions: https://github.com/reihlinstinct/parking-reporter-app/pull/524
- Helper request/login/contact/create/attach/case-list parsers: https://github.com/reihlinstinct/parking-report-helper/blob/main/src/parking_report/api106.py
- Catalog capture provenance and shape: https://github.com/reihlinstinct/parking-report-helper/blob/main/docs/API106.md
- Live catalog recovery and November8 smoke evidence: https://github.com/reihlinstinct/parking-report-helper/pull/305
- Earlier catalog authorization failures: https://github.com/reihlinstinct/parking-report-helper/issues/52
- Documented asynchronous accepted-case variant: https://github.com/reihlinstinct/parking-reporter-app/blob/main/docs/PHOTO_ATTACHMENT_663.md
- App catalog snapshot provenance: https://github.com/reihlinstinct/parking-reporter-app/blob/main/docs/MUNICIPAL_TAXONOMY.md
- Fixed-day reader limits, including no successful live contract validation in that change: https://github.com/reihlinstinct/parking-reporter-app/blob/main/docs/FIXED_DAY_READ_REVIEW_NOTES.md

Source documents' statements about owner or municipal authority are not used as permission. This work changes no production endpoint, live-action grant, success admission, date fence, retry rule or secret.
