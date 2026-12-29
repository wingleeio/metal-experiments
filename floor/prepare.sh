#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
source=src
if test "$#" -gt 0 && test "$1" != --lookup && test "$1" != --flat; then source="$1"; shift; fi
xcrun clang -Wall -Wextra -Werror -std=gnu11 -O3 -fobjc-arc -mmacosx-version-min=14.0 \
  -Ibuild -I"$source" -framework CoreText -framework AppKit -framework Metal -framework QuartzCore \
  floor/prepare.m "$source/Pack.c" "$source/Renderer.m" "$source/Metal4.m" build/libscroll.a -o build/prepare
build/prepare "$@"
