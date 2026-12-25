# Preserve duplicate-report holds across submission paths

The existing batch controller records an original before external create. A route-local receipt from another path cannot protect a later batch. Duplicate admission must use the received source bytes, before resize or metadata removal, regardless of the outgoing photo name or rendition.

Use the normal tracked writer. A fallback that only writes a local receipt is not safe to run. Do not enable a separate writer until it can do all of the following in the same sole-writer fence as the normal controller:

1. Validate its exact approval and read both current shared history snapshots. Check all original and outgoing identities against that history. Unavailable or stale history means stop before external create.
2. While still holding the fence, reserve each original in the shared private history before the first external create attempt. `shared_original_hold.original_hold` gives the private path and payload. Use a create-only write on the exact checked history head, then verify the committed hold. An unknown write outcome is not permission to proceed.
3. Keep the fence through the effect and receipt persistence. Keep the no-replay hold whether the outcome is successful, pending, or unknown. The hold is not a receipt and does not authorize a retry. Keep actual evidence and any later confirmed public number separate.

The normal and issue-aware batch readers treat these holds as unconditional no-replay markers. An unreadable or malformed marker blocks admission; a marker cannot be converted into evidence-only reuse or become an approval. Existing claim-release semantics are unchanged and do not release these markers.

Reconcile route-local historical receipts into the private history before admitting submissions through an affected path again. Backfill must use verified original hashes and confirmed or uncertain intake evidence. Do not derive a hold from a guess about an email, move or overwrite a prior claim, or create or cancel any municipal case during backfill. If an earlier writer was not covered by the common fence, do not claim its history is complete. A phone or third-party client outside that fence is not covered by this guarantee.
