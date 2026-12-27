#!/bin/sh
set -eu
mkdir -p gradle/wrapper
# The verified wrapper is tracked for automatic build discovery. The fallback
# supports clean source archives that omit binary files; it retries for the same
# reason the OCR model fetch does (a single transient 5xx reddened main on 2026-12-25),
# and the digest below still decides whether the bytes are the expected ones.
file=gradle/wrapper/gradle-wrapper.jar
sha=621008afc4f5d59357fcf06ffa644dd5aade5e091bdc363742710445f73cdaf8
if [ ! -f "$file" ]; then
  if ! curl --fail --location --proto '=https' --tlsv1.2 \
      --retry 6 --retry-delay 2 --retry-max-time 180 --retry-all-errors \
      --connect-timeout 15 --max-time 45 \
      https://raw.githubusercontent.com/gradle/gradle/v9.9.0/gradle/wrapper/gradle-wrapper.jar \
      -o "$file"; then
    rm -f "$file"
    echo "prepare_wrapper: could not download the gradle wrapper jar after retries" >&2
    exit 1
  fi
fi
# A bad cache entry must not prevent a fresh fetch on the next run.
actual=$(sha256sum < "$file")
actual=${actual%% *}
if [ "$actual" != "$sha" ]; then
  printf 'prepare_wrapper: SHA-256 mismatch for %s (expected %s, got %s)\n' "$file" "$sha" "$actual" >&2
  rm -f "$file"
  exit 1
fi

sh scripts/prepare_ocr_model.sh
