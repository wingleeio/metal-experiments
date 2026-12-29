#!/bin/bash
# Check the prefix-only forecast against both delivered inputs and artificial cancellations.
set -eu
cd "$(dirname "$0")/../.."
mkdir -p build
out=$(mktemp -d build/advance.XXXXXXXX)
trap 'rm -rf "$out"' EXIT
python3 -B engine/finish/build.py "$out/test" bounded
python3 -B - "$out" <<'PY'
import sys
from pathlib import Path
from engine.batch.package import files
f=files()
for label in ("normal","stress"):
    name=label+".tape"
    (Path(sys.argv[1])/name).write_bytes(f["batch/"+name])
PY
flags=(-std=c11 -Wall -Wextra -Werror -I"$out/test" engine/batch/forecast.c)
cc -O3 "${flags[@]}" -o "$out/look"
"$out/look" <"$out/normal.tape" >"$out/normal"
"$out/look" <"$out/stress.tape" >"$out/stress"
cmp "$out/normal" "$out/stress"
awk '$2>0{a++} $3>0{b++} END{if (NR!=1765 || a<b || b<1) exit 1;print NR,"dates checked,",a,"first offers,",b,"second offers"}' "$out/normal"
if test "${1-}" = --sanitize; then
    cc -O1 -g -fno-omit-frame-pointer -fsanitize=address,undefined "${flags[@]}" -o "$out/checked"
    "$out/checked" <"$out/normal.tape" >"$out/asan"
    cmp "$out/normal" "$out/asan"
fi
