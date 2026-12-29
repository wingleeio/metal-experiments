#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
out=build/bands
test -f build/tile/libscroll.a
mkdir -p "$out"
patch -s -o "$out/host.m" surface/composition/host.m <surface/bands/host.patch
cp build/tile/scroll.metallib "$out"
xcrun clang -O3 -std=gnu11 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=26.0 \
    -Ibuild/tile -Isrc -Isurface/tile -Isurface/composition -Isurface/bands \
    -framework CoreText -framework AppKit -framework Metal -framework QuartzCore -framework IOSurface \
    "$out/host.m" build/tile/Renderer.m src/Pack.c build/tile/Metal4.m build/tile/libscroll.a -o "$out/test"

