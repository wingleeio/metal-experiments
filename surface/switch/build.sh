#!/bin/bash
set -eu
cd "$(dirname "$0")/../.."
out=build/switch
test -e build/tile/libscroll.a
mkdir -p "$out"
patch -s -o "$out/bench.m" surface/center/bench.m <surface/replica/bench.patch
patch -s -o "$out/meter.m" lab/energy.m <surface/switch/meter.patch
cp build/tile/scroll.metallib "$out/"
xcrun clang -std=gnu11 -O3 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=26.0 \
  -I"$out" -Ibuild/tile -Isrc -Isurface/tile -Isurface/composition -Isurface/bands -Isurface/center \
  -framework CoreText -framework AppKit -framework Metal -framework QuartzCore -framework IOSurface \
  surface/switch/client.m build/tile/Renderer.m src/Pack.c build/tile/Metal4.m build/tile/libscroll.a -o "$out/client"
xcrun clang -std=gnu11 -O2 -Wall -Wextra -Werror -fobjc-arc "$out/meter.m" -framework Foundation \
  -framework QuartzCore -o "$out/meter"
