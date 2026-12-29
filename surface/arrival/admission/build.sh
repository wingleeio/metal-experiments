#!/bin/bash
# No AppKit application, display link or window.
set -eu
cd "$(dirname "$0")/../../.."
src=surface/arrival/admission
mkdir -p build/admit
cc -std=c11 -Wall -Wextra -Werror -O3 "$src/test.c" -o build/admit/test
build/admit/test
xcrun clang -std=gnu11 -Wall -Wextra -Werror -O2 -fobjc-arc lab/energy.m -framework Foundation \
    -framework QuartzCore -o build/admit/energy
for arm in G R; do
    dir=$(mktemp -d build/admit/out.XXXXXXXX)
    trap 'rm -rf "$dir"' EXIT
    out="$dir/$arm"
    python3 -B "$src/source.py" "$out" "$arm"
    cp build/balance/{bench.m,Layer.h,scroll.metallib} "$out/"
    patch -s -o "$out/gpu.m" surface/arrival/client.m <"$src/read.patch"
    flags=(-std=gnu11 -O3 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=26.0
      -I"$out" -Isurface/relay -Ibuild/tile -Isrc -Isurface/tile -Isurface/composition -Isurface/bands -Isurface/center
      -framework CoreText -framework AppKit -framework Metal -framework QuartzCore -framework IOSurface
      build/tile/Renderer.m src/Pack.c build/tile/Metal4.m build/tile/libscroll.a)
    if [ "$arm" = R ]; then flags+=(-DORIGINAL_OWNER); fi
    xcrun clang "$out/gpu.m" "${flags[@]}" -o "$out/check-images"
    xcrun clang "$src/test.m" "${flags[@]}" -o "$out/run"
    mkdir -p "build/admit/$arm"
    cp "$out/"* "build/admit/$arm/"
    rm -rf "$dir"
    trap - EXIT
done
