#!/bin/bash
set -eu
cd "$(dirname "$0")"
test "$(uname -m)" = arm64
shasum -a 256 -c --quiet KIT.sha256
out=build/paired
src=surface/relay
shape=surface/arrival/narrow
mkdir -p "$out"
patch -s -o "$out/base.m" surface/center/bench.m <"$src/bench.patch"
patch -s -o "$out/prior.m" "$out/base.m" <"$src/paired/bench.patch"
patch -s -o "$out/bench.m" "$out/prior.m" <"$shape/bench.patch"
patch -s -o "$out/client.m" surface/arrival/client.m <"$shape/client.patch"
patch -s -o "$out/Relay.h" "$src/Relay.h" <"$src/paired/overlap.patch"
cp "$src/Layer.h" build/tile/scroll.metallib "$shape/Narrow.h" "$out/"
xcrun clang -std=gnu11 -O3 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=26.0 \
  -I"$out" -I"$src" -Ibuild/tile -Isrc -Isurface/tile -Isurface/composition -Isurface/bands -Isurface/center \
  -Isurface/arrival -framework CoreText -framework AppKit -framework Metal -framework QuartzCore -framework IOSurface \
  "$out/client.m" build/tile/Renderer.m src/Pack.c build/tile/Metal4.m build/tile/libscroll.a -o "$out/test"
exec /usr/bin/python3 -B scan.py "$@"
