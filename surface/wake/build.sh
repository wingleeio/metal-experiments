#!/bin/sh
# Build a separate executable to keep candidate scheduling code out of the app.
set -eu
cd "$(dirname "$0")/../.."
mkdir -p build/wake
# The timing sweep predates the optional extended coast. Rebuild with
# exactly the two versioned sources that changed in the next experiment.
archive=surface/data/sources/c85bbeb.tar.gz
echo "b02cf6a9beb60aff043d933e1f535d0123549c8a99905cc85b2d4242e5510e34  $archive" | shasum -a 256 -c --quiet
tar -xOf "$archive" src/main.m >build/wake/base.m
tar -xOf "$archive" src/Cadence.h >build/wake/Cadence.h
tar -xOf "$archive" src/Glide.h >build/wake/Glide.h
patch -s -o build/wake/main.m build/wake/base.m <surface/wake/schedules.patch
cp build/scroll.metallib build/wake/
xcrun clang -O3 -fobjc-arc -std=gnu11 -Wall -Wextra -Werror -mmacosx-version-min=14.0 \
    -Ibuild -Isrc -framework CoreText -framework AppKit -framework CoreGraphics -framework Metal \
    -framework QuartzCore -framework IOSurface build/wake/main.m src/Pack.c src/Counters.m \
    src/Renderer.m src/Metal4.m build/libscroll.a -o build/wake/scroll
