#!/bin/bash
# Build only the offscreen verifier for the 100 ms handoff.
# Every GPU command used by the image verifier targets an offscreen texture.
set -eu
cd "$(dirname "$0")/../.."
test -f build/tile/libscroll.a || { echo "Run ./surface/tile/build.sh first." >&2; exit 2; }
out=build/admit/H
mkdir -p "$out"
temporary=$(mktemp -d build/anchor.XXXXXXXX)
trap 'rm -rf "$temporary"' EXIT
python3 -B - "$temporary/owner" <<'PY'
from pathlib import Path
from engine.anchor.limit import limited
import sys
limited(Path(sys.argv[1]).resolve())
PY
cp "$temporary/owner/"{Glide,Relay,Arrival,Events,DMFinish,DMEntry,DMCadence,DMAnchor}.h "$out/"
cp surface/relay/Layer.h build/tile/scroll.metallib "$out/"
patch -s -o "$out/base.m" surface/center/bench.m < surface/relay/bench.patch
patch -s -o "$out/bench.m" "$out/base.m" < surface/relay/paired/bench.patch
patch -s -o "$out/gpu.m" surface/arrival/client.m < surface/arrival/admission/read.patch
flags=(-std=gnu11 -O3 -Wall -Wextra -Werror -fobjc-arc -mmacosx-version-min=26.0
       -I"$out" -Isurface/arrival/narrow -Isurface/center -Isurface/bands -Isurface/arrival -Isurface/relay
       -Ibuild/tile -Isrc -Isurface/tile -Isurface/composition
       -framework CoreText -framework AppKit -framework Metal -framework QuartzCore -framework IOSurface
       build/tile/Renderer.m src/Pack.c build/tile/Metal4.m build/tile/libscroll.a)
xcrun clang "$out/gpu.m" "${flags[@]}" -o "$out/check-images"

xcrun clang surface/relay/demo.m "${flags[@]}" -o "$out/horizon"
test "$("$out/horizon" --check-config --on-input --cards)" = '1 1 0 32 8 1531 961 1'
test "$("$out/horizon" --check-config --on-input --list)" = '1 0 0 32 8 1440 900 1'
