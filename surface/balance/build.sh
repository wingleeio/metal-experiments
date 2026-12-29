#!/bin/bash
set -eu
cd "$(dirname "$0")/../.."
out=build/balance
test -e build/tile/libscroll.a
mkdir -p "$out"
patch -s -o "$out/base.m" surface/center/bench.m <surface/relay/bench.patch
patch -s -o "$out/bench.m" "$out/base.m" <surface/relay/paired/bench.patch
patch -s -o "$out/Relay.h" surface/relay/Relay.h <surface/relay/paired/overlap.patch
patch -s -o "$out/client.m" surface/switch/client.m <surface/balance/client.patch
cp surface/relay/Layer.h "$out/"
patch -s -o "$out/meter.m" lab/energy.m <surface/switch/meter.patch
cp build/tile/scroll.metallib "$out/"
xcrun clang -std=gnu11 -O3 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=26.0 \
  -I"$out" -Isurface/relay -Ibuild/tile -Isrc -Isurface/tile -Isurface/composition -Isurface/bands -Isurface/center \
  -framework CoreText -framework AppKit -framework Metal -framework QuartzCore -framework IOSurface \
  "$out/client.m" build/tile/Renderer.m src/Pack.c build/tile/Metal4.m build/tile/libscroll.a -o "$out/client"
xcrun clang -std=gnu11 -O2 -Wall -Wextra -Werror -fobjc-arc "$out/meter.m" -framework Foundation \
  -framework QuartzCore -o "$out/meter"
