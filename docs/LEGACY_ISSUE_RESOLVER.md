# Legacy issue resolution and send boundary

Stacked on the identity and durable-reservation proposals. This slice is inactive.
It does not replace import guards, migrate the Room database or enable live reuse.

`LegacyIssueResolver` consumes every primary/secondary legacy alias with its draft
manifest digest and optional municipal journal digest. A different real plate is
separate from the old logical issue, even with identical evidence. An old record
for the same identity holds, with or without a complete receipt. A current draft
without a journal is not a prior effect. Unknown relevant/unscoped records refuse.
A legacy nonparking record with no persistent issue ID refuses; the resolver never
invents a new ID to erase the old hold. Snapshot digests bind all supplied records.
Completeness/authenticity of the supplied history remains the adapter's job.

`IssueSubmissionBoundary` returns a structured Warning before any reservation or
transport, requires an acknowledgment bound to exact photo, issue, manifest and
history snapshot, then checks review/history immediately before and after a durable
create-only hold. Any failure keeps the hold. A second call never reaches transport.

Actual local JVM tests: 16 pass, including the five existing identity tests, seven
legacy resolver tests and four boundary tests. Tests use synthetic data only.

Remaining activation work: authenticated complete native/CI history adapters,
key provisioning with legacy custody and no reset, generated and device-qualified
Room migration, persisted nonparking issue IDs, translated Warning UI, exact final
send wiring and independent review plus required CI/native qualification. This is
not a claim that the user's end-to-end feature is delivered.
