#!/bin/bash
# Prepare only. No display link and no application host.
set -eu
cd "$(dirname "$0")/../../.."
out=build/direct
src=surface/arrival
mkdir -p "$out"
patch -s -o "$out/base.m" surface/center/bench.m <surface/relay/bench.patch
patch -s -o "$out/bench.m" "$out/base.m" <surface/relay/paired/bench.patch
patch -s -o "$out/client.m" "$src/admission/test.m" <"$src/direct/client.patch"
patch -s -o "$out/regular.h" surface/relay/Relay.h <surface/relay/paired/overlap.patch
patch -s -o "$out/delayed.h" "$out/regular.h" <"$src/phase/relay.patch"
patch -s -o "$out/Relay.h" "$out/delayed.h" <"$src/phase/risk.patch"
patch -s -o "$out/Glide.h" src/Glide.h <"$src/phase/glide.patch"
patch -s -o "$out/clock.h" "$src/Arrival.h" <"$src/phase/clock.patch"
patch -s -o "$out/Arrival.h" "$out/clock.h" <"$src/phase/tie.patch"
cp surface/relay/Layer.h "$src/Events.h" build/tile/scroll.metallib "$out/"
if [ "$#" -eq 0 ]; then
    xcrun metal -std=metal3.0 -O3 -o "$out/direct.metallib" "$src/direct/page.metal"
else
    test "$#" -eq 1 && test "$1" = --kit || exit 2
    test -s "$out/direct.metallib"
fi
common=(-O3 -Wall -Wextra -Werror -mmacosx-version-min=26.0 -I"$out" -Ibuild/tile -Isrc)
apple=(-framework CoreText -framework AppKit -framework Metal -framework QuartzCore -framework IOSurface)
xcrun clang -std=c11 "${common[@]}" "$src/direct/test.c" build/tile/libscroll.a "${apple[@]}" -o "$out/test"
"$out/test"
xcrun clang -std=gnu11 -fobjc-arc "${common[@]}" -I"$src/admission" -I"$src/direct" -Isurface/relay \
    -Isurface/tile -Isurface/composition -Isurface/bands -Isurface/center "${apple[@]}" \
    "$out/client.m" build/tile/Renderer.m src/Pack.c build/tile/Metal4.m build/tile/libscroll.a -o "$out/run"
xcrun clang -std=gnu11 -Wall -Wextra -Werror -O2 -fobjc-arc lab/energy.m -framework Foundation \
    -framework QuartzCore -o "$out/energy"
