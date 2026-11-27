# Submission journal recovery safety

Issue #751. Single-photo and multi-photo journals share these rules:

- Admit schema versions 1 and 2 only on their matching route, as exact integral values. Missing, future, fractional and wrong-type versions refuse before any journal write or municipal call.
- Fresh single-photo sends compute and persist the digest of a defensive copy of the actual outgoing bytes, plus contact/report text identity. A supplied digest must match those bytes.
- Older `created` or `attaching` single-photo journals without both identities hold for manual review. The replacement attempt cannot supply missing provenance. Existing `complete` journals still stop without municipal traffic; `creating` remains uncertain and never creates again.
- A persisted legacy `prepared` journal does not prove contact registration was never attempted. It holds rather than migrating or deleting the file. New prepared journals carry `contact_intent_version: 1`.
- Before contact POST, persist `contact_writing`. A timeout, missing contact ID, interrupted process or failure to persist the response leaves that durable intent blocked. Never repeat the contact POST automatically.
- After a confirmed contact response, persist `contact_ready` with its ID, before the existing `creating` checkpoint. A restart at `contact_ready` can continue without another contact POST. Photo-only retry cannot create a case from this state.
- Case and photo uncertainty semantics are unchanged. No automatic journal deletion, schema migration, live trial, multi-photo activation or recovery bypass is added.

Preserve an uncertain journal and reconcile with authoritative municipal evidence. This patch does not add a UI that authorizes recovery, nor prove that the municipality deduplicates contact POSTs.

Offline regression coverage includes malformed schemas, missing identities, changed bytes, legacy prepared states, contact accepted then timeout, exceptions before/after durable contact response, restart, and state-store faults through case creation and attachment completion. Coordinator and file-store tests run alongside these cases. Native device CI and independent review are still required for release.
