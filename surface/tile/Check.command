#!/bin/bash
set -eu
cd "$(dirname "$0")"
test "$(uname -m)" = arm64
shasum -a 256 -c --quiet KIT.sha256
out=build/tile
xcrun clang -O3 -std=gnu11 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=26.0 \
  -I"$out" -Isrc -Isurface/tile -framework CoreText -framework AppKit -framework Metal -framework QuartzCore \
  "$out/main.m" "$out/Renderer.m" src/Pack.c "$out/Metal4.m" "$out/libscroll.a" -o "$out/main"
xcrun clang -O2 -std=gnu11 -Wall -Wextra -Werror -fobjc-arc lab/energy.m -framework Foundation \
  -framework QuartzCore -o "$out/energy"
exec /usr/bin/python3 -B portable.py "$@"
