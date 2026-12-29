#!/bin/bash
set -eu
cd "$(dirname "$0")"
test "$(uname -m)" = arm64
shasum -a 256 -c --quiet KIT.sha256
bash surface/arrival/direct/build.sh --kit
bash engine/build.sh --kit
MTL_DEBUG_LAYER=1 build/component/check build/component/direct.metallib
exec /usr/bin/python3 -B compare.py "$@"
