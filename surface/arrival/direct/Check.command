#!/bin/bash
# Portable source and precompiled Dream and Metal libraries. No UI.
set -eu
cd "$(dirname "$0")"
test "$(uname -m)" = arm64
shasum -a 256 -c --quiet KIT.sha256
bash surface/arrival/direct/build.sh --kit
exec /usr/bin/python3 -B surface/arrival/direct/host.py "$@"
