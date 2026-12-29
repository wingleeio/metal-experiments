#!/bin/bash
set -eu
cd "$(dirname "$0")/../.."
base=build/balance
out=build/arrival
test -e "$base/Relay.h"
mkdir -p "$out"
cp "$base/scroll.metallib" "$out/"
xcrun clang -std=gnu11 -O3 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=26.0 \
  -I"$base" -Isurface/relay -Ibuild/tile -Isrc -Isurface/tile -Isurface/composition -Isurface/bands -Isurface/center \
  -framework CoreText -framework AppKit -framework Metal -framework QuartzCore -framework IOSurface \
  surface/arrival/client.m build/tile/Renderer.m src/Pack.c build/tile/Metal4.m build/tile/libscroll.a -o "$out/client"
xcrun clang -std=c11 -O3 -Wall -Wextra -Werror -I"$base" -Isrc surface/arrival/replay.c -o "$out/replay"
