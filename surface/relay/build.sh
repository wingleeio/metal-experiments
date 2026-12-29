#!/bin/bash
set -eu
cd "$(dirname "$0")/../.."
out=build/relay
test -e build/tile/libscroll.a
mkdir -p "$out"
patch -s -o "$out/bench.m" surface/center/bench.m <surface/relay/bench.patch
cp build/tile/scroll.metallib "$out/"
xcrun clang -std=gnu11 -O3 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=26.0 \
  -Isurface/relay -Ibuild/tile -Isrc -Isurface/tile -Isurface/composition -Isurface/bands -Isurface/center \
  -framework CoreText -framework AppKit -framework Metal -framework QuartzCore -framework IOSurface \
  "$out/bench.m" build/tile/Renderer.m src/Pack.c build/tile/Metal4.m build/tile/libscroll.a -o "$out/test"
