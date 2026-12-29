#!/bin/bash
# Use CARenderer on a private Metal texture. Only the parser of the demo runs.
set -eu
cd "$(dirname "$0")/../.."
out=build/admit/B
test -f build/tile/libscroll.a || { echo "Run ./surface/tile/build.sh first." >&2; exit 2; }
./surface/relay/application.sh
mkdir -p "$out"
cp build/relay/short/{Glide,Relay,Arrival,Events,Layer,DMFinish}.h "$out/"
cp build/relay/scroll.metallib "$out/"
patch -s -o "$out/base.m" surface/center/bench.m < surface/relay/bench.patch
patch -s -o "$out/bench.m" "$out/base.m" < surface/relay/paired/bench.patch
patch -s -o "$out/gpu.m" surface/arrival/client.m < surface/arrival/admission/read.patch
xcrun clang -std=gnu11 -O3 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=26.0 \
  -I"$out" -Isurface/relay -Ibuild/tile -Isrc -Isurface/tile -Isurface/composition -Isurface/bands -Isurface/center \
  -framework CoreText -framework AppKit -framework Metal -framework QuartzCore -framework IOSurface \
  build/tile/Renderer.m src/Pack.c build/tile/Metal4.m build/tile/libscroll.a \
  "$out/gpu.m" -o "$out/check-images"
