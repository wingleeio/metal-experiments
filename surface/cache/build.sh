#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
if [ "$#" -eq 0 ]; then
    xcrun metal -std=metal3.0 -O3 -o build/cache.metallib surface/cache/kernels.metal
else
    test "$#" = 1 && test "$1" = --link
fi
xcrun clang -O3 -fobjc-arc -std=gnu11 -Wall -Wextra -Werror -mmacosx-version-min=14.0 \
    -Ibuild -Isrc -framework CoreText -framework AppKit -framework Metal -framework QuartzCore \
    surface/cache/main.m src/Pack.c src/Renderer.m src/Metal4.m build/libscroll.a -o build/cache
