#!/bin/bash
set -eu
cd "$(dirname "$0")/../.."
out=build/engine
mkdir -p "$out"
test -e build/libscroll.a || { echo 'Run ./build.sh first.' >&2; exit 2; }
xcrun metal -std=metal3.0 -Iengine -O3 -o "$out/Views.metallib" engine/views/All.metal
flags=(-std=gnu11 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=14.0 -Ibuild -Iengine
       -framework Foundation -framework Metal -framework AppKit -framework CoreText -framework QuartzCore
       -framework IOSurface engine/views/check.m engine/views/DMViews.m engine/DMScroll.m build/libscroll.a)
xcrun clang -O3 "${flags[@]}" -o "$out/views"
MTL_DEBUG_LAYER=1 "$out/views" "$out/Views.metallib"
if [ "${1-}" = --sanitize ];then
    xcrun clang -O1 -g -fno-omit-frame-pointer -fsanitize=address,undefined "${flags[@]}" -o "$out/views-asan"
    MTL_DEBUG_LAYER=0 "$out/views-asan" "$out/Views.metallib"
fi
