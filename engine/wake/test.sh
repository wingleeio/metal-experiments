#!/bin/bash
set -eu
cd "$(dirname "$0")/../.."
out=build/engine
mkdir -p "$out"
test -e build/libscroll.a || { echo 'Run ./build.sh first.' >&2; exit 2; }
xcrun metal -std=metal3.0 -O3 -o "$out/DMScroll.metallib" engine/DMScroll.metal
flags=(-std=gnu11 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=14.0 -Ibuild -Iengine
       -framework Foundation -framework Metal -framework AppKit -framework CoreText -framework QuartzCore
       -framework IOSurface engine/wake/check.m engine/wake/DMWake.m engine/DMScroll.m build/libscroll.a)
xcrun clang -O3 "${flags[@]}" -o "$out/wake"
MTL_DEBUG_LAYER=1 "$out/wake" "$out/DMScroll.metallib"
if [ "${1-}" = --sanitize ];then
    xcrun clang -O1 -g -fno-omit-frame-pointer -fsanitize=address,undefined "${flags[@]}" -o "$out/wake-asan"
    MTL_DEBUG_LAYER=0 "$out/wake-asan" "$out/DMScroll.metallib"
fi
