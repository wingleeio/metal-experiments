#!/bin/sh
set -eu
cd "$(dirname "$0")"
xcrun clang -O2 -Wall -Wextra -Werror -std=gnu11 -Isrc tests/coast.c -o build/coast
build/coast
xcrun clang -O2 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=14.0 -Ibuild -Isrc \
  -framework CoreText -framework AppKit -framework Metal -framework QuartzCore \
  tests/glide.m src/Pack.c src/Renderer.m src/Metal4.m build/libscroll.a -o build/glide-pixels
MTL_DEBUG_LAYER=1 build/glide-pixels
xcrun clang -O2 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=14.0 -Isrc \
  -framework AppKit -framework CoreGraphics -framework QuartzCore tests/flick.m -o build/phase-check
build/phase-check
xcrun clang -O2 -Wall -Wextra -Werror -std=gnu11 -Isrc tests/gesture.c -o build/gesture-check
build/gesture-check
