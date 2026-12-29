#!/bin/sh
# For a portable kit made with lab/package.sh on another Apple silicon Mac.
set -eu
cd "$(dirname "$0")"
test "$(uname -m)" = arm64
shasum -a 256 -c --quiet KIT.sha256
xcrun clang -Wall -Wextra -Werror -std=gnu11 -O3 -fobjc-arc -mmacosx-version-min=14.0 \
  -Ibuild -Isrc -framework CoreText -framework AppKit -framework CoreGraphics -framework Metal -framework QuartzCore -framework IOSurface \
  src/main.m src/Pack.c src/Counters.m src/Renderer.m src/Metal4.m build/libscroll.a -o build/scroll
xcrun clang -O2 -fobjc-arc -mmacosx-version-min=14.0 \
  -framework AppKit -framework CoreGraphics -framework Metal scripts/display.m -o build/display
xcrun clang -O2 -Wall -Wextra -Werror -fobjc-arc lab/energy.m -framework Foundation -framework QuartzCore -o build/energy
./floor/build.sh --work-only
