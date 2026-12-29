#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
test -f build/original/main.m
out=build/precise
mkdir -p "$out"
patch -s -o "$out/main.m" build/original/main.m <surface/original/precise.patch
cp build/tile/scroll.metallib "$out"
xcrun clang -O3 -std=gnu11 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=26.0 \
  -Ibuild/tile -Isrc -Isurface/tile -Isurface/original -framework CoreText -framework AppKit -framework Metal -framework QuartzCore \
  "$out/main.m" build/tile/Renderer.m src/Pack.c build/tile/Metal4.m build/tile/libscroll.a -o "$out/test"
