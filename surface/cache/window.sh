#!/bin/sh
# Reuse the verified offscreen kernels in the standard windowed benchmark.
set -eu
cd "$(dirname "$0")/../.."
mkdir -p build/full
patch -s -o build/full/main.m src/main.m <surface/cache/window.patch
cp build/scroll.metallib build/cache.metallib build/full/
xcrun clang -O3 -fobjc-arc -std=gnu11 -Wall -Wextra -Werror -mmacosx-version-min=14.0 \
    -Ibuild -Isrc -Isurface/cache -framework CoreText -framework AppKit -framework CoreGraphics -framework Metal \
    -framework QuartzCore -framework IOSurface build/full/main.m src/Pack.c src/Counters.m \
    src/Renderer.m src/Metal4.m build/libscroll.a -o build/full/scroll
