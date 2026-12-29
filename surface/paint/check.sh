#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
OUT="${OUT:-build}"
HOST="${HOST:-src}"
xcrun clang -Wall -Wextra -Werror -std=gnu11 -O3 -fobjc-arc -mmacosx-version-min=14.0 \
    -Ibuild -I"$HOST" -framework CoreText -framework AppKit -framework Metal -framework QuartzCore \
    surface/paint/pixels.m "$HOST/Pack.c" "$HOST/Renderer.m" "$HOST/Metal4.m" build/libscroll.a -o "$OUT/paint-check"
MTL_DEBUG_LAYER=1 "$OUT/paint-check"
