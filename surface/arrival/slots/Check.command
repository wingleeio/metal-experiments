#!/bin/bash
set -eu
cd "$(dirname "$0")"
test "$(uname -m)" = arm64
shasum -a 256 -c --quiet KIT.sha256
bash surface/arrival/direct/build.sh --kit
bash surface/arrival/slots/build.sh --kit
if [ "${2-}" = ledger ]; then
    exec /usr/bin/python3 -B surface/arrival/slots/ledger.py "$1"
fi
exec /usr/bin/python3 -B compare.py "$@"
