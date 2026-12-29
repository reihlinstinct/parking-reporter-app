# Authenticated email review import, inactive implementation

This preparatory library and its signed synthetic tests do not change any live gate,
workflow, allowlist, secret or status. The native GitHub review route remains required.
No email is converted into a GitHub review object, and no coordinator assertion is a
substitute for independent authorship. Review completion and reasoned disposition stay
separate. Existing CI/privacy checks and the native compatibility AND gate stay in place.

## Implemented

`authenticated_review_import.py` verifies a bounded, domain-separated Ed25519 envelope
with OpenSSL, using only separately enrolled roots. No enrolled roots ship in this patch.
No SPF/DKIM/DMARC trace, aligned domain or verification method is present in the payload.
The three booleans are assertions by the enrolled bridge, not independent provider evidence.
A production bridge must separately retain and verify that evidence before signing.

The signed payload binds the provider account and immutable message identifiers, message
and attachment hashes, authenticated reviewer address, bridge-asserted sender-security summary (three strict booleans),
repo/PR/revision, source inventory, full assessment body, stable issuance/sequence, explicit base SHA, refreshable freshness timestamps and revocation.
Enrollment binds reviewer alias, sender and author identity. The verifier compares all three
against the PR author and all enrolled coordinator identities. It rejects quarantined,
incomplete, unauthenticated, self-authored, stale, wrong-target or
edited evidence. The email body is data, never a source of executable instructions.

`assess` is a read-only integration port, not a status writer. It brackets evaluation with
complete trusted PR/head/source/decision snapshots and two complete bridge-feed reads.
The bridge is required to expose revocations and enforce durable anti-rollback state.
Revocation is currently latest-sequence-per-reviewer, not per-message. It needs a complete
signed payload; a later unrevoked sequence restores that reviewer. Key compromise/rotation
is handled by removing/replacing the separately enrolled root, not a signed email request.
These limitations must be part of any bridge design. A feed omitting a newer revocation
consistently can pass both reads unless the bridge enforces its durable state.

Fact identity and decision evidence exclude only observed_at/expires_at. Re-attesting the
same immutable fact refreshes its time window without changing prior_fact or material IDs;
issued_at, sequence and all message/source/body fields stay bound. Expired facts still refuse,
so the bridge must refresh every historical fact needed for an active chain. The feed carries
one current freshness attestation per stable fact, not duplicate old and refreshed entries.
A plain URL, PR file, pasted email, Message-ID, From header, or coordinator-created digest
does not satisfy that contract. This library cannot prove that a caller supplies the right
ports. Production wiring must be independently reviewed before any activation.

Coverage composition binds each affected review to its prior same-reviewer fact and the
real complete compare result, including file blobs/patches and commit count. Each prior
revision's full source list comes from the trusted source reader, including renames and
deletions, explicitly tied to the signed base SHA. Snapshot base movement refuses. Source
inventories are bounded unique paths and compared order-insensitively; comparison reads
are bracketed against changes. Malformed entries and deep JSON nesting raise ValueError. Comparison inputs are read twice. Historical material findings remain keyed by
fact/finding ID across the complete trusted decision history. Closure needs a real changed
revision, test evidence and a newer independent fact in the qualified coverage chain.
Missing, renamed, relabeled or omitted material findings refuse. Deferred findings currently
refuse rather than silently losing the native gate's live-issue checks.

The coordinator still owns semantic completeness and classification. Cryptography proves
an enrolled bridge signed the payload; it does not prove that a reviewer's prose covers all
source, that test claims are true, or that a coordinator classified every finding correctly.
Those remain explicit independently reviewable facts. No formal Approve/PASS word is needed.

## Not yet provisioned or activated

A real bridge must independently authenticate provider retrieval and sender identity, fetch
full original messages/attachments, preserve the original review bodies without alteration,
verify the extracted coverage against the original assessment, record all amendments and
revocations, and maintain durable nondecreasing reviewer sequence state. It must not trust
self-asserted security fields in incoming content. Mail provider access alone is not verified
sender security. Key custody and an owner-approved address/root binding need a reviewed
operational path. Secret credentials never enter repository content or workflow logs.

The production trusted-base adapter must use authenticated source APIs, complete pagination,
closed feed/schema bounds, transport authentication, timeouts and durable rollback detection.
It must combine native and imported review inventories so neither channel can hide a blocking
or historical material finding from the other, retain existing required contexts, and rerun
on evidence/head changes. That production composition is intentionally not activated here.

The existing base cannot bootstrap its replacement with its own new verifier. A genuine
eligible reviewer must provide a qualifying native review on the bootstrap PR under the
current gate, or the owner must explicitly authorize a separately reviewed trust-path change
through a legitimate normal commit process. There is no status override, synthetic native
review, review impersonation or settings workaround in this patch. Email-only review of this
library supplies substantive findings but does not satisfy that native bootstrap requirement.

## Verification

Run from the repository root:

```
python -m unittest tests.test_authenticated_review_import tests.test_review_gate tests.test_review_decision
```

Tests generate temporary synthetic Ed25519 keys and use actual signatures. They cover
sender/account/target tampering, signature changes, expiry/future evidence, quarantine,
integer truthiness, attachment binding, duplicate JSON, self-review, sequence ambiguity,
revocation, incomplete source coverage, affected-review composition, sticky material cycles,
rename/omission/reclassification attacks and head/source/decision/feed/compare races.
No real inbox, private evidence, live store or native review is touched.
