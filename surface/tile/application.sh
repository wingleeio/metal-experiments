#!/bin/sh
# Build only. A live session requires the explicit option on Smooth.command.
set -eu
cd "$(dirname "$0")/../.."
./surface/tile/build.sh
out=build/tile
xcrun clang -O3 -fobjc-arc -std=gnu11 -Wall -Wextra -Werror -mmacosx-version-min=26.0 -DTILE_KERNEL=1 \
  -I"$out" -Isrc -Isurface/tile -framework CoreText -framework AppKit -framework CoreGraphics -framework Metal \
  -framework QuartzCore -framework IOSurface src/main.m src/Pack.c src/Counters.m "$out/Renderer.m" \
  "$out/Metal4.m" "$out/libscroll.a" -o "$out/scroll"
