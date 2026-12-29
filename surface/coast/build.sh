#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
test -f build/libscroll.a
xcrun clang -Wall -Wextra -Werror -std=gnu11 -O3 -fobjc-arc -mmacosx-version-min=26.0 \
  -Ibuild -Isrc -framework CoreText -framework AppKit -framework Metal -framework IOSurface -framework QuartzCore \
  surface/coast/pixels.m src/Pack.c src/Renderer.m src/Metal4.m build/libscroll.a -o build/coast-images
