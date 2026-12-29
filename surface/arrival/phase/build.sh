#!/bin/bash
# Private textures for the two phase clients. No window or display link.
set -eu
cd "$(dirname "$0")/../../.."
base=build/balance
test -f "$base/bench.m"
mkdir -p build/phase
for arm in P D; do
    tmp=$(mktemp -d build/phase/work.XXXXXXXX)
    trap 'rm -rf "$tmp"' EXIT
    out="$tmp/client"
    python3 -B surface/arrival/phase/prepare.py "$out" "$arm"
    cp "$base/scroll.metallib" "$base/Layer.h" "$base/bench.m" "$out/"
    xcrun clang -std=gnu11 -O3 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=26.0 \
      -I"$out" -Isurface/relay -Ibuild/tile -Isrc -Isurface/tile -Isurface/composition -Isurface/bands -Isurface/center \
      -framework CoreText -framework AppKit -framework Metal -framework QuartzCore -framework IOSurface \
      "$out/client.m" build/tile/Renderer.m src/Pack.c build/tile/Metal4.m build/tile/libscroll.a -o "$out/client"
    mkdir -p "build/phase/$arm"
    cp "$out/"* "build/phase/$arm/"
    rm -rf "$tmp"
    trap - EXIT
done
