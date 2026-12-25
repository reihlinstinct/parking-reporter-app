#!/bin/sh
set -eu
# The OCR model is deliberately not tracked: .gitignore keeps the 4 MB binary out of the
# repository, so every workflow that prepares the wrapper fetches it once per run from
# raw.githubusercontent.com. The URL is pinned to a commit and the digest is checked, so a
# download is only ever accepted if it is the exact expected file.
#
# Main went red on 2026-12-25 because that single fetch returned HTTP 503 once (curl exit 22)
# and the step failed with nothing to retry. These retries cover the transient case; the
# digest still decides whether the bytes are the right ones.
url=https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/eng.traineddata
sha=7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2
mkdir -p app/src/main/assets/tessdata
file=app/src/main/assets/tessdata/eng.traineddata
if [ ! -f "$file" ]; then
  if ! curl --fail --location --proto '=https' --tlsv1.2 \
      --retry 6 --retry-delay 2 --retry-max-time 180 --retry-all-errors \
      --connect-timeout 15 --max-time 45 \
      "$url" -o "$file"; then
    rm -f "$file"
    echo "prepare_ocr_model: could not download $url after retries" >&2
    exit 1
  fi
fi
# A bad cache entry must not prevent a fresh fetch on the next run.
actual=$(sha256sum < "$file")
actual=${actual%% *}
if [ "$actual" != "$sha" ]; then
  printf 'prepare_ocr_model: SHA-256 mismatch for %s (expected %s, got %s)\n' "$file" "$sha" "$actual" >&2
  rm -f "$file"
  exit 1
fi
