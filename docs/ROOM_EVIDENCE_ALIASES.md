# Evidence aliases, Room v3

This migration separates evidence ownership from logical issue identity. It preserves
all existing report rows and secondary-photo rows, including draft bytes, revisions,
review digests and original paths. Municipal journal files are not touched.

The original import methods remain conservative and reject an original already
present in any primary or secondary alias. An explicit new `reserveReusableDraft`
method can create a second draft referencing the same evidence. It does not send,
acknowledge a Warning, invent a plate or alter a logical issue hold. There are no
production callers of this method in this slice. Send-boundary and translated UI
integration remain mandatory before activation.

The migration drops only the old unique photo index, recreates it non-unique and
rebuilds secondary aliases with a composite `(originalSha256, stableId)` primary
key. Each stable report ID stays unique. The existing 1-to-2 migration remains
unchanged and chains into 2-to-3.

Local validation executed the exact SQL on SQLite with synthetic v2 primary and
secondary rows, verified byte-for-byte preservation and insertion of new aliases.
This is not actual Room validation. Added instrumented v2 upgrade and explicit-draft
alias tests require the real Android build/device qualification before merging.
The Room compiler generates v3's schema during that build; no hand-written schema
identity hash is offered as evidence.
