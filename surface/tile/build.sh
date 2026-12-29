#!/bin/bash
set -eu
cd "$(dirname "$0")/../.."
DREAM="${DREAM:-../dream/target/fastrel/dream}"
out=build/tile
mkdir -p "$out"
for original in src/scroll.dream src/Renderer.m src/Metal4.m surface/compact/main.m surface/compact/load.m; do
    file=$(basename "$original")
    patch -s -o "$out/$file" "$original" < "surface/tile/$file.patch"
done
cp src/motion.dream src/dream.assume "$out/"
"$DREAM" fmt --check "$out/scroll.dream"
"$DREAM" build -O "$out/scroll.dream" -o "$out/libscroll.a"
xcrun metal -std=metal3.0 -O3 -o "$out/scroll.metallib" surface/tile/rows.metal
for file in main load; do
    xcrun clang -O3 -std=gnu11 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=26.0 \
        -I"$out" -Isrc -Isurface/tile -framework CoreText -framework AppKit -framework Metal -framework QuartzCore \
        "$out/$file.m" "$out/Renderer.m" src/Pack.c "$out/Metal4.m" "$out/libscroll.a" -o "$out/$file"
done
xcrun clang -O2 -std=gnu11 -Wall -Wextra -Werror -fobjc-arc lab/energy.m -framework Foundation \
    -framework QuartzCore -o "$out/energy"
