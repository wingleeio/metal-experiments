#!/bin/bash
set -eu
here=$(cd "$(dirname "$0")" && pwd)
cd "${1:?Supply a built consume kit}"
shasum -a 256 -c --quiet KIT.sha256 CONSUME.sha256
test -s build/consume/client.m && test -s build/consume/energy || { echo "Run the consume audit first." >&2;exit 2; }

out=build/lane
mkdir -p "$out"
sed 's/^int main(/static int regularClient(/' build/consume/client.m >"$out/Client.h"
grep -q '^static int regularClient(' "$out/Client.h"
cp build/consume/{direct.metallib,scroll.metallib,energy} "$out/"
flags=(-std=gnu11 -Wall -Wextra -Werror -Wno-unused-function -fobjc-arc -mmacosx-version-min=26.0
       -Ibuild/lane -I"$here" -Ibuild/consume -Iconsume -Iengine -Isurface/arrival/direct -Isurface/arrival/admission -Isurface/relay
       -Ibuild/tile -Isrc -Isurface/tile -Isurface/composition -Isurface/bands -Isurface/center
       -framework Foundation -framework AppKit -framework CoreText -framework QuartzCore -framework Metal
       -framework IOSurface consume/DMFilter.m consume/DMViews.m consume/DMEdgePage.m consume/DMRingPage.m engine/DMScroll.m build/tile/libscroll.a)
xcrun clang -O3 "$here/Run.m" build/tile/Renderer.m src/Pack.c build/tile/Metal4.m "${flags[@]}" -o "$out/run"
