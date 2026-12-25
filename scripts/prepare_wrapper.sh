#!/bin/sh
set -eu
mkdir -p gradle/wrapper
# The verified wrapper is tracked for automatic build discovery. The fallback
# supports clean source archives that omit binary files; it retries for the same
# reason the OCR model fetch does (a single transient 5xx reddened main on 2026-12-25),
# and the digest below still decides whether the bytes are the expected ones.
if [ ! -f gradle/wrapper/gradle-wrapper.jar ]; then
  if ! curl --fail --location --proto '=https' --tlsv1.2 \
      --retry 6 --retry-delay 2 --retry-max-time 120 --retry-all-errors \
      --connect-timeout 15 --max-time 120 \
      https://raw.githubusercontent.com/gradle/gradle/v9.9.0/gradle/wrapper/gradle-wrapper.jar \
      -o gradle/wrapper/gradle-wrapper.jar; then
    rm -f gradle/wrapper/gradle-wrapper.jar
    echo "prepare_wrapper: could not download the gradle wrapper jar after retries" >&2
    exit 1
  fi
fi
printf '%s  %s\n' 621008afc4f5d59357fcf06ffa644dd5aade5e091bdc363742710445f73cdaf8 gradle/wrapper/gradle-wrapper.jar | sha256sum -c -

sh scripts/prepare_ocr_model.sh
