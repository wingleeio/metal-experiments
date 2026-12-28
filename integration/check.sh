#!/bin/sh
# Apply to a private export and run the existing and additional Metal checks.
set -eu
BASE=$(CDPATH='' cd "$(dirname "$0")" && pwd)
REPO="${DREAM_REPO:-$BASE/../../dream}"
DREAM="${DREAM:-$REPO/target/fastrel/dream}"
case "$DREAM" in /*) ;; *) DREAM="$PWD/$DREAM" ;; esac
REVISION=66457e52b34f993566084e484c36c31e7373ca37
WORK=$(mktemp -d "${TMPDIR:-/tmp}/dream-slot-check.XXXXXXXX")
trap 'rm -rf "$WORK"' EXIT
git -C "$REPO" archive "$REVISION" dream.toml packages tests/foreign/macos tests/foreign/dream.assume | tar -xf - -C "$WORK"
cd "$WORK"
mkdir -p apps examples
git apply --check "$BASE/dream-slot-admission.patch"
git apply "$BASE/dream-slot-admission.patch"
export DREAM_PACKAGES="$WORK/packages"
"$DREAM" fmt --check packages/gpu/src/gpu/metal.dream tests/foreign/macos/slot_admission.dream
"$DREAM" check packages/gpu
for name in slot_admission metal; do
    "$DREAM" build -O "tests/foreign/macos/$name.dream" -o "$WORK/$name"
    "$WORK/$name" > "$WORK/$name.txt"
    diff -u "tests/foreign/macos/$name.expect" "$WORK/$name.txt"
    printf '%s passed\n' "$name"
done
