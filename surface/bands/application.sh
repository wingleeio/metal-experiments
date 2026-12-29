#!/bin/sh
# Compile the isolated-session launcher. Configuration tests return before NSApplication.
set -eu
cd "$(dirname "$0")/../.."
out=build/bands
test -f build/tile/libscroll.a
mkdir -p "$out"
patch -s -o "$out/main.m" src/main.m <surface/bands/app.patch
cp build/tile/scroll.metallib "$out"
xcrun clang -O3 -fobjc-arc -std=gnu11 -Wall -Wextra -Werror -mmacosx-version-min=26.0 \
  -Ibuild/tile -Isrc -Isurface/tile -Isurface/bands -Isurface/center -framework CoreText -framework AppKit \
  -framework CoreGraphics -framework Metal -framework QuartzCore -framework IOSurface \
  "$out/main.m" src/Pack.c src/Counters.m build/tile/Renderer.m build/tile/Metal4.m \
  build/tile/libscroll.a -o "$out/scroll"
set -- --check-config --driver surface --mode glide-map --input wheel --filter taper --confirm-first
test "$("$out/scroll" "$@" --bands 4 --cards --width 1531 --height 961)" = "1531 961 4 0"
test "$("$out/scroll" "$@" --bands 2)" = "1440 900 2 0"
test "$("$out/scroll" "$@" --bands 0)" = "1440 900 0 0"
test "$("$out/scroll" "$@" --bands 4 --center)" = "1440 900 4 1"
test "$("$out/scroll" "$@" --bands 2 --center)" = "1440 900 2 1"
for bad in '--bands 0 --center' '--bands 3' '--driver split' '--filter finish' '--metal4' '--document worker'; do
    # These are fixed individual test arguments from the loop above.
    result=0
    "$out/scroll" "$@" $bad >/dev/null 2>&1 || result=$?
    test "$result" = 2
done
