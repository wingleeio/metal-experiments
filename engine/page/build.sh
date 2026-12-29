#!/bin/bash
# Build the host and two offscreen programs. Only check the host's options.
set -eu
cd "$(dirname "$0")/../.."
base=build/admit/C
out=build/page
test -s "$base/bench.m" && test -s "$base/DMEntry.h" || ./engine/entry/application.sh
mkdir -p "$out" build/relay
python3 -B engine/page/prepare.py
cp build/tile/scroll.metallib "$out/"
flags=(-std=gnu11 -O3 -Wall -Wextra -Werror -Wno-unused-function -fobjc-arc -mmacosx-version-min=26.0
       -Iengine/page -I"$out" -I"$base" -Isurface/arrival/narrow -Isurface/center -Isurface/bands -Isurface/arrival -Isurface/relay
       -Ibuild/tile -Isrc -Isurface/tile -Isurface/composition
       -framework CoreText -framework AppKit -framework Metal -framework QuartzCore -framework IOSurface
       build/tile/Renderer.m src/Pack.c build/tile/Metal4.m build/tile/libscroll.a)
xcrun clang engine/page/source.m "${flags[@]}" -o "$out/source"
xcrun clang "$out/gpu.m" "${flags[@]}" -o "$out/check-images"
xcrun clang "$out/demo.m" "${flags[@]}" -o build/relay/page
test "$(build/relay/page --check-config --on-input --cards)" = '1 1 0 32 8 1531 961 1'
test "$(build/relay/page --check-config --on-input --compact-page)" = '1 1 0 32 8 1531 961 1 compact'
test "$(build/relay/page --check-config --on-input --compact-page --list)" = '1 0 0 32 8 1440 900 1'
"$out/source" test
