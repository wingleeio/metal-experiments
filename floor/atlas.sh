#!/bin/sh
# Offline control. The benchmark binary and its sources remain untouched.
set -eu
umask 077
cd "$(dirname "$0")/.."
if [ "$#" -ne 2 ] || { [ "$1" != capture ] && [ "$1" != apply ]; }; then
    echo "usage: ./floor/atlas.sh capture|apply local-file.r8" >&2
    exit 2
fi
directory=$(mktemp -d build/atlas.XXXXXXXX)
trap 'rm -rf -- "$directory"' EXIT
python3 - "$directory/test.m" <<'PY'
from pathlib import Path
import sys
source = Path("src/Renderer.m").read_text()
anchor = "const uint8_t *pixels = CGBitmapContextGetData(ctx);"
if source.count(anchor) != 1:
    raise ValueError("Review the coverage renderer before applying this test")
source = source.replace(anchor,anchor+"\n    compareAtlas(CGBitmapContextGetData(ctx), w, h);")
Path(sys.argv[1]).write_text('#include "atlas_control.h"\n'+source)
PY
xcrun clang -Wall -Wextra -Werror -std=gnu11 -O3 -fobjc-arc -mmacosx-version-min=14.0 \
   -Ibuild -Isrc -Ifloor -framework CoreText -framework AppKit -framework Metal -framework QuartzCore \
   floor/pixels.m src/Pack.c "$directory/test.m" src/Metal4.m build/libscroll.a -o "$directory/test"
ln -s ../scroll.metallib "$directory/scroll.metallib"
MTL_DEBUG_LAYER=1 ATLAS_ACTION="$1" ATLAS_FILE="$2" "$directory/test" --stops <floor/stop-offsets.txt
