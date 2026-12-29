#!/bin/bash
# Only an application-owned, offscreen Metal target.
set -eu
cd "$(dirname "$0")/../.."
base=build/admit/C
out=build/composed
test -s "$base/bench.m" && test -s "$base/DMEntry.h" || ./engine/entry/application.sh
mkdir -p build/page "$out"
python3 -B engine/page/prepare.py
python3 -B engine/composed/prepare.py
cp build/tile/scroll.metallib "$out/"
xcrun clang -std=gnu11 -O3 -Wall -Wextra -Werror -Wno-unused-function -fobjc-arc -mmacosx-version-min=26.0 \
       -Iengine/page -I"$out" -I"$base" -Isurface/arrival/narrow -Isurface/center -Isurface/bands \
       -Isurface/arrival/admission -Isurface/arrival -Isurface/relay -Ibuild/tile -Isrc -Isurface/tile -Isurface/composition \
       -framework CoreText -framework AppKit -framework Metal -framework QuartzCore -framework IOSurface \
       build/tile/Renderer.m src/Pack.c build/tile/Metal4.m build/tile/libscroll.a "$out/client.m" -o "$out/run"
xcrun clang -std=gnu11 -O2 -Wall -Wextra -Werror -fobjc-arc lab/energy.m -framework Foundation \
    -framework QuartzCore -o "$out/energy"
