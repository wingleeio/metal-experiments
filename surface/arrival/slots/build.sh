#!/bin/bash
# Compile the two queue implementations from the same shader.
set -eu
cd "$(dirname "$0")/../../.."
out=build/slots
src=surface/arrival/slots
mkdir -p "$out"
if [ "$#" -eq 0 ]; then
    DREAM="${DREAM:-../dream/target/fastrel/dream}"
    cat build/tile/scroll.dream "$src/triangle.dream" >"$out/scroll.dream"
    cp build/tile/{motion.dream,dream.assume} "$out/"
    # The caller owns the same three non-null Objective-C objects for
    # both entry points. Mirror only those six foreign pointer contracts.
    test "$(grep -c '^scroll.scroll_encode4:' build/tile/dream.assume)" -eq 6
    sed -n 's/^scroll\.scroll_encode4:/scroll.scroll_triangle4:/p' build/tile/dream.assume >>"$out/dream.assume"
    "$DREAM" fmt --check "$out/scroll.dream"
    "$DREAM" build -O "$out/scroll.dream" -o "$out/libscroll.a"
    # The Metal 4 table spans both stages. Reserve buffer 0 for the
    # viewport and use buffer 1 for the fragment's read-only data on both.
    sed -e 's!../../../src/scroll.metal!../../src/scroll.metal!' \
        -e '/^fragment half4 sheet/s/buffer(0)/buffer(1)/' surface/arrival/direct/page.metal >"$out/page.metal"
    xcrun metal -std=metal3.0 -O3 -o "$out/direct.metallib" "$out/page.metal"
else
    test "$#" -eq 1 && test "$1" = --kit || exit 2
    test -s "$out/direct.metallib"
fi
cp build/direct/{bench.m,Layer.h,Glide.h,Relay.h,Arrival.h,Events.h,scroll.metallib,energy} "$out/"
patch -s -o "$out/Direct.h" surface/arrival/direct/Direct.h <"$src/header.patch"
patch -s -o "$out/client.m" build/direct/client.m <"$src/client.patch"
flags=(-std=gnu11 -O3 -Wall -Wextra -Werror -mmacosx-version-min=26.0 -fobjc-arc
       -I"$out" -I"$src" -Isurface/arrival/direct -Isurface/arrival/admission -Isurface/relay \
       -Ibuild/tile -Isrc -Isurface/tile -Isurface/composition -Isurface/bands -Isurface/center
       -framework CoreText -framework AppKit -framework Metal -framework QuartzCore -framework IOSurface
       build/tile/Renderer.m src/Pack.c build/tile/Metal4.m "$out/libscroll.a")
xcrun clang "$out/client.m" "${flags[@]}" -o "$out/run"
xcrun clang "$src/ledger.m" "${flags[@]}" -o "$out/ledger"
