#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
test -f build/compact/scroll.metallib
xcrun clang -O3 -std=gnu11 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=26.0 \
  -Ibuild -Isrc -Isurface/compact -framework CoreText -framework AppKit -framework Metal -framework QuartzCore \
  surface/compact/load.m build/compact/Renderer.m src/Pack.c src/Metal4.m build/libscroll.a -o build/compact/load
