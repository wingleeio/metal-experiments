#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
out=build/center
test -f build/tile/libscroll.a
mkdir -p "$out"
cp build/tile/scroll.metallib "$out"
xcrun clang -O3 -std=gnu11 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=26.0 \
    -Ibuild/tile -Isrc -Isurface/tile -Isurface/composition -Isurface/bands \
    -framework CoreText -framework AppKit -framework Metal -framework QuartzCore -framework IOSurface \
    surface/center/bench.m build/tile/Renderer.m src/Pack.c build/tile/Metal4.m build/tile/libscroll.a -o "$out/test"

