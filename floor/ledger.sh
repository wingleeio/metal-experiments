#!/bin/sh
# Local task only. Uses the same prepared Dream library and shaders as the test renderer.
set -eu
cd "$(dirname "$0")/.."
xcrun clang -Wall -Wextra -Werror -std=gnu11 -O3 -fobjc-arc -mmacosx-version-min=14.0 \
  -Ibuild -Isrc -framework CoreText -framework AppKit -framework Metal -framework QuartzCore \
  floor/ledger.m src/Pack.c src/Renderer.m src/Metal4.m build/libscroll.a -o build/ledger
exec build/ledger
