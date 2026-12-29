#!/bin/bash
set -eu
cd "$(dirname "$0")/../.."
out=build/tile
test -f "$out/scroll.metallib"
patch -s -o "$out/paired.m" "$out/load.m" <surface/tile/load-pair.patch
xcrun clang -O3 -std=gnu11 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=26.0 \
    -I"$out" -Isrc -Isurface/tile -framework CoreText -framework AppKit -framework Metal -framework QuartzCore \
    "$out/paired.m" "$out/Renderer.m" src/Pack.c "$out/Metal4.m" "$out/libscroll.a" -o "$out/paired"
