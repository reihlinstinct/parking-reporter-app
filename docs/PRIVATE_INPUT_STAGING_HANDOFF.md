# Single private input staging, offline handoff only

Refs #560. This document prepares the acceptance record. It contains no ciphertext,
private locator, identity, contact information, photo, credential or data key.
No private source was retrieved. No data update or live staging is claimed.

## Approved approach, exact object still unresolved

On 2026-11-21 the owner selected the recommended approach in the private
conversation: one exact encrypted input with its matching pin, only after the
source owner privately verifies it. This approves the approach, not an
unidentified incident, destination or package. No private object or recipient
was supplied by that decision. Preparation can continue; actual private access
and transfer wait for the exact object and audience to be grounded.

## Separate preparation from execution

The issue requests a single ciphertext update and explicitly separates dispatch.
Its historical approval language is context, not fresh authority to fetch,
decrypt, publish or submit any report. The current work is limited to this
public, non-identifying preparation document. No environment or workflow changes
are included.

The repository documents multiple historical input mechanisms. The legacy
encrypted-bundle workflow was retired on 2026-12-15. Its historical public
publication contract no longer applies to future live inputs. The files were
removed from the current tree, not from Git history. This change neither
supplies a new private-binding implementation nor changes key custody. The older
private-photo reference route is described in `LIVE_PRIVATE_PHOTO_STAGING.md`.
Do not assume that either document proves the current active route. Before an
actual update, re-read the owning workflow and source at its exact approved
head, identify which input contract it consumes and stop on any disagreement.
No fallback from a failed current bundle to a historical fixture is permitted.

## Private handoff record, to be completed outside the public repository

Record only in an authorized private destination:

- The approved incident and immutable source identity, and who owns the handoff.
- Exact input contract and source head, not a guessed or expired workflow route.
- Ciphertext byte length and hash, plus privately verified inner content hashes.
- Exact approved text, original-photo identity and outgoing derivative approval
  if that route consumes one. Do not substitute a thumbnail or a new incident.
- Current accepted/unknown history and sole-writer reservation status.
- Authorized audience, transfer route, temporary-file cleanup and key custody.

The selected future-private identifier boundary in issue #651 takes precedence
for real inputs. No public ciphertext or binding-pin update is planned under
this checklist, and no field-specific publication exception is granted. Real
ciphertext, its binding digests and incident association stay in the authorized
private handoff. The data update and pin staging wait for #651's separately
reviewed private-binding implementation, preserving exact immutable input
checks before decryption or effects. Missing implementation is a blocker, not
permission to publish a pin, use mutable input or fall back to an older route.

Ciphertext and its matching pin must remain paired in one reviewed private
update under that future contract. No public issue, PR, review or artifact may
collect the private record, real pin, key, plaintext or private locator.

## Offline acceptance before any data update

- [ ] Fresh owner evidence identifies the exact incident and permitted transfer.
- [ ] #651 private-binding implementation reviewed and available; no real data
      update or pin staging before that dependency is satisfied.
- [ ] Active source contract verified, without changing the protected settings.
- [ ] Authorized source owner prepares ciphertext and verifies the exact inner
      inventory, bounds and hashes under that contract.
- [ ] Recipient verifies the ciphertext length and pin before any decryption.
- [ ] Synthetic refusal tests cover corruption, mismatched pin, extra/archive
      traversal entries and absent input, without using real incident material.
- [ ] Plaintext staging is cleaned up on success and failure; retained evidence
      is restricted and encrypted according to the approved route.
- [ ] A later private data update records exact ciphertext bytes, matching pin
      and restricted validation evidence together, with normal review and checks.
      Public progress reports contain no real binding digest or incident mapping.

## Still blocked and explicitly not done

Actual private access, ciphertext preparation/transfer, pin update, credential
handling and private verification are not performed by this document. Numeric
topic support and the selected engine's current acceptance must be verified
before any separate live request. A merged preparation or data PR does not
approve dispatch. Unknown outcomes remain held for reconciliation, never retry.
Issue #560 remains open until the actual authorized data update and its evidence
are complete. Filing and activation remain separate owner decisions.
