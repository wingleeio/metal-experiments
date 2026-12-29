#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
xcrun clang -Wall -Wextra -Werror -std=gnu11 -O3 -fobjc-arc -mmacosx-version-min=14.0 \
    -Ibuild -Isrc -framework CoreText -framework AppKit -framework Metal -framework IOSurface -framework QuartzCore \
    surface/pixels.m src/Pack.c src/Renderer.m src/Metal4.m build/libscroll.a -o build/surface-check
MTL_DEBUG_LAYER=1 build/surface-check <floor/stop-offsets.txt
