# Reviewed disclosure lines

Android uses the same broad leading-character rule when detecting passport/foreign-phone disclosure lines and removing old lines during reconciliation. Detection includes whitespace and all Unicode FORMAT characters, so a hidden stale or duplicate line cannot survive beside the current disclosure.

Admission is stricter than detection. Recognized disclosure lines with leading bidi embedding, override or pop controls U+202A through U+202E are refused before login, including mixed leading whitespace/FORMAT prefixes. Normal whitespace, RLM/LRM, BOM and isolates remain accepted for comparison. The exact reviewed report text is still sent unchanged; normalization never rewrites outgoing bytes.

The number of recognized lines and their normalized set must exactly match the current profile disclosure. Stale profiles, extra or duplicate lines, trailing changes and interior format characters remain refused. Reconciliation removes recognized old/current lines and appends the canonical current disclosure; the changed text has a different review digest and needs review again. Compatibility values, disclosure wording and contact policy are unchanged.

Synthetic coordinator regressions cover passport-only, foreign-phone-only and combined profiles. They check every embedding/override control on each disclosure line, mixed prefixes, refusal before login, broad removal of stale shadow lines, harmless prefixes, unchanged submitted bytes and digest invalidation. See issues #766 and #770. This is not a live activation or municipal-contract claim.
