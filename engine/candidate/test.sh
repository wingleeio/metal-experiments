#!/bin/bash
set -eu
cd "$(dirname "$0")/../.."
out=build/engine
mkdir -p "$out"
test -e build/libscroll.a || { echo 'Run ./build.sh first.' >&2; exit 2; }
xcrun metal -std=metal3.0 -Iengine -Iengine/views -O3 -o "$out/Filter.metallib" engine/candidate/All.metal
flags=(-std=gnu11 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=14.0 -Ibuild -Iengine -Iengine/views
       -framework Foundation -framework Metal -framework AppKit -framework CoreText -framework QuartzCore
       -framework IOSurface engine/candidate/check.m engine/candidate/DMFilter.m engine/views/DMViews.m engine/DMScroll.m build/libscroll.a)
xcrun clang -O3 "${flags[@]}" -o "$out/filter"
MTL_DEBUG_LAYER=1 "$out/filter" "$out/Filter.metallib"
if [ "${1-}" = --sanitize ];then
    xcrun clang -O1 -g -fno-omit-frame-pointer -fsanitize=address,undefined "${flags[@]}" -o "$out/filter-asan"
    MTL_DEBUG_LAYER=0 "$out/filter-asan" "$out/Filter.metallib"
fi
