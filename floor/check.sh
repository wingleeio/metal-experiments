#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
xcrun clang -O3 -Wall -Wextra -Werror -std=gnu11 -Isrc -Ibuild tests/spans.c src/Pack.c build/libscroll.a \
  -framework Foundation -framework Metal -o build/spans
build/spans >&2
xcrun clang -Wall -Wextra -Werror -std=gnu11 -O3 -fobjc-arc -mmacosx-version-min=14.0 \
  -Ibuild -Isrc -framework CoreText -framework AppKit -framework Metal -framework QuartzCore \
  floor/pixels.m src/Pack.c src/Renderer.m src/Metal4.m build/libscroll.a -o build/pixels
MTL_DEBUG_LAYER=1 build/pixels "$@"
