#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p build
xcrun clang -O2 -Wall -Wextra -Werror -fobjc-arc lab/energy.m -framework Foundation -framework QuartzCore -o build/energy
xcrun clang -fobjc-arc -mmacosx-version-min=14.0 -framework AppKit -framework CoreGraphics -framework Metal scripts/display.m -o build/display
build/display
