#!/bin/sh
set -eu
cd "$(dirname "$0")"
DREAM="${DREAM:-../dream/target/fastrel/dream}"
if ! test -x "$DREAM"; then echo "Set DREAM to a built zeronsh/dream compiler. See README.md." >&2; exit 1; fi
OUT="${OUT:-build}"
mkdir -p "$OUT"
"$DREAM" build -O src/scroll.dream -o "$OUT/libscroll.a"
xcrun metal -std=metal3.0 -O3 -o "$OUT/scroll.metallib" src/scroll.metal
xcrun clang -Wall -Wextra -Werror -std=gnu11 -O3 -fobjc-arc -mmacosx-version-min=14.0 \
  -I"$OUT" -Isrc -framework CoreText -framework AppKit -framework CoreGraphics -framework Metal -framework QuartzCore -framework IOSurface \
  src/main.m src/Pack.c src/Counters.m src/Renderer.m src/Metal4.m "$OUT/libscroll.a" -o "$OUT/scroll"
