#!/bin/bash
set -eu
here=$(cd "$(dirname "$0")" && pwd)
cd "${1:?Supply a built ring kit}"
shasum -a 256 -c --quiet KIT.sha256 RING.sha256
test -s build/ring/client.m && test -s build/ring/Viewport.h || { echo "Run the ring audit first." >&2;exit 2; }
python3 -B "$here/prepare.py"
out=build/shared
cp build/ring/{direct,scroll}.metallib "$out/"
flags=(-std=gnu11 -Wall -Wextra -Werror -Wno-unused-function -fobjc-arc -mmacosx-version-min=26.0
       -Ibuild/shared -I"$here" -I"$here/../peak" -Ibuild/ring -Iring -Iengine -Isurface/arrival/direct -Isurface/arrival/admission -Isurface/relay
       -Ibuild/tile -Isrc -Isurface/tile -Isurface/composition -Isurface/bands -Isurface/center
       -framework Foundation -framework AppKit -framework CoreText -framework QuartzCore -framework Metal
       -framework IOSurface ring/DMFilter.m ring/DMViews.m ring/DMEdgePage.m build/shared/DMRingPage.m engine/DMScroll.m build/tile/libscroll.a)
xcrun clang -O3 "$out/client.m" "$out/Worker.m" src/Pack.c build/tile/Metal4.m "${flags[@]}" -o "$out/run"
