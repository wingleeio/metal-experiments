#!/bin/bash
set -eu
cd "$(dirname "$0")/../.."
mkdir -p build
out=$(mktemp -d build/cadence.XXXXXXXX)
trap 'rm -rf "$out"' EXIT
python3 -B - "$out" <<'PY'
from pathlib import Path
import sys
from engine.entry.build import generate
generate(Path(sys.argv[1])/"owner","carry")
PY
flags=(-Wall -Wextra -Werror -std=c11 -O3 -I"$out/owner")
if test "${1-}" = --sanitize; then
    flags+=(-g -fno-omit-frame-pointer -fsanitize=address,undefined -fno-sanitize-recover=all)
fi
for test in engine/entry/test.c surface/arrival/phase/check.c tests/arrival.c; do
    cc "${flags[@]}" "$test" -lm -o "$out/test"
    "$out/test"
done
