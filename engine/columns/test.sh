#!/bin/bash
set -eu
cd "$(dirname "$0")/../.."
out=build/engine
mkdir -p "$out"
test -e build/libscroll.a || { echo 'Run ./build.sh first.' >&2; exit 2; }
xcrun metal -std=metal3.0 -Iengine -O3 -o "$out/Columns.metallib" engine/columns/DMColumns.metal
flags=(-std=gnu11 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=14.0 -Ibuild -Iengine
       -framework Foundation -framework Metal -framework AppKit -framework CoreText -framework QuartzCore
       -framework IOSurface engine/columns/check.m engine/columns/DMColumns.m engine/DMScroll.m build/libscroll.a)
xcrun clang -O3 "${flags[@]}" -o "$out/columns"
MTL_DEBUG_LAYER=1 "$out/columns" "$out/Columns.metallib"
if [ "${1-}" = --sanitize ];then
    xcrun clang -O1 -g -fno-omit-frame-pointer -fsanitize=address,undefined "${flags[@]}" -o "$out/columns-asan"
    MTL_DEBUG_LAYER=0 "$out/columns-asan" "$out/Columns.metallib"
fi
