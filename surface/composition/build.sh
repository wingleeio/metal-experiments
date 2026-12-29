#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
test -f build/tile/libscroll.a
out=build/composition
mkdir -p "$out"
cp build/tile/scroll.metallib "$out"
xcrun clang -O3 -std=gnu11 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=26.0 \
  -Ibuild/tile -Isrc -Isurface/tile -framework CoreText -framework AppKit -framework Metal -framework QuartzCore -framework IOSurface \
  surface/composition/host.m build/tile/Renderer.m src/Pack.c build/tile/Metal4.m build/tile/libscroll.a -o "$out/test"
