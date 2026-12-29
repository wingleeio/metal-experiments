#!/bin/bash
# The control and candidate are linked to the same Dream object.
set -eu
cd "$(dirname "$0")/.."
out=build/component
src=engine
mkdir -p "$out"
if [ "$#" -eq 0 ]; then
    xcrun metal -std=metal3.0 -O3 -o "$out/direct.metallib" "$src/All.metal"
else
    test "$#" -eq 1 && test "$1" = --kit || exit 2
    test -s "$out/direct.metallib"
fi
cp build/direct/{bench.m,Layer.h,Glide.h,Relay.h,Arrival.h,Events.h,scroll.metallib,energy,test} "$out/"
patch -s -o "$out/Direct.h" surface/arrival/direct/Direct.h <"$src/header.patch"
patch -s -o "$out/client.m" build/direct/client.m <"$src/client.patch"
xcrun clang -std=gnu11 -O3 -Wall -Wextra -Werror -mmacosx-version-min=26.0 -fobjc-arc \
    -I"$out" -Iengine -Isurface/arrival/direct -Isurface/arrival/admission -Isurface/relay \
    -Ibuild/tile -Isrc -Isurface/tile -Isurface/composition -Isurface/bands -Isurface/center \
    -framework CoreText -framework AppKit -framework Metal -framework QuartzCore -framework IOSurface \
    "$out/client.m" engine/DMScroll.m build/tile/Renderer.m src/Pack.c build/tile/Metal4.m build/tile/libscroll.a -o "$out/run"
xcrun clang -std=gnu11 -O3 -Wall -Wextra -Werror -mmacosx-version-min=26.0 -fobjc-arc \
    -Ibuild/tile -Iengine -framework Foundation -framework Metal -framework CoreText -framework AppKit \
    -framework QuartzCore -framework IOSurface engine/test.m engine/DMScroll.m build/tile/libscroll.a -o "$out/check"
