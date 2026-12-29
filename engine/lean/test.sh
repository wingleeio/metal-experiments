#!/bin/bash
# Test the view table on independent pages with a real worker queue.
set -eu
cd "$(dirname "$0")/../.."
test -f build/libscroll.a || { echo 'Run ./build.sh first.' >&2; exit 2; }
out=$(mktemp -d build/direct-pages.XXXXXXXX)
trap 'rm -rf "$out"' EXIT
python3 -B - "$out" <<'PY'
from engine.lean.package import files
from pathlib import Path
import sys
f=files()
(Path(sys.argv[1])/"check.m").write_bytes(f["lean/check.m"])
PY
xcrun metal -std=metal3.0 -Iengine -Iengine/views -O3 -o "$out/Filter.metallib" engine/candidate/All.metal
flags=(-std=gnu11 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=14.0
 -Ibuild -Iengine -Iengine/views -Iengine/lean -Iengine/candidate
 -framework Foundation -framework Metal -framework AppKit -framework CoreText -framework QuartzCore
 -framework IOSurface "$out/check.m" engine/candidate/DMFilter.m engine/views/DMViews.m engine/DMScroll.m build/libscroll.a)
xcrun clang -O3 "${flags[@]}" -o "$out/unit"
MTL_DEBUG_LAYER=1 "$out/unit" "$out/Filter.metallib"
if [ "${1-}" = --sanitize ];then
    xcrun clang -O1 -g -fno-omit-frame-pointer -fsanitize=address,undefined "${flags[@]}" -o "$out/asan"
    MTL_DEBUG_LAYER=0 "$out/asan" "$out/Filter.metallib"
fi
