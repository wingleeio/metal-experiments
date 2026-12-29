#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
test -f build/tile/libscroll.a
out=build/retire
mkdir -p "$out"
patch -s -o "$out/Metal4.m" build/tile/Metal4.m <surface/retire/Metal4.m.patch
cp build/tile/scroll.metallib "$out/"
xcrun clang -O3 -std=gnu11 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=26.0 \
  -Ibuild/tile -Isrc -Isurface/tile -framework CoreText -framework AppKit -framework Metal -framework QuartzCore \
  surface/retire/timing.m build/tile/Renderer.m src/Pack.c "$out/Metal4.m" build/tile/libscroll.a -o "$out/test"
