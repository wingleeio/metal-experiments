#!/bin/bash
# Run inside the built and verified component kit. No display.
set -eu
src=$(cd "$(dirname "$0")" && pwd)
shasum -a 256 -c --quiet KIT.sha256
out=build/component
test -r "$out/Direct.h"
flags=(-std=gnu11 -Wall -Wextra -Werror -Wno-unused-function -fobjc-arc -mmacosx-version-min=26.0
       -Ibuild/component -Iengine -Isurface/arrival/direct -Isurface/arrival/admission -Isurface/relay
       -Ibuild/tile -Isrc -Isurface/tile -Isurface/composition -Isurface/bands -Isurface/center
       -framework Foundation -framework AppKit -framework CoreText -framework QuartzCore -framework Metal
       -framework IOSurface "$src/DMWake.m" engine/DMScroll.m build/tile/libscroll.a)
xcrun clang -O3 "$src/check.m" "${flags[@]}" -o "$out/bridge-check"
MTL_DEBUG_LAYER=1 "$out/bridge-check" "$out/direct.metallib"
xcrun clang -O3 "$src/resume.m" build/tile/Renderer.m src/Pack.c build/tile/Metal4.m "${flags[@]}" -o "$out/resume"
