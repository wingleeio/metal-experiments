#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
xcrun clang -Wall -Wextra -Werror -std=gnu11 -O3 -fobjc-arc -mmacosx-version-min=14.0 \
  -Ibuild -Isrc -framework CoreText -framework AppKit -framework Metal -framework QuartzCore \
  lab/throughput.m src/Pack.c src/Renderer.m src/Metal4.m build/libscroll.a -o build/throughput
