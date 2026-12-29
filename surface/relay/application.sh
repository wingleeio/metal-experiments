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
# Build the measured R and guarded G owners from independent headers.
# Match the same patches used by the offline clients.
mkdir -p "$out/guard"
phase=surface/arrival/phase
patch -s -o "$out/guard/Relay-step.h" "$out/owner/Relay.h" <"$phase/relay.patch"
patch -s -o "$out/guard/Relay.h" "$out/guard/Relay-step.h" <"$phase/risk.patch"
patch -s -o "$out/guard/Arrival-step.h" surface/arrival/Arrival.h <"$phase/clock.patch"
patch -s -o "$out/guard/Arrival.h" "$out/guard/Arrival-step.h" <"$phase/tie.patch"
patch -s -o "$out/guard/Glide.h" src/Glide.h <"$phase/glide.patch"
cp surface/relay/Layer.h "$out/guard/"
# Use the exact same bounded owner as the timed offscreen client.
temp=$(mktemp -d "$out/finish.XXXXXXXX")
trap 'rm -rf "$temp"' EXIT
python3 -B engine/finish/build.py "$temp/owner" bounded
mkdir -p "$out/short"
cp "$temp/owner/"{Glide,Relay,Arrival,Events,DMFinish}.h "$out/short/"
cp surface/relay/Layer.h "$out/short/"
cmp "$out/short/Arrival.h" "$out/guard/Arrival.h"
for binary in demo guarded bounded; do
    headers="$out/owner"
    if [ "$binary" = guarded ]; then headers="$out/guard"; fi
    if [ "$binary" = bounded ]; then headers="$out/short"; fi
    xcrun clang -std=gnu11 -O3 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=26.0 \
  -I"$headers" -Isurface/arrival/narrow -Isurface/center -Isurface/bands -Isurface/arrival -Isurface/relay -Ibuild/tile -Isrc -Isurface/tile \
  -framework CoreText -framework AppKit -framework Metal -framework QuartzCore -framework IOSurface \
  surface/relay/demo.m build/tile/Renderer.m src/Pack.c build/tile/Metal4.m build/tile/libscroll.a -o "$out/$binary"
done
test "$("$out/bounded" --check-config --on-input --cards)" = '1 1 0 32 8 1531 961 1'
test "$("$out/bounded" --check-config --on-input --list)" = '1 0 0 32 8 1440 900 1'
test "$("$out/guarded" --check-config --on-input --cards)" = '1 1 0 32 8 1531 961 1'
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
