#!/usr/bin/env bash
# Package only the two generated public changes and the reviewed source base.
set -euo pipefail
: "${CANDIDATE_DIR:?}" "${CANDIDATE_VERSION:?}"
[[ "$CANDIDATE_VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
test -s "$CANDIDATE_DIR/notes.md"
grep -Fq "versionName = \"${CANDIDATE_VERSION}\"" app/build.gradle.kts
[[ "$(git diff --name-only HEAD)" == $'CHANGELOG.md\napp/build.gradle.kts' ]]
git diff --check HEAD
git diff --binary HEAD -- CHANGELOG.md app/build.gradle.kts > "$CANDIDATE_DIR/version.patch"
{
  printf 'source_sha=%s\n' "$(git rev-parse HEAD)"
  printf 'baseline_tag=%s\n' "$(git describe --tags --abbrev=0 --match='v[0-9]*')"
  printf 'version_tag=v%s\n' "$CANDIDATE_VERSION"
  (cd "$CANDIDATE_DIR" && sha256sum version.patch notes.md)
} > "$CANDIDATE_DIR/candidate.txt"
