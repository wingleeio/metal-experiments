#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
test -f build/libscroll.a
xcrun clang -O2 -std=gnu11 -Wall -Wextra -Werror -Ibuild -Isrc -Isurface/tile surface/tile/check.c src/Pack.c \
  build/libscroll.a -framework Metal -framework Foundation -o build/row-tests
build/row-tests
