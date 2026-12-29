#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
test -f build/libscroll.a
mkdir -p build/compact
# Keep the measured production renderer and earlier audit inputs untouched.
patch -s -o build/compact/Renderer.m src/Renderer.m <surface/compact/renderer.patch
xcrun metal -std=metal3.0 -O3 -o build/compact/scroll.metallib surface/compact/kernels.metal
xcrun clang -O3 -std=gnu11 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=26.0 \
  -Ibuild -Isrc -Isurface/compact -framework CoreText -framework AppKit -framework Metal -framework QuartzCore \
  surface/compact/main.m build/compact/Renderer.m src/Pack.c src/Metal4.m build/libscroll.a -o build/compact/test
xcrun clang -O2 -std=gnu11 -Wall -Wextra -Werror -fobjc-arc lab/energy.m -framework Foundation \
  -framework QuartzCore -o build/compact/energy
