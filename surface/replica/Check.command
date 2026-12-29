#!/bin/bash
# Rebuild the local offscreen compositor. No display or app entry points.
set -eu
cd "$(dirname "$0")"
test "$(uname -m)" = arm64
shasum -a 256 -c --quiet KIT.sha256
out=build/replica
mkdir -p "$out"
patch -s -o "$out/bench.m" surface/center/bench.m <surface/replica/bench.patch
cp build/tile/scroll.metallib "$out"
xcrun clang -O3 -std=gnu11 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=26.0 \
  -Ibuild/tile -Isrc -Isurface/tile -Isurface/composition -Isurface/bands -Isurface/center \
  -framework CoreText -framework AppKit -framework Metal -framework QuartzCore -framework IOSurface \
  "$out/bench.m" build/tile/Renderer.m src/Pack.c build/tile/Metal4.m build/tile/libscroll.a -o "$out/test"
xcrun clang -O2 -std=gnu11 -Wall -Wextra -Werror -fobjc-arc lab/energy.m -framework Foundation \
  -framework QuartzCore -o "$out/energy"
exec /usr/bin/python3 -B runcheck.py "$@"
