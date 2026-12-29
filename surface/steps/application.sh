#!/bin/sh
# Build and check only the worker. Never open a display during these checks.
set -eu
cd "$(dirname "$0")/../.."
out=build/steps
test -f build/libscroll.a
mkdir -p "$out"
patch -s -o "$out/main.m" src/main.m <surface/steps/app.patch
cp build/scroll.metallib "$out"
xcrun clang -O3 -fobjc-arc -std=gnu11 -Wall -Wextra -Werror -mmacosx-version-min=14.0 \
  -Ibuild -Isrc -Isurface/steps -framework CoreText -framework AppKit \
  -framework CoreGraphics -framework Metal -framework QuartzCore -framework IOSurface \
  "$out/main.m" src/Pack.c src/Counters.m src/Renderer.m src/Metal4.m \
  build/libscroll.a -o "$out/scroll"
set -- --check-config --driver demand --mode glide-map --input wheel --filter extend \
       --submit-on-worker --retry-final --cadence --confirm-first
test "$("$out/scroll" "$@" --drawables 2 --metal4 --reuse-first --cards --width 1531 --height 961)" = "1531 961 2"
test "$("$out/scroll" "$@" --drawables 3)" = "1440 900 3"
for bad in '--driver split' '--hz 60' '--filter taper' '--filter settle' '--document worker'; do
    result=0
    "$out/scroll" "$@" $bad >/dev/null 2>&1 || result=$?
    test "$result" = 2
done
