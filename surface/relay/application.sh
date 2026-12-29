#!/bin/bash
# Build the opt-in host and exercise argument parsing only. No display.
set -eu
cd "$(dirname "$0")/../.."
out=build/relay
test -e build/tile/libscroll.a
mkdir -p "$out/owner"
patch -s -o "$out/owner/Relay.h" surface/relay/Relay.h <surface/relay/paired/overlap.patch
cp surface/relay/Layer.h "$out/owner/"
if ! cmp -s build/tile/scroll.metallib "$out/scroll.metallib"; then
  cp build/tile/scroll.metallib "$out/"
fi
xcrun clang -std=gnu11 -O3 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=26.0 \
  -I"$out/owner" -Isurface/arrival/narrow -Isurface/center -Isurface/bands -Isurface/arrival -Isurface/relay -Ibuild/tile -Isrc -Isurface/tile \
  -framework CoreText -framework AppKit -framework Metal -framework QuartzCore -framework IOSurface \
  surface/relay/demo.m build/tile/Renderer.m src/Pack.c build/tile/Metal4.m build/tile/libscroll.a -o "$out/demo"
test "$("$out/demo" --check-config)" = '1 1 0 32 8 1531 961 0'
test "$("$out/demo" --check-config --list --manual --screen 1)" = '0 0 1 32 8 1440 900 0'
test "$("$out/demo" --check-config --on-input --cards)" = '1 1 0 32 8 1531 961 1'
test "$("$out/demo" --check-config --on-input --compact-page)" = '1 1 0 32 8 1531 961 1 compact'
test "$("$out/demo" --check-config --compact-page --list)" = '1 0 0 32 8 1440 900 0'
for bad in '--hz 60' '--bench' '--screen' '--screen -1' '--screen 1b' '--screen 4294967296' '--live'; do
    result=0
    "$out/demo" --check-config $bad >/dev/null 2>&1 || result=$?
    test "$result" = 2
done
