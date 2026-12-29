#!/bin/bash
# Run after the edges image audit. Only build this development driver.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
cd "${1:?Expected a built edges kit}"
shasum -a 256 -c --quiet KIT.sha256 EDGES.sha256
work=$(mktemp -d build/hot.XXXXXXXX)
trap 'rm -rf "$work"' EXIT
src=edges
out=build/edges
cp "$out/"{direct,scroll}.metallib "$work/"
python3 -B - "$work" <<'PY'
from pathlib import Path
import sys
work=Path(sys.argv[1])
template=Path("build/edges/client.m").read_text()
old="        setupViewport();"
assert template.count(old)==1
template=template.replace('#import "Viewport.h"', '#import "Viewport.h"\n#import "Measure.h"')
(work/'kernel.m').write_text(template.replace(old,"""        setupViewport();
        assert(arm=='A' && prepared);
        measureUpdates(prepared);
        return 0;"""))
PY
flags=(-std=gnu11 -Wall -Wextra -Werror -Wno-unused-function -fobjc-arc -mmacosx-version-min=26.0
       -Ibuild/edges -Iedges -I"$here" -Iengine -Isurface/arrival/direct -Isurface/arrival/admission -Isurface/relay
       -Ibuild/tile -Isrc -Isurface/tile -Isurface/composition -Isurface/bands -Isurface/center
       -framework Foundation -framework AppKit -framework CoreText -framework QuartzCore -framework Metal
       -framework IOSurface "$src/DMFilter.m" "$src/DMViews.m" "$src/DMEdgePage.m" engine/DMScroll.m build/tile/libscroll.a)
xcrun clang -O3 "$work/kernel.m" build/tile/Renderer.m src/Pack.c build/tile/Metal4.m "${flags[@]}" -o "$work/run"
"$work/run" A 0 run <edges/normal.tape
