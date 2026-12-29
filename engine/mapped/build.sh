#!/bin/bash
set -eu
here=$(cd "$(dirname "$0")" && pwd)
cd "${1:?Supply a built copy kit}"
shasum -a 256 -c --quiet KIT.sha256 COPY.sha256
test -s build/copy/client.m && test -s build/copy/energy || { echo "Run the copy audit first." >&2;exit 2; }

out=build/mapped
mkdir -p "$out"
cp copy/{DMRingPage.h,DMRingPage.m,DMRows.h,DMRing.h} "$out/"
cp build/tile/Renderer.m "$out/Worker.m"
(cd "$out" && /usr/bin/patch -s -p0 < "$here/stream.patch")
python3 -B "$here/prepare.py"
sed 's/^int main(/static int regularClient(/' build/copy/client.m >"$out/Client.h"
grep -q '^static int regularClient(' "$out/Client.h"
cp build/copy/{direct.metallib,scroll.metallib,energy} "$out/"
flags=(-std=gnu11 -Wall -Wextra -Werror -Wno-unused-function -fobjc-arc -mmacosx-version-min=26.0
       -Ibuild/mapped -I"$here/../shared" -I"$here" -I"$here/../lane" -I"$here/../merge" -Ibuild/copy -Icopy -Iengine -Isurface/arrival/direct -Isurface/arrival/admission -Isurface/relay
       -Ibuild/tile -Isrc -Isurface/tile -Isurface/composition -Isurface/bands -Isurface/center
       -framework Foundation -framework AppKit -framework CoreText -framework QuartzCore -framework Metal
       -framework IOSurface copy/DMFilter.m copy/DMViews.m copy/DMEdgePage.m build/mapped/DMRingPage.m engine/DMScroll.m build/tile/libscroll.a)
xcrun clang -O3 "$out/Run.m" "$out/Worker.m" src/Pack.c build/tile/Metal4.m "${flags[@]}" -o "$out/run"
