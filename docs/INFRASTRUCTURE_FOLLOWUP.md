# Separate infrastructure request from an accepted parking photograph

This core is inactive. No worker imports it, and no package, history guard, claim adapter,
workflow input or live route admits it. Existing duplicate protection remains unchanged.

A photograph can legitimately evidence both parking enforcement and a request for bollards.
The photo identity is evidence identity, not necessarily municipal-purpose identity. Requiring
a resident to take another photograph solely to work around that distinction is avoidable.
This proposal preserves the original parking claim and creates one explicit infrastructure
followup, not another parking complaint.

## Core contract

- Only a completed, photo-attached, single-original category1145 parent can be referenced.
- Parent manifest, exact Git blob revision and WebCase are read and pinned. Parent remains
  byte-for-byte immutable. A changed parent causes a hold before the next effect.
- Only category1280 with purpose `install_bollards`, no plate and exactly the same location,
  original identity and approved photo is allowed. New text/report identity is required.
- The future caller must authenticate the source and establish owner permission. An authority
  reference in supplied data is audit context, never a grant or identity proof.
- One separate create-only/CAS slot per original, regardless of text/report ID, owns all new
  progress and receipt. Existing, completed and uncertain slots all refuse a fresh execution.
- Reservation and creating/attaching intent precede their respective municipal effects.
  Persistence failure poisons the port. No automatic retry, resume, reset or claim deletion.

## Required integration, not implemented in this PR

1. Versioned package declaration carrying exact parent claim revision and new approved case.
2. Authenticate/decrypt the parent from a current pinned private snapshot. Verify original
   bytes and outgoing bytes through the existing package validators.
3. A separate fixed `infrastructure-followups/<original SHA>` encrypted claim namespace with
   create-only first persistence, acknowledged exact-revision CAS and uncertainty poisoning.
   It must never write or initialize a parent claim port or derive a key from arbitrary input.
4. Read-only history must still scan all historical objects. Any allowance for parent evidence
   must be limited to authenticated parent provenance, never a global hash exemption. Historical
   followup references and any ambiguous/unrelated reuse must hold. Ordinary routes must also
   recognize followup slots. Concurrent executions must contend for the same durable slot.
5. Preserve source/CI/current-main checks, writer fencing, VPN, receipt artifacts and no-replay
   behavior. Return a distinct followup receipt, never overwrite the parent receipt.
6. Synthetic integration tests must cover races, forged parents, conflicting historical copies,
   uncertain saves/effects, alias reuse and failed admission with zero city calls. Independent
   review and required CI must qualify the actual integrated head before activation.

The injectable core tests do not prove those adapters or admission rules. No real municipal
write is needed or authorized as a test. Native app behavior is unchanged.


## Integration followup (stacked PR, not activated until qualified main)

The stacked integration adds an explicit `FILE_APPROVED_BOLLARD_FOLLOWUP_ONCE` confirmation
on the existing workflow, not a parallel municipal route. Version3 packages contain exactly
one existing validated general manifest plus `infrastructureFollowup: {parent, link}`. Parent
pins are `originalSha256`, exact claim blob `claimRevision`, and private `archiveFolder`.
The link is the core's fixed parent revision/WebCase/purpose/authority reference contract.
Ordinary version1/version2 package readers reject version3.

The worker authenticates/decrypts the exact parent and verifies the archived receipt, metadata
and full original/approved photo bytes. It omits only that parent claim, its equal receipt and
verified evidence photos from the ordinary conservative history scan. It redacts only the
known parent-original provenance field in its report and summary metadata; all other fields,
all other paths and all other historical claims remain scanned. Unknown parent subtree files,
changed copies across snapshots and any existing followup slot hold. The new fixed encrypted
namespace is included in ordinary history and fetch planning too.

Current private heads are rechecked before reservation, parent claim is GET-only and rechecked
before each effect, and the same workflow concurrency group and explicit writer fence remain.
A race for the infrastructure slot uses create-only first write, so one reservation wins and
the loser stops without creating a municipal case. Save response loss never retries. All later
progress uses exact blob CAS. Parent claim is never initialized for update or written.

Offline building:

    python3 scripts/build_infrastructure_followup_package.py SPEC.json OUT.zip

This is not authority to submit. Establish the owner's separate infrastructure request, pin
current private history and original parent claim, review wording, then apply normal source,
independent exact-head review, CI/native, expiry and VPN gates. Keep both receipts separately
and archive the infrastructure case under private `requests/`, never replace the vehicle case.
