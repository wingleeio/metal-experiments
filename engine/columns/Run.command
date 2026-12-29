#!/bin/bash
# This add-on also works in a verified component kit on a second Mac.
set -eu
cd "$(dirname "$0")/.."
test "$(uname -m)" = arm64
shasum -a 256 -c --quiet KIT.sha256
shasum -a 256 -c --quiet COLUMNS.sha256
bash surface/arrival/direct/build.sh --kit
bash engine/build.sh --kit
src=columns
out=build/columns
mkdir -p "$out"
cp build/component/{bench.m,Arrival.h,Glide.h,Relay.h,Layer.h,Events.h,energy,scroll.metallib,test} "$out/"
cp columns/direct.metallib "$out/"
patch -s -o "$out/Direct.h" build/component/Direct.h <columns/header.patch
patch -s -o "$out/client.m" build/component/client.m <columns/client.patch
flags=(-std=gnu11 -Wall -Wextra -Werror -Wno-unused-function -fobjc-arc -mmacosx-version-min=26.0
       -Ibuild/columns -Icolumns -Iengine -Isurface/arrival/direct -Isurface/arrival/admission -Isurface/relay
       -Ibuild/tile -Isrc -Isurface/tile -Isurface/composition -Isurface/bands -Isurface/center
       -framework Foundation -framework AppKit -framework CoreText -framework QuartzCore -framework Metal
       -framework IOSurface "$src/DMColumns.m" engine/DMScroll.m build/tile/libscroll.a)
xcrun clang -O3 "$src/check.m" "${flags[@]}" -o "$out/check"
MTL_DEBUG_LAYER=1 "$out/check" "$out/direct.metallib"
xcrun clang -O3 "$out/client.m" build/tile/Renderer.m src/Pack.c build/tile/Metal4.m "${flags[@]}" -o "$out/run"
exec /usr/bin/python3 -B columns/host.py "$@"
