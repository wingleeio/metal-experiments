#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
xcrun clang -Wall -Wextra -Werror -std=gnu11 -O3 -fobjc-arc -mmacosx-version-min=14.0 \
  -Ibuild -Isrc -framework CoreText -framework AppKit -framework Metal -framework QuartzCore \
  floor/context.m src/Pack.c src/Renderer.m src/Metal4.m build/libscroll.a -o build/context
echo 'trial,path,step,phys,resident,anonymous,compressed,graphics,graphics_compressed,metal,allocator,thermal'
trial=0
if test "${1:-}" = --lookup; then
    for order in 'opaque lookup' 'lookup opaque' 'lookup opaque' 'opaque lookup'; do
        trial=$((trial+1))
        for path in $order; do build/context "$trial" "$path"; done
    done
    exit 0
fi
if test "${1:-}" = --direct; then
    # Each implementation runs in all four positions. Each ordered neighbor occurs once.
    for order in 'linear map map4 linear4' 'map linear4 linear map4' \
                 'linear4 map4 map linear' 'map4 linear linear4 map'; do
        trial=$((trial+1))
        for path in $order; do build/context "$trial" "$path"; done
    done
    exit 0
fi
test "$#" = 0
for order in 'noop transfer clear clear1 clear4 opaque opaque4 cached compute' \
             'compute cached opaque4 opaque clear4 clear1 clear transfer noop' \
             'opaque4 noop clear1 compute opaque transfer cached clear4 clear'; do
    trial=$((trial+1))
    for path in $order; do build/context "$trial" "$path"; done
done
