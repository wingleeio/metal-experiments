#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ ! -f lab/manual.py ] && [ -f Momentum/lab/manual.py ]; then cd Momentum; fi
exec /usr/bin/python3 -B lab/manual.py "$@"
