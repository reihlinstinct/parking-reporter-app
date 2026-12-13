# Release checklist

No app release is authorized by this checklist. Each gate needs recorded evidence and owner approval where applicable.

- [ ] M0 mobile connectivity verified with login-only diagnostic and redacted result; no contact/case/photo writes.
- [ ] Reproducible pinned Android build, unit tests and emulator/e2e checks passing.
- [ ] M1-M4 acceptance criteria met, including offline helper parity and manual fallback.
- [ ] Credential provisioning resolved. No shared municipal key in APK/source; signing material handled outside Git.
- [ ] Keystore/encryption, backup exclusions, logs, FLAG_SECURE and lost-device threat model tested on target devices.
- [ ] Approved M5 report proven with receipt, crash/timeout reconciliation and duplicate blocking. Existing pipeline fallback retained until proven.
- [ ] MIT source license is included. Check dependency/model licenses and redistribution terms before distribution.
- [ ] Play privacy policy, data-safety declaration, permissions, supported devices and release signing reviewed against actual behavior.
- [ ] Versioning, supported versions, vulnerability intake and release notes defined.
- [ ] Optional M6 separately opted into; full-image masking review and platform permissions/page-role behavior verified, no unapproved social posts.
- [ ] Main branch PR/check protection enabled if the account plan supports it; any limitation recorded.

## Offline native-library alignment precheck (#84)

Run `python3 scripts/check_native_alignment.py path/to/release.apk` against the
actual release artifact. It checks every packaged native library's ELF PT_LOAD
alignment and address/file-offset congruence for 16KiB pages, handling ELF32/64
and both byte orders. Malformed/truncated libraries fail closed.

This does not replace Android SDK `zipalign -c -P 16 -v 4`, release signing
verification, target SDK policy verification or an actual target-device run.
No libraries reports zero, not proof of compatibility. Debug APK inspection is
not release-artifact acceptance. Existing APKs are never modified by the tool.

## GitHub source release procedure

This does not publish an APK, update Play, move `Stable`, or file a report.
The read-only candidate workflow runs on trusted `main` and uses the existing
release triggers. Its artifact is a proposal, not a release approval.

1. In a freshly updated checkout of `main`, run
   `python3 scripts/verify_release_candidate.py path/to/artifact`. It checks
   the source SHA, the latest reachable baseline tag and the commit it resolves
   to, both checksums, and that the version tag does not already exist locally.
   Refresh remote tags before running it; this command uses local refs only.
   Discard and recompute stale candidates. Inspect the two-file patch and
   bilingual notes for details that should not become public.
2. Check live open release-bump PRs before opening or replacing one. Use the
   tuple `(source_sha, baseline_commit, version_tag)` as the candidate identity:
   reuse an existing PR for that identity and keep at most one open bump PR per
   version. A superseded candidate may be replaced only through the normal PR
   process. Open the signed PR through a qualified fork, without a `release`
   label; require independent review and all required checks. Before merging,
   refresh main and tags, rerun the verifier, confirm the exact reviewed head
   and recheck live open bump PRs. Repo concurrency serializes workflow runs
   but does not deduplicate them; a read-only workflow cannot reserve a PR.
3. After the normal merge, separately authorize publication. Confirm the exact
   landed commit contains the reviewed version, code and CHANGELOG. If the tag
   does not exist, create it on that exact commit through the normal authorized
   GitHub publishing route. Never retarget a tag, and never publish if a
   preexisting tag points elsewhere. Create the GitHub Release from the verified
   tag with the reviewed bilingual notes. On interruption, read back the tag
   and release separately; if the tag is correct and publication is missing,
   only publication remains.

A scheduled candidate can recur while an earlier one is in review. Once the
tracked version differs from the reachable tag, preparation stops pending
verification of publication. Handle one version at a time. This procedure does not automate branch
creation or release publication, or change any permissions or repository rules.
