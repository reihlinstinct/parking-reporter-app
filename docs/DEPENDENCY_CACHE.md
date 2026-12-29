# Android dependency-only cache

The Android build, emulator matrix and weekly display jobs share the v2 modules-2 cache identity. Only a successful push on main publishes. PRs and matrix jobs only read. The existing 768 MiB and symlink checks still bound publication.

The exact identity includes repository/plugin configuration, Gradle properties, all files under gradle/ (including wrapper JAR and properties), and app/build.gradle.kts. Only the two literal versionCode/versionName values are replaced with fixed markers. Missing, duplicate or nonliteral declarations refuse before restore rather than guessing. All other app configuration changes change the exact identity.

A compatible restore prefix fixes OS, architecture, v2 schema, repository/plugin configuration, Gradle properties and all gradle/ files. App dependency edits may reuse previously downloaded artifacts within that boundary, but Gradle still resolves the current build normally and fetches missing artifacts. No offline mode, no cached outputs or verification bypass. A cache hit is an optimization, never evidence that CI passed. New plugin/repository/wrapper identities deliberately start cold; v1 entries are not a broad migration fallback.

Only modules-2 is saved, excluding lock files. No installed app data, signing material, build outputs or emulator state is cached here. Cache service failure remains separate from build correctness; full required native tests and independent review still gate merges.
